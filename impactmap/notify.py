"""Tell teammates on GitHub when a merge frees work they were waiting for.

Run by .github/workflows/notify-on-merge.yml when a pull request is merged:

    python -m impactmap.notify              # in GitHub Actions: reads the event, comments on the PR
    python -m impactmap.notify --dry-run    # prints the comment instead of posting it

Who waited comes from PLAN.md (on the plan branch, plan.PLAN_BRANCH) and git, the same steps the
Timeline shows under "When you can start". The comment goes on the
merged pull request and @-mentions the owners of the waiting tasks, so GitHub notifies them (by
email too, if they have that on). Standard library only: the workflow needs no pip install.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
from dataclasses import replace
from datetime import date

from impactmap import github, plan, repo_scan
from impactmap.repo_scan import git

MARKER = "<!-- impactmap-notify -->"       # finds our own comment, so a re-run does not post twice
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")


def _today():
    return date.today()


def unblocked(tasks, status, merged_ids, today):
    """[(task, files, still)] for unfinished tasks that waited for a task in `merged_ids`.

    `files`: its files that waited (empty when it only comes After the merged task). `still`:
    [(task, files)] other unfinished tasks that some of those files still wait for. "Waited" means a
    step of the task had a merged task among its blockers while that one was in progress, as the
    Timeline showed it before the merge.
    """
    before = {**status, **{i: "in progress" for i in merged_ids}}
    after = {**status, **{i: "done" for i in merged_ids}}
    found = []
    for t in tasks:
        if t.id in merged_ids or status.get(t.id) == "done":
            continue
        started = status.get(t.id) == "in progress"
        files = [f for s in plan.steps(t.all_files, tasks, before, today, skip=t.id, started=started)
                 if any(b.id in merged_ids for b in s.blockers) for f in s.files]
        if not files and not set(t.after) & set(merged_ids):
            continue
        held = {}
        for s in plan.steps(files, tasks, after, today, skip=t.id, started=started):
            for b in s.blockers:
                held.setdefault(b.id, (b, []))[1].extend(s.files)
        still = list(held.values())
        found.append((t, files, still))
    return found


def _plain(text):
    """Text from PLAN.md, shown literally: no markdown, and an "@" mentions nobody."""
    text = re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", " ".join(str(text).split()))
    return text.replace("@", "@\u200b")


def _who(owner):
    return f"@{owner}" if LOGIN_RE.match(owner or "") else (_plain(owner) or "(no owner)")


def _files(files):
    return ", ".join(f"`{f.replace('`', '')}`" for f in files)


def body(merged, waiting):
    """The comment: what was merged, then one line per waiting task with its owner @-mentioned."""
    names = ", ".join(f"{t.id} {_plain(t.title)}" for t in merged)
    lines = [MARKER, f"**{names}** is merged. Tasks in `{plan.PLAN_FILE}` that were waiting for it:", ""]
    merged_ids = {t.id for t in merged}
    for t, files, still in waiting:
        line = f"- {_who(t.owner)}: {t.id} {_plain(t.title)}"
        if files:
            line += f" was waiting for it on {_files(files)}"
            held = {f for _, fs in still for f in fs}
            free = [f for f in files if f not in held]
            if not still:
                line += ", which can start now."
            else:
                line += (": " + (f"{_files(free)} can start now; " if free else "")
                         + "; ".join(f"{_files(fs)} still waits for {_plain(b.owner)}'s {b.id} (due {b.end:%m/%d})"
                                     for b, fs in still) + ".")
        else:
            rest = [a for a in t.after if a not in merged_ids]
            line += (f" comes after it in {plan.PLAN_FILE}" + (f", and after {', '.join(rest)} too." if rest
                                                                else " and can start now."))
        lines.append(line)
    lines += ["", f"_From `{plan.PLAN_FILE}` and git by Impact Map. The Timeline in Impact Map shows the details._"]
    return "\n".join(lines)


def message(repo, base, branch, merge_sha="", today=None, merged_by="", pr_body=""):
    """The comment for merging `branch` into `base`, or "" when no task waited for it.

    `merged_by`: the login of whoever merged; their own waiting tasks are left out, as are the
    merged task's owner's: both know the work is merged. `pr_body`: the pull request's description,
    whose "Closes #12" links the branch to #12's task (as does a name like `12-add-export`).
    """
    loaded = plan.read(repo, base)
    if loaded is None:
        return ""
    prs = [{"branch": branch, "body": pr_body}]
    tasks = plan.linked(repo, base, loaded[0], prs)
    merged_ids = {t.id for t in tasks if t.branch and t.branch == branch}
    if not merged_ids:
        return ""
    status = plan.statuses(repo, base, tasks, prs)
    in_flight = [(b, []) for b in repo_scan.in_flight_branches(repo, base)]
    tasks, _ = plan.match_branches(tasks, status, in_flight)
    if merge_sha:       # what the pull request really changed, planned or not
        changed = git(repo, "diff", "--name-only", "--no-renames", f"{merge_sha}^1", merge_sha).splitlines()
        tasks = [replace(t, changed=changed) if t.id in merged_ids else t for t in tasks]
    merged = [t for t in tasks if t.id in merged_ids]
    knows = {t.owner.lower() for t in merged} | ({merged_by.lower()} if merged_by else set())
    waiting = [w for w in unblocked(tasks, status, merged_ids, today or _today())
               if w[0].owner.lower() not in knows]            # they know the work is merged
    return body(merged, waiting) if waiting else ""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", default=os.getenv("GITHUB_EVENT_PATH", ""),
                        help="the pull_request event JSON (GitHub Actions sets GITHUB_EVENT_PATH)")
    parser.add_argument("--repo", default=".", help="the checked-out repository")
    parser.add_argument("--dry-run", action="store_true", help="print the comment instead of posting it")
    args = parser.parse_args(argv)
    with open(args.event, encoding="utf-8") as f:
        pr = json.load(f)["pull_request"]
    if not pr.get("merged"):
        print(f"#{pr['number']} was closed without merging: nothing to tell.")
        return 0
    merged_by = (pr.get("merged_by") or {}).get("login") or ""
    text = message(args.repo, pr["base"]["ref"], pr["head"]["ref"], pr.get("merge_commit_sha") or "", _today(),
                   merged_by=merged_by, pr_body=pr.get("body") or "")
    if not text:
        print(f"No task in {plan.PLAN_FILE} waited for {pr['head']['ref']}.")
        return 0
    if args.dry_run:
        print(text)
        return 0
    path = f"/repos/{os.environ['GITHUB_REPOSITORY']}/issues/{pr['number']}/comments"
    try:
        if any(MARKER in (c.get("body") or "") for c in github.api(path + "?per_page=100")):
            print(f"#{pr['number']} already has the comment.")
            return 0
        posted = github.api(path, "POST", {"body": text})
    except urllib.error.HTTPError as e:
        print(f"GitHub refused the comment on #{pr['number']} (HTTP {e.code}).", file=sys.stderr)
        return 1
    print(f"Commented: {posted['html_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

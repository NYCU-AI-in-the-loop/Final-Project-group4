"""Pick replay cases for the multi-repo evaluation (v2) and write evals/cases_v2/<owner>__<name>.json.

    python -m evals.select_cases benbjohnson/litestream L
    python -m evals.select_cases NYCU-AI-in-the-loop/Final-Project-group4 O --all
    python -m evals.select_cases fastapi/full-stack-fastapi-template F --before 2026-07-01
    python -m evals.select_cases honojs/hono H --overlap 7          # writes evals/cases_conflict/

Rule, fixed before any model run (2026-11-30):
- PRs merged 2026-07-01 .. 2026-11-29 into the default branch (after the models' training data;
  --all: every merged PR, for our own repository, created 2026-09).
- Skipped: bot authors, reverts, releases and dependency bumps; PRs that change only tests, CI or
  docs; PRs whose merge commit does not hold the whole PR (rebase merges).
- Expected answer: existing files the PR modified (git status M), without docs, lock files
  (incl. go.sum) and generated client code; at least one file, at most 20.
- Prediction runs on the merge commit's first parent (main just before the merge).
- Description: if the PR closes exactly one issue, that issue's title + cleaned body (written before
  the code); otherwise the PR title + cleaned body. At least 120 characters (an issue that is too
  short falls back to the PR), cut at 3,000.
- `names_truth`: the description names an answer file (path or file name). Kept, reported apart.
- Strata by answer files: 1 x2, 2-3 x3, 4-6 x3, 7-20 x2; newest first, issue-described PRs first
  within a stratum. --all keeps every eligible PR.
- Gitmoji titles for tests, config, dependencies, moves, CI and typos are skipped (same as the
  hold-out rule).
- --before (fastapi only, added 2026-12-01 after its window gave 3 PRs, two already in the hold-out
  set): PRs merged before that date instead, so the model may have seen them (a memory check).
  Development and hold-out commits may be picked; `used_before` says which set they were in.
- --overlap N (conflict replay, added 2026-12-12): same window and skips, no strata. Only PRs that,
  when opened, shared an answer file with an active in-flight PR (opened at most 90 days earlier,
  still open, later merged); N per repository, issue-described first, newest first. Written to
  evals/cases_conflict/. These cases measure missed warnings; false alarms come from the other
  in-flight PRs of the same cases (see evals/conflict_replay.py).
"""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.run_prompt_suite import NOT_PLANNED, demo_repo, replay_case  # noqa: E402

SINCE, UNTIL = "2026-07-01", "2026-11-30"
STRATA = {"1": 2, "2-3": 3, "4-6": 3, "7-20": 2}
ONLY_TESTS_CI_DOCS = re.compile(r"(^|/)(tests?|testdata|__tests__|e2e)/|_test\.go$|\.(test|spec)\.[jt]sx?$"
                                r"|^\.github/|^docs?/|\.md$|^LICENSE")
SKIP_TITLE = re.compile(r"(?i)^revert|\brelease\b|\bbump\b|chore\(deps|^v?\d+\.\d+\.\d+$|update .*dependenc"
                        r"|^\s*(✅|🔧|➕|🚚|🔥|📝|⬆|🔖|👷|💚|🌐|🍱|✏)")  # gitmoji: tests, config, deps, moves, CI, typos
QUERY = """query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { name }
    pullRequests(states: MERGED, first: 25, after: $cursor, orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title body createdAt mergedAt baseRefName author { login }
        mergeCommit { oid }
        closingIssuesReferences(first: 3) { nodes { number title body } }
        files(first: 100) { totalCount nodes { path } }
      }
    }
  }
}"""


def fetch_prs(full_name, cache, stop_created):
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    owner, name = full_name.split("/")
    prs, cursor, default = [], None, None
    while True:
        args = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={owner}", "-f", f"name={name}"]
        if cursor:
            args += ["-f", f"cursor={cursor}"]
        for attempt in range(4):  # large pages sometimes time out on GitHub's side
            run = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
            if run.returncode == 0:
                break
            time.sleep(10 * (attempt + 1))
        else:
            raise RuntimeError(f"GitHub GraphQL failed: {run.stderr.strip()[:300]}")
        data = json.loads(run.stdout)
        repo = data["data"]["repository"]
        default = repo["defaultBranchRef"]["name"]
        page = repo["pullRequests"]
        prs += page["nodes"]
        if not page["pageInfo"]["hasNextPage"] or page["nodes"][-1]["createdAt"] < stop_created:
            break
        cursor = page["pageInfo"]["endCursor"]
    out = {"default": default, "prs": prs}
    cache.write_text(json.dumps(out), encoding="utf-8")
    return out


def clean(body, title):
    b = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    b = re.sub(r"(?ims)^#+\s*(AI (Disclaimer|involvement)|Checklist|Pull Request|Screenshots?|Type of change)\s*$.*?(?=^#+\s|\Z)", "", b)
    b = re.sub(r"!\[[^\]]*\]\([^)]*\)|<img[^>]*>", "", b)                       # images
    b = re.sub(r"(?im)^\s*[-*]?\s*(fix(es|ed)?|close[sd]?|resolve[sd]?)\s+#\d+.*$", "", b)
    b = re.sub(r"(?im)^\s*[-*]\s*\[[ xX]\].*$", "", b)                           # checkbox lists
    lines = [l.rstrip() for l in b.splitlines() if l.strip() and l.strip() != title.strip()]
    return "\n".join(lines).strip()


ACTIVE_WINDOW = timedelta(days=90)


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def active_in_flight(pr, prs):
    """Merged PRs that were open when `pr` was opened, opened at most 90 days before it."""
    return [a for a in prs if a["number"] != pr["number"] and a["createdAt"] < pr["createdAt"] < a["mergedAt"]
            and when(pr["createdAt"]) - when(a["createdAt"]) <= ACTIVE_WINDOW]


def stratum(n):
    return None if n == 0 else "1" if n == 1 else "2-3" if n <= 3 else "4-6" if n <= 6 else "7-20" if n <= 20 else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="owner/name on GitHub")
    ap.add_argument("prefix", help="case id prefix, e.g. L")
    ap.add_argument("--all", action="store_true", help="every eligible merged PR, no date window or strata")
    ap.add_argument("--before", help="pick PRs merged before this date instead (memory check)")
    ap.add_argument("--overlap", type=int, metavar="N",
                    help="conflict replay: N PRs that shared a file with an active in-flight PR")
    ap.add_argument("--repo-dir")
    args = ap.parse_args()
    url = f"https://github.com/{args.repo}"
    path = Path(args.repo_dir) if args.repo_dir else ROOT / "repos" / args.repo.replace("/", "__")
    repo = demo_repo(url, path)
    subprocess.run(["git", "-C", str(repo), "fetch", "--quiet", "origin"], check=True)
    stop = "2000" if args.all else "2023-01-01" if args.before else "2026-03-01"
    data = fetch_prs(args.repo, path.parent / f"{path.name}.{stop}.prs.json", stop)
    used = {}  # commit -> the set it was already in
    for name, label in (("prompt_cases.json", "development"), ("holdout_cases.json", "hold-out")):
        used |= {c["replay"]: label for c in json.loads((ROOT / "evals" / name).read_text(encoding="utf-8"))["cases"]
                 if "replay" in c}

    eligible, skipped = [], {}

    def skip(pr, why):
        skipped[why] = skipped.get(why, 0) + 1

    for pr in sorted(data["prs"], key=lambda p: p["mergedAt"], reverse=True):
        login = (pr["author"] or {}).get("login", "")
        if args.before:
            if pr["mergedAt"] >= args.before:
                continue
        elif not args.all and not (SINCE <= pr["mergedAt"] < UNTIL):
            continue
        if pr["baseRefName"] != data["default"] or not pr["mergeCommit"]:
            skip(pr, "not merged into the default branch"); continue
        if login.endswith("[bot]") or login in ("dependabot", "renovate", "github-actions"):
            skip(pr, "bot author"); continue
        if SKIP_TITLE.search(pr["title"]):
            skip(pr, "revert / release / bump"); continue
        api_files = {f["path"] for f in pr["files"]["nodes"]}
        if pr["files"]["totalCount"] > 100 or all(ONLY_TESTS_CI_DOCS.search(f) for f in api_files):
            skip(pr, "only tests / CI / docs, or over 100 files"); continue
        sha = pr["mergeCommit"]["oid"]
        used_before = next((label for u, label in used.items() if sha.startswith(u)), None)
        try:
            local = set(subprocess.run(["git", "-C", str(repo), "diff", "--name-only", f"{sha}^", sha],
                                       capture_output=True, text=True, encoding="utf-8", check=True).stdout.split())
        except subprocess.CalledProcessError:
            skip(pr, "merge commit not in the clone"); continue
        if local != api_files:
            skip(pr, "merge commit does not hold the whole PR"); continue
        _, _, truth, _ = replay_case(repo, sha)
        s = stratum(len(truth))
        if not s:
            skip(pr, "0 or over 20 answer files"); continue
        if args.overlap and not any({f["path"] for f in a["files"]["nodes"]} & set(truth)
                                    for a in active_in_flight(pr, data["prs"])):
            skip(pr, "no active in-flight PR shared a file"); continue
        issues = pr["closingIssuesReferences"]["nodes"]
        described_by, text = "pr", ""
        if len(issues) == 1:
            body = clean(issues[0]["body"], issues[0]["title"])
            if len(body) >= 120:
                described_by, text = "issue", f"{issues[0]['title']}\n\n{body}"
        if not text:
            body = clean(pr["body"], pr["title"])
            if len(body) < 120:
                skip(pr, "description under 120 characters"); continue
            text = f"{pr['title']}\n\n{body}"
        text = text[:3000]
        names = [f for f in truth if f in text or re.search(rf"(?<![\w/.-]){re.escape(f.split('/')[-1])}(?![\w-])", text)]
        eligible.append({"pr": pr["number"], "replay": sha[:10], "merged": pr["mergedAt"][:10], "stratum": s,
                         "answer_files": len(truth), "described_by": described_by,
                         "names_truth": bool(names), "used_before": used_before, "description": text})

    if args.all:
        picked = eligible
    elif args.overlap:
        picked = sorted(eligible, key=lambda c: c["described_by"] != "issue")[:args.overlap]  # stable: newest first
    else:
        picked = []
        for s, n in STRATA.items():
            group = [c for c in eligible if c["stratum"] == s]           # already newest first
            group = sorted(group, key=lambda c: c["described_by"] != "issue")   # stable: issue first, newest first
            picked += group[:n]
    cases = [{"id": f"{args.prefix}{i}", "kind": f"replay ({c['answer_files']} files, {c['described_by']})", **c}
             for i, c in enumerate(picked, 1)]
    out = ROOT / "evals" / ("cases_conflict" if args.overlap else "cases_v2") / f"{path.name}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"repo": url, "note": __doc__.strip(), "cases": cases}, ensure_ascii=False, indent=1)
                   + "\n", encoding="utf-8")
    print(f"{args.repo}: {len(eligible)} eligible, {len(cases)} picked; skipped {skipped}")
    for c in cases:
        print(f"  {c['id']:4} #{c['pr']:<5} {c['merged']} files={c['answer_files']:<2} {c['described_by']:5} "
              f"names_truth={c['names_truth']!s:5} {c['used_before'] or '':11} | {c['description'].splitlines()[0][:70]}")


if __name__ == "__main__":
    main()

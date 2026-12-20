"""Keep PLAN.md on the plan branch in step with GitHub issues, and commit every change to it.

GitHub decides the facts, people decide the dates (DECISIONS.md):

- an issue that is assigned or claimed gets a section `## #12 — <title>` the first time it is seen,
  starting on its claim's day (else today) and ending on its milestone's due date (else no End);
- a `#12` section's title and Owner follow GitHub on every sync, and its Files follow the claim
  comment (the files its claimer expects to touch); its Start and End never change here;
- a closed issue's section gets `**Closed:** <day>`, removed again if the issue is reopened;
- a hand-written task naming `**Issue:** #12` only gets the Closed line;
- a section whose issue loses its assignee or claim stays, with the last Owner.

sync() and set_dates() only edit text. commit() reads PLAN.md, applies one of them and commits the
result: on GitHub through the Contents API (retried when someone else committed in between), in a
local repository on its local plan branch. Opening a repository only syncs in memory (write=False);
the sync is committed together with Save to plan or Claim, which the user asked for. Nothing is
written with IMPACTMAP_PLAN_WRITE=0, or without a GitHub token: the edited text is still returned,
so the page shows the synced plan.
"""
import os
import subprocess
from dataclasses import dataclass, field
from datetime import date

from impactmap import github, plan
from impactmap.plan import FIELD_RE, HEADING_RE, PLAN_BRANCH, PLAN_FILE, Task
from impactmap.repo_scan import git

TRIES = 3          # a commit that keeps losing to other people's commits gives up after this many


def writing_enabled():
    return os.getenv("IMPACTMAP_PLAN_WRITE", "1").strip().lower() not in {"0", "false", "no", "off"}


# --- Editing PLAN.md as text: every line not named here stays exactly as it was ---

@dataclass
class _Section:
    id: str
    title: str
    lines: list          # the heading first


def _split(text):
    """(lines before the first section, [_Section]); headings inside fenced code are not sections."""
    head, sections, fence = [], [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        found = None if fence else HEADING_RE.match(line)
        if found:
            sections.append(_Section(found[1], found[2], [line]))
        elif sections:
            sections[-1].lines.append(line)
        else:
            head.append(line)
    return head, sections


def _join(head, sections):
    lines = head + [line for s in sections for line in s.lines]
    return "\n".join(lines).rstrip("\n") + "\n"


def _field_at(s, name):
    """Index of the `**Name:**` line in section `s`, or None."""
    for k, line in enumerate(s.lines[1:], 1):
        found = FIELD_RE.match(line.lstrip("- "))
        if found and found[1].lower() == name.lower():
            return k
    return None


def _get(s, name):
    k = _field_at(s, name)
    return FIELD_RE.match(s.lines[k].lstrip("- "))[2] if k is not None else ""


def _set(s, name, value):
    """Set field `name` to `value` (None: remove the line); True when the section changed."""
    k = _field_at(s, name)
    if value is None:
        if k is None:
            return False
        del s.lines[k]
        return True
    line = f"**{name}:** {value}"
    if k is not None:
        if s.lines[k] == line:
            return False
        s.lines[k] = line
        return True
    fields = [j for j, text in enumerate(s.lines[1:], 1) if FIELD_RE.match(text.lstrip("- "))]
    s.lines.insert((fields[-1] if fields else 0) + 1, line)
    return True


def _issue_of(s):
    """The issue a section is about: its `#12` id, else its Issue line; 0 for none."""
    found = plan.ISSUE_ID_RE.match(s.id)
    if found:
        return int(found[1])
    digits = "".join(ch for ch in _get(s, "Issue") if ch.isdigit())
    return int(digits) if digits else 0


def _find(sections, number):
    """The section for issue `number`: its own `#12` section first, else a task naming it."""
    own = next((s for s in sections if s.id == f"#{number}"), None)
    return own or next((s for s in sections if _issue_of(s) == number), None)


def _files(files):
    return ", ".join(f"`{f}`" for f in files)


def _title(text):
    return " ".join((text or "").split()) or "(no title)"


def _append(sections, task):
    """Add `task` as the last section, after a blank line (which belongs to the section above)."""
    s = _Section(task.id, task.title, plan.entry(task).rstrip("\n").splitlines())
    if sections and sections[-1].lines[-1].strip():
        sections[-1].lines.append("")
    sections.append(s)
    return s


def numbers_to_check(text, open_numbers):
    """Issues PLAN.md has a section for that are not in the open list and not marked Closed yet:
    whether and when they were closed is asked from GitHub (one request each, once)."""
    _, sections = _split(text)
    return sorted({n for s in sections if (n := _issue_of(s)) and n not in open_numbers and not _get(s, "Closed")})


def sync(text, issues, claims, closed, today):
    """(PLAN.md text in step with the issues, [what changed] for the commit message).

    `issues`: open issues (github.open_issues()); `claims`: {number: Claim}; `closed`: {number:
    "YYYY-MM-DD"} for numbers_to_check() that turned out closed.
    """
    head, sections = _split(text if text is not None else plan.NEW_PLAN)
    changes = []
    for issue in sorted(issues, key=lambda i: i["number"]):
        n, claim = issue["number"], claims.get(issue["number"])
        owner = ", ".join(issue.get("assignees") or []) or (claim.user if claim else "")
        s = _find(sections, n)
        if s is None:
            if not owner:
                continue                       # nobody has it: not in the plan yet
            start = date.fromisoformat(claim.updated_at[:10]) if claim and claim.updated_at else today
            due = date.fromisoformat(issue["due"]) if issue.get("due") else None
            end_set = bool(due and due >= start)
            _append(sections, Task(f"#{n}", _title(issue["title"]), owner, start, due if end_set else start,
                                   files=list(claim.files) if claim else [], end_set=end_set))
            changes.append(f"add #{n}")
            continue
        if _set(s, "Closed", None):
            changes.append(f"reopen #{n}")
        if s.id != f"#{n}":
            continue                           # a task people wrote: its title and owner are theirs
        title = _title(issue["title"])
        if s.title != title:
            s.title, s.lines[0] = title, f"## #{n} — {title}"
            changes.append(f"retitle #{n}")
        if owner and _set(s, "Owner", owner):
            changes.append(f"owner of #{n}")
        if claim and claim.files and _set(s, "Files", _files(claim.files)):
            changes.append(f"files of #{n}")
    for s in sections:
        n = _issue_of(s)
        if n and closed.get(n) and _set(s, "Closed", closed[n]):
            changes.append(f"close #{n}")
    return _join(head, sections), changes


def set_dates(text, number, title, owner, start, end):
    """(PLAN.md text with issue `number`'s Start and End set, [what changed]): from Claim, after the
    user dragged their task's ends. Adds the section when the issue has none yet."""
    head, sections = _split(text if text is not None else plan.NEW_PLAN)
    s = _find(sections, number)
    if s is None:
        _append(sections, Task(f"#{number}", _title(title), owner, start, end))
        return _join(head, sections), [f"add #{number} {start:%m/%d}–{end:%m/%d}"]
    changed = _set(s, "Start", start.isoformat())
    changed = _set(s, "End", end.isoformat()) or changed
    return _join(head, sections), [f"dates of #{number}: {start:%m/%d}–{end:%m/%d}"] if changed else []


def set_after(text, number, title, owner, after, today):
    """(PLAN.md text with issue `number`'s After set to `after`, [what changed]): from Claim. Adds the
    section (starting `today`, no End) when the issue has none yet."""
    head, sections = _split(text if text is not None else plan.NEW_PLAN)
    s = _find(sections, number)
    added = s is None
    if added:
        s = _append(sections, Task(f"#{number}", _title(title), owner, today, today, end_set=False))
    changed = _set(s, "After", ", ".join(after) if after else None)
    changes = ([f"add #{number}"] if added else []) + ([f"after of #{number}: {', '.join(after) or 'none'}"]
                                                         if changed else [])
    return _join(head, sections), changes


def add_tasks(text, tasks):
    """(PLAN.md text with `tasks` added, [what changed]): new tasks (Save to plan)."""
    new, saved = plan.with_tasks(text, tasks)
    return new, [f"add {t.id}" for t in saved]


# --- Committing ---

@dataclass
class Result:
    text: str                                       # PLAN.md as edited, saved or not
    saved: list = field(default_factory=list)       # changes committed
    unsaved: list = field(default_factory=list)     # changes that could not be committed
    warnings: list = field(default_factory=list)

    @property
    def tasks(self):
        return plan.parse(self.text)[0]


def message(changes):
    return "Sync PLAN.md: " + ", ".join(changes)


def _seed(repo, base):
    """The text a new plan branch starts from: PLAN.md on `base` if it has one."""
    if subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{base}:{PLAN_FILE}"],
                      capture_output=True).returncode == 0:
        return plan.lf(git(repo, "show", f"{base}:{PLAN_FILE}"))
    return None


def commit(repo, base, edit, owner_name=None, author="impactmap", write=True):
    """Read PLAN.md, apply `edit` (text -> (text, changes)) and commit the result. Returns a Result.

    `owner_name`: (owner, name) for a GitHub repository, None for a local one. A commit that loses
    to someone else's is done again on their text, up to TRIES times.
    """
    if not owner_name:
        return _commit_local(repo, base, edit, author, write)
    warning = ""
    for _ in range(TRIES):
        try:
            found = github.read_file(*owner_name, PLAN_FILE, PLAN_BRANCH)
        except Exception as e:
            text = plan.read_text(repo, base)
            new, changes = edit(text)
            return Result(new, unsaved=changes, warnings=[
                f"Could not read {PLAN_FILE} from GitHub ({e}); showing the plan as last fetched."])
        text, sha = (plan.lf(found[0]), found[1]) if found else (_seed(repo, base), None)
        new, changes = edit(text)
        if found is None:
            changes = [f"create {PLAN_BRANCH}", *changes]
        if not changes:
            return Result(new)
        if not (write and writing_enabled()):
            return Result(new, unsaved=changes)
        try:
            if found:
                github.write_file(*owner_name, PLAN_FILE, PLAN_BRANCH, new, sha, message(changes))
            else:
                github.create_branch(*owner_name, PLAN_BRANCH, PLAN_FILE, new, message(changes))
            return Result(new, saved=changes)
        except github.Conflict as e:
            warning = str(e)
            continue
        except github.WriteError as e:
            return Result(new, unsaved=changes, warnings=[_not_saved(changes, e)])
    return Result(new, unsaved=changes, warnings=[_not_saved(changes, warning)])


def _not_saved(changes, why):
    return (f"Not saved to {PLAN_FILE} on `{PLAN_BRANCH}` ({', '.join(changes)}): {why} "
            "The timeline uses these changes for now.")


def _commit_local(repo, base, edit, author, write):
    error = ""
    for _ in range(TRIES):
        text = plan.read_text(repo, base)
        new, changes = edit(text)
        if not changes:
            return Result(new)
        if not (write and writing_enabled()):
            return Result(new, unsaved=changes)
        try:
            plan.commit_local(repo, new, message(changes), author)
            return Result(new, saved=changes)
        except RuntimeError as e:          # the branch moved in between: read it again
            error = e
    return Result(new, unsaved=changes, warnings=[_not_saved(changes, error)])


def sync_edit(owner_name, issues, claims, today):
    """An edit for commit(): PLAN.md in step with `issues` and `claims` (closed issues asked of GitHub)."""
    open_numbers = {i["number"] for i in issues}

    def edit(text):
        closed = {}
        for n in numbers_to_check(text if text is not None else "", open_numbers):
            try:
                closed[n] = github.issue_closed(*owner_name, n)
            except Exception:
                pass                         # asked again on the next sync
        return sync(text, issues, claims, closed, today)
    return edit


def then(*edits):
    """One edit for commit() made of several, applied in order; their changes add up."""
    def edit(text):
        changes = []
        for one in edits:
            text, changed = one(text)
            changes += changed
        return text, changes
    return edit


def sync_github(repo, base, owner_name, issues, claims, today, write=True):
    """PLAN.md from GitHub's plan branch brought in step with `issues` and `claims`; a Result.

    The page calls it with write=False: opening a repository never writes to it. The sync is saved
    with the next Save to plan or Claim (then(sync_edit(...), their edit)).
    """
    return commit(repo, base, sync_edit(owner_name, issues, claims, today), owner_name, write=write)

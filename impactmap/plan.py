"""The team plan: tasks written in PLAN.md on the plan branch, their status read from git.

PLAN.md lives on PLAN_BRANCH, a branch that holds only that file, so every change to the plan is a
commit there (plan_sync.py keeps it in step with GitHub issues). A repository without that branch
yet is read from its base branch. PLAN.md holds what people decide (who does what, when, after
which task, in which files); whether a task has started or is done is never written there, it
comes from its branch. One section per task:

    ## T3 — Dependency arrows
    **Owner:** Sheng-Wei
    **Start:** 2026-12-15
    **End:** 2026-12-16
    **Branch:** t3-dependency-arrows
    **After:** T1
    **Files:** `impactmap/plan.py`
    **Issue:** #41

    > What the task is for, in a few lines (optional): quoted, so that no line of it can be read
    > as a field, a heading or a code fence.

A section for a GitHub issue has the issue as its id (`## #12 — Add export`) and needs no Issue
line. Only Owner and Start are required. Without End the task lasts OPEN_DAYS; `**Closed:**` is
the day its issue was closed. Quoted lines (`> `) are its description; other lines in a section are
free text and are ignored.
"""
import re
import subprocess
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from impactmap.github import CLOSES_RE, issue_in_branch_name
from impactmap.repo_scan import git, in_flight_branches

PLAN_FILE = "PLAN.md"
PLAN_BRANCH = "impactmap/plan"     # holds only PLAN_FILE; every change to the plan is a commit there
OPEN_DAYS = 4                      # a task without End lasts this many days, its start included
ISSUE_ID_RE = re.compile(r"^#(\d+)$")
HEADING_RE = re.compile(r"^##\s+(\S+)\s+[—–-]+\s+(.+?)\s*$")
FIELD_RE = re.compile(r"^\*\*(\w+):\*\*\s*(.*?)\s*$")
# "Merge pull request #40 from org/feat/x" (GitHub) or "Merge branch 'feat/x'" (git merge).
MERGE_RE = re.compile(r"^Merge (?:pull request #\d+ from [^/\s]+/(\S+)|branch '([^']+)')")


@dataclass
class Task:
    id: str
    title: str
    owner: str
    start: date
    end: date
    branch: str = ""
    after: list = field(default_factory=list)
    files: list = field(default_factory=list)
    issue: int = 0
    changed: list = field(default_factory=list)     # files its branch really changes: from git, never in PLAN.md
    closed: date = None      # the day its issue was closed (**Closed:**), from GitHub
    end_set: bool = True     # False: no End in PLAN.md, `end` is only OPEN_DAYS after the start
    description: str = ""    # the section's quoted lines, without the "> "

    @property
    def off_plan(self):
        """Files its branch changes although PLAN.md does not list them."""
        return [f for f in self.changed if f not in self.files]

    @property
    def all_files(self):
        """What it plans to change and what it already changed: either can collide with other work."""
        return self.files + self.off_plan


@dataclass
class Unplanned:
    """A branch or open pull request that no unfinished task in PLAN.md names."""
    branch: str
    title: str               # the pull request's title, else the branch name
    owner: str               # GitHub login for a pull request, else the last commit's author name
    email: str               # that author's email ("" for a pull request)
    files: list
    days: list               # days of its commits, oldest first

    @property
    def id(self):
        return f"branch:{self.branch}"


def _items(value):
    """`a b.md`, `c.py` -> ["a b.md", "c.py"]: backticks keep a name with spaces whole."""
    quoted = re.findall(r"`([^`]+)`", value)
    return quoted if quoted else [v.strip("`") for v in re.split(r"[,\s]+", value) if v.strip("`")]


def _sections(text):
    """(id, title, {field: value}) per `## ` heading, skipping fenced code blocks."""
    sections, fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        heading = HEADING_RE.match(line)
        if heading:
            sections.append((heading[1], heading[2], {}))
            continue
        if line.startswith(">") and sections:          # the description (">" is never a field name)
            sections[-1][2].setdefault(">", []).append(line[1:].removeprefix(" "))
            continue
        found = FIELD_RE.match(line.lstrip("- "))
        if found and sections:
            sections[-1][2][found[1].lower()] = found[2]
    return sections


def parse(text):
    """(tasks, warnings). A task with a problem is left out and named in a warning; the rest are kept."""
    tasks, warnings = [], []
    for tid, title, fields in _sections(text):
        missing = [name for name in ("Owner", "Start") if not fields.get(name.lower())]
        if missing:
            warnings.append(f"{tid}: missing {', '.join(missing)}; left out.")
            continue
        try:
            start = date.fromisoformat(fields["start"])
            end = date.fromisoformat(fields["end"]) if fields.get("end") else None
            closed = date.fromisoformat(fields["closed"]) if fields.get("closed") else None
        except ValueError:
            warnings.append(f"{tid}: dates must look like 2026-12-15, got "
                            + " and ".join(repr(fields[k]) for k in ("start", "end", "closed") if fields.get(k))
                            + "; left out.")
            continue
        end_set = end is not None
        end = end or start + timedelta(days=OPEN_DAYS - 1)
        if end < start:
            warnings.append(f"{tid}: End is before Start; left out.")
            continue
        if any(t.id == tid for t in tasks):
            warnings.append(f"{tid}: a second task with this id; left out.")
            continue
        issue = re.sub(r"\D", "", fields.get("issue", "")) or (ISSUE_ID_RE.match(tid) or [None, ""])[1]
        tasks.append(Task(tid, title, fields["owner"], start, end, branch=fields.get("branch", ""),
                          after=_items(fields.get("after", "")), files=_items(fields.get("files", "")),
                          issue=int(issue) if issue else 0, closed=closed, end_set=end_set,
                          description="\n".join(fields.get(">", [])).strip()))
    ids = {t.id for t in tasks}
    for t in tasks:
        unknown = [a for a in t.after if a not in ids or a == t.id]
        if unknown:
            warnings.append(f"{t.id}: After names {', '.join(unknown)}, not another task in the plan; ignored.")
            t.after = [a for a in t.after if a not in unknown]
    return tasks, warnings


def entry(task):
    """The PLAN.md section for `task`; parse() reads it back unchanged."""
    lines = [f"## {task.id} — {' '.join(task.title.split())}", f"**Owner:** {task.owner}",
             f"**Start:** {task.start.isoformat()}"]
    if task.end_set:
        lines.append(f"**End:** {task.end.isoformat()}")
    if task.branch:
        lines.append(f"**Branch:** {task.branch}")
    if task.after:
        lines.append(f"**After:** {', '.join(task.after)}")
    if task.files:
        lines.append(f"**Files:** {', '.join(f'`{f}`' for f in task.files)}")
    if task.issue and task.id != f"#{task.issue}":
        lines.append(f"**Issue:** #{task.issue}")
    if task.closed:
        lines.append(f"**Closed:** {task.closed.isoformat()}")
    if task.description.strip():
        lines.append("")
        lines += [f"> {line}".rstrip() for line in task.description.strip().splitlines()]
    return "\n".join(lines) + "\n"


def next_id(tasks):
    numbers = [int(t.id[1:]) for t in tasks if re.fullmatch(r"T\d+", t.id)]
    return f"T{max(numbers, default=0) + 1}"


def renumber(drafts, tasks):
    """`drafts`, numbered again after `tasks` when one of their ids is already used there.

    Two people can add a task at the same time and both get the next id. The drafts keep their
    order, After follows them to their new ids, and a branch named after the old id gets the new one.
    """
    if not {d.id for d in drafts} & {t.id for t in tasks}:
        return drafts
    first = int(next_id(tasks)[1:])
    moved = {d.id: f"T{first + k}" for k, d in enumerate(drafts)}
    result = []
    for d in drafts:
        new = moved.get(d.id, d.id)
        branch = branch_name(new, d.title) if new != d.id and d.branch == branch_name(d.id, d.title) else d.branch
        result.append(replace(d, id=new, branch=branch, after=[moved.get(a, a) for a in d.after]))
    return result


def branch_name(task_id, title):
    words = re.findall(r"[a-z0-9]+", title.lower())
    return "-".join([task_id.lower(), *words])


def _has_plan(repo, ref):
    return subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{ref}:{PLAN_FILE}"],
                          capture_output=True).returncode == 0


def plan_ref(repo, base):
    """Where PLAN.md is read from: the plan branch here, else GitHub's as last fetched, else `base`
    (a repository whose plan branch does not exist yet)."""
    return next((r for r in (PLAN_BRANCH, f"origin/{PLAN_BRANCH}") if _has_plan(repo, r)), base)


def lf(text):
    """`text` with LF line endings. A PLAN.md committed with CRLF (Windows) would otherwise get
    mixed endings when a section is added, since git() no longer converts them on read."""
    return None if text is None else text.replace("\r\n", "\n")


def read_text(repo, base):
    """PLAN.md's text from plan_ref(), or None when there is none."""
    ref = plan_ref(repo, base)
    return lf(git(repo, "show", f"{ref}:{PLAN_FILE}")) if _has_plan(repo, ref) else None


def read(repo, base):
    """(tasks, warnings) from PLAN.md on the plan branch (or `base`), or None when there is none."""
    text = read_text(repo, base)
    return None if text is None else parse(text)


def _branch_names(repo, base, prs=()):
    """(branches merged into `base`, by their merge commits; branches that exist here or have an open PR)."""
    merged = set()
    for subject in git(repo, "log", "--merges", "--format=%s", base).splitlines():
        found = MERGE_RE.match(subject)
        if found:
            merged.add(found[1] or found[2])
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes").split()
    existing = {r.removeprefix("refs/heads/") for r in refs if r.startswith("refs/heads/")}
    existing |= {r.removeprefix("refs/remotes/").split("/", 1)[-1] for r in refs if r.startswith("refs/remotes/")}
    existing |= {p["branch"] for p in prs}
    return merged, existing


def link_branches(tasks, merged, existing, prs=()):
    """`tasks`, where a task with an issue but no Branch line gets the branch made for that issue.

    Claim and Save to plan write no Branch: the branch comes later, named like `12-add-export` or
    `issue-12`, or from a pull request that says "Closes #12". A merged branch wins over one in
    progress; a branch another task names in PLAN.md is never taken.
    """
    named = {t.branch for t in tasks if t.branch}
    closes = {}
    for p in prs:
        for n in CLOSES_RE.findall(p.get("body") or ""):
            closes.setdefault(int(n), set()).add(p["branch"])

    def issue_branch(number):
        for names in (merged, existing):
            found = sorted(b for b in names - named
                           if issue_in_branch_name(b) == number or b in closes.get(number, ()))
            if found:
                return found[0]
        return ""

    return [replace(t, branch=issue_branch(t.issue)) if t.issue and not t.branch and issue_branch(t.issue) else t
            for t in tasks]


def linked(repo, base, tasks, prs=()):
    """link_branches() with the branches of `repo`: the tasks as statuses() sees them."""
    return link_branches(tasks, *_branch_names(repo, base, prs), prs)


def statuses(repo, base, tasks, prs=()):
    """{task id: "done" | "in progress" | "waiting" | "not started"}, from git only.

    done: a merge commit on `base` names the task's branch (a deleted branch still counts).
    in progress: the branch exists here, or an open pull request comes from it.
    waiting: not started, and a task it is After is not done yet.
    A task without a Branch line uses its issue's branch (link_branches()).
    """
    merged, existing = _branch_names(repo, base, prs)
    tasks = link_branches(tasks, merged, existing, prs)

    status = {}
    for t in tasks:
        if t.branch and t.branch in merged:
            status[t.id] = "done"
        elif t.branch and t.branch in existing:
            status[t.id] = "in progress"
        else:
            status[t.id] = "not started"
    for t in tasks:
        if status[t.id] == "not started" and any(status[a] != "done" for a in t.after):
            status[t.id] = "waiting"
    return status


@dataclass
class Track:
    """What git shows of a task's branch: its commit days and the day it was merged (None: not yet)."""
    commits: list = field(default_factory=list)
    merged: date = None


def _days(text):
    return [date.fromisoformat(d) for d in text.split()]


def history(repo, base, tasks, prs=()):
    """{task id: Track} from git, for the timeline: what actually happened, as opposed to the plan.

    A merged branch is found by its merge commit on `base` (its commits are the merged side); a branch
    in progress by its ref here, a remote's, or the pr/<number> ref an open pull request was fetched as.
    """
    merges = {}
    for line in git(repo, "log", "--merges", "--format=%H %cs %s", base).splitlines():
        sha, day, subject = line.split(" ", 2)
        found = MERGE_RE.match(subject)
        if found and (found[1] or found[2]) not in merges:
            merges[found[1] or found[2]] = (sha, date.fromisoformat(day))
    refs = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes").split()
    pr_refs = {p["branch"]: f"pr/{p['number']}" for p in prs}
    tracks = {}
    for t in tasks:
        if not t.branch:
            continue
        if t.branch in merges:
            sha, day = merges[t.branch]
            tracks[t.id] = Track(_days(git(repo, "log", "--format=%cs", f"{sha}^1..{sha}^2")), day)
            continue
        ref = next((r for r in [t.branch, pr_refs.get(t.branch, "")] if r in refs), None) or next(
            (r for r in refs if r.split("/", 1)[-1] == t.branch), None)
        if ref:
            tracks[t.id] = Track(_days(git(repo, "log", "--format=%cs", f"{base}..{ref}")))
    return tracks


def in_flight(repo, base):
    """[(Branch, days of its commits)] for unmerged branches: what match_branches() takes."""
    return [(b, [date.fromisoformat(d) for d in git(repo, "log", "--format=%cs", f"{base}..{b.name}").split()])
            for b in in_flight_branches(repo, base)]


def match_branches(tasks, status, in_flight, prs=()):
    """(tasks with `changed` filled in from their branches, [Unplanned] for the branches left over).

    `in_flight`: [(repo_scan.Branch, commit days)]. A finished task does not take a branch: if its
    branch got new commits after the merge, that is work the plan does not show.
    """
    pr_of = {f"pr/{p['number']}": p for p in prs}
    heads = {p["branch"] for p in prs}
    named = {t.branch for t in tasks if t.branch and status.get(t.id) != "done"}
    changed, others = {}, []
    for b, days in in_flight:
        pr = pr_of.get(b.name)
        # A PR from this repository is also fetched as origin/<head>; keep only the PR.
        if not pr and b.name.startswith("origin/") and b.name.split("/", 1)[1] in heads:
            continue
        name = pr["branch"] if pr else b.name.removeprefix("origin/")
        if name in named:
            changed.setdefault(name, []).extend(f for f in b.files if f not in changed.get(name, []))
        else:
            others.append(Unplanned(name, pr["title"] if pr else name, pr["login"] if pr else b.author,
                                    "" if pr else b.email, b.files, sorted(days)))

    def changed_by(t):       # tasks can share a branch: a file another one plans there is not this one's
        theirs = {f for o in tasks if o.id != t.id and o.branch == t.branch for f in o.files}
        return [f for f in changed[t.branch] if f in t.files or f not in theirs]

    return [replace(t, changed=changed_by(t)) if t.branch in changed and status.get(t.id) != "done" else t
            for t in tasks], others


def overlaps(tasks, status, files):
    """[(task, files it shares with `files`)] for tasks not done yet, in plan order."""
    found = []
    for t in tasks:
        shared = [f for f in files if f in t.all_files]
        if shared and status.get(t.id) != "done":
            found.append((t, shared))
    return found


@dataclass
class Step:
    """Some of a task's files, and the unfinished tasks they wait for (none: they can start now)."""
    files: list
    blockers: list
    ready: date                                     # the latest End among the blockers, or today
    before: list = field(default_factory=list)      # tasks that start on these files later: go first
    both: list = field(default_factory=list)        # [(task, file)]: both branches already changed it, nobody waits


def steps(files, tasks, status, today, skip="", started=False):
    """Split a task's files into steps by what each one waits for; recomputed from git on every view.

    A file waits for the unfinished tasks that list it or already changed it, except tasks that have
    not started and either start later or come after this one (`started`: this task is already in progress): those go in
    `before`, finish the file before they begin. A file that this task and another one already changed
    goes in `both`: they agree who merges first. Files waiting for the same tasks form one step.
    Free steps come first, then by the day their blockers are due.
    """
    own = next((t for t in tasks if t.id == skip), None)
    own_branch = own.branch if own else ""
    found = {}
    for f in files:
        blockers, before, both = [], [], []
        for t in tasks:
            if t.id == skip or f not in t.all_files or status.get(t.id) == "done" or (
                    own_branch and t.branch == own_branch):        # one branch cannot wait for itself
                continue
            if own and f in own.changed and f in t.changed:         # waiting would hold up both sides
                both.append((t, f))
                continue
            later = status.get(t.id) in ("not started", "waiting", "draft") and (started or t.start > today)
            (before if later else blockers).append(t)
        key = tuple(t.id for t in blockers)
        if key not in found:
            found[key] = Step([], blockers, max([today] + [t.end for t in blockers]))
        found[key].files.append(f)
        found[key].both += both
        found[key].before += [t for t in before if t not in found[key].before]
    return sorted(found.values(), key=lambda s: (bool(s.blockers), s.ready))


def schedule(task_steps, today):
    """(start, end, after ids) for a new task: start today when a step is free, else when the first is.

    After lists only what blocks every step, so a task with work to do now is never "waiting".
    """
    if not task_steps:
        return today, today, []
    first = task_steps[0]
    start = first.ready if first.blockers else today
    after = [t.id for t in first.blockers]
    return start, max(start, task_steps[-1].ready), after


def notes(tasks, status, today):
    """{task id: note} for tasks running late, started before a task they are After, or changing
    files their plan does not list."""
    found = {}
    for t in tasks:
        if status.get(t.id) == "draft":
            continue
        if status.get(t.id) != "done" and t.end < today:
            found[t.id] = f"overdue: due {t.end:%m/%d}"
        elif status.get(t.id) == "in progress":
            early = [a for a in t.after if status.get(a) != "done"]
            if early:
                found[t.id] = f"started before {', '.join(early)} is done"
        if status.get(t.id) != "done" and t.off_plan:
            n = len(t.off_plan)
            extra = f"changes {n} file{'' if n == 1 else 's'} not in its plan"
            found[t.id] = f"{found[t.id]} · {extra}" if t.id in found else extra
    return found


def with_tasks(text, tasks):
    """(PLAN.md `text` with `tasks` added at the end, the tasks as added): an id someone else
    used in the meantime moves to the next free one."""
    text = text if text is not None else NEW_PLAN
    tasks = renumber(tasks, parse(text)[0])
    return text.rstrip("\n") + "\n\n" + "\n\n".join(entry(t) for t in tasks), tasks


NEW_PLAN = (f"# Plan\n\nThe team's tasks, kept by Impact Map on the `{PLAN_BRANCH}` branch: every change is a "
            "commit there. Sections for GitHub issues follow the issues (title, owner, closed); their "
            "Start and End are only set by people.\n")


def commit_local(repo, text, message, author):
    """Commit `text` as PLAN.md on the local plan branch, which is made the first time (no parent).

    Nothing is checked out: the branch holds only PLAN.md, written with git's plumbing, so the
    working tree and the current branch stay as they are.
    """
    text = text.rstrip("\n") + "\n"
    blob = git(repo, "hash-object", "-w", "--stdin", input=text).strip()
    tree = git(repo, "mktree", input=f"100644 blob {blob}\t{PLAN_FILE}\n").strip()
    parent = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", PLAN_BRANCH],
                            capture_output=True, encoding="utf-8").stdout.strip()
    who = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": f"{author}@users.noreply.github.com",
           "GIT_COMMITTER_NAME": author, "GIT_COMMITTER_EMAIL": f"{author}@users.noreply.github.com"}
    commit = git(repo, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", message, env=who).strip()
    # Only moves the branch if nobody else moved it since `parent` was read.
    git(repo, "update-ref", f"refs/heads/{PLAN_BRANCH}", commit, parent or "0" * 40)
    return commit


def append(repo, base, tasks, author):
    """Commit `tasks` at the end of PLAN.md on the local plan branch (a local repository).

    Returns the tasks as saved: an id someone else saved in the meantime moves to the next free one.
    """
    text, tasks = with_tasks(read_text(repo, base), tasks)
    commit_local(repo, text, f"Plan {', '.join(t.id for t in tasks)}", author)
    return tasks

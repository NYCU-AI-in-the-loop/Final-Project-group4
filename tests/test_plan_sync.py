"""PLAN.md on the plan branch: synced from GitHub issues, committed on change (fake GitHub only)."""
import subprocess
from datetime import date

import pytest

from impactmap import github, plan, plan_sync, timeline
from impactmap.claims import Claim
from impactmap.diagram import Card

TODAY = date(2026, 12, 20)

PLAN = """# Plan

Notes people wrote stay as they are.

## T1 — Export
**Owner:** ann
**Start:** 2026-12-10
**End:** 2026-12-12
**Issue:** #5
Free text under a task stays too.

## #7 — Old title
**Owner:** bob
**Start:** 2026-12-15
**End:** 2026-12-18
"""


def issue(n, title="t", assignees=(), due=""):
    return {"number": n, "title": title, "assignees": list(assignees), "due": due}


def section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + 1)
    return text[start:end if end != -1 else None]


def test_parse_reads_issue_sections_closed_days_and_an_optional_end():
    tasks, warnings = plan.parse("## #12 — Add export\n**Owner:** kiki\n**Start:** 2026-12-20\n"
                                 "**Closed:** 2026-12-22\n")
    t = tasks[0]
    assert warnings == [] and (t.id, t.issue, t.closed) == ("#12", 12, date(2026, 12, 22))
    assert not t.end_set and t.end == date(2026, 12, 23)           # no End: OPEN_DAYS, its start included
    assert plan.parse(plan.entry(t))[0] == [t]                     # written back the same way, without End
    assert "**Issue:**" not in plan.entry(t)                       # the id already says which issue


def test_an_assigned_or_claimed_issue_gets_a_section_and_an_unclaimed_one_does_not():
    claims = {9: Claim("cat", ["a.py"], updated_at="2026-12-18T09:00:00Z")}
    issues = [issue(8, "Nobody has it"), issue(9, "Claimed"), issue(10, "With a milestone", ["dan", "eve"], "2026-12-30")]
    text, changes = plan_sync.sync(PLAN, issues, claims, {}, TODAY)
    assert changes == ["add #9", "add #10"]
    tasks = {t.id: t for t in plan.parse(text)[0]}
    assert "#8" not in tasks
    # A claim starts on its claim's day; nothing says when it ends.
    assert (tasks["#9"].owner, tasks["#9"].start, tasks["#9"].end_set) == ("cat", date(2026, 12, 18), False)
    # Assigned: starts today, ends when its milestone is due.
    assert (tasks["#10"].owner, tasks["#10"].start, tasks["#10"].end) == ("dan, eve", TODAY, date(2026, 12, 30))
    assert text.startswith(PLAN.rstrip("\n"))                     # everything already there is kept as it was
    assert plan_sync.sync(text, issues, claims, {}, TODAY) == (text, [])     # nothing new: nothing to commit


def test_title_and_owner_follow_github_but_dates_are_never_changed():
    text, changes = plan_sync.sync(PLAN, [issue(7, "New title", ["zoe"]), issue(5, "Renamed", ["yan"])],
                                   {}, {}, TODAY)
    assert changes == ["retitle #7", "owner of #7"]
    assert section(text, "## #7") == "## #7 — New title\n**Owner:** zoe\n**Start:** 2026-12-15\n**End:** 2026-12-18\n"
    # T1 is people's own task about #5: its title and owner stay theirs.
    assert "## T1 — Export\n**Owner:** ann" in text


def test_an_issue_that_loses_its_assignee_keeps_its_section_and_last_owner():
    text, changes = plan_sync.sync(PLAN, [issue(7, "Old title")], {}, {}, TODAY)
    assert changes == [] and text == PLAN


def test_closing_marks_the_day_and_reopening_takes_it_away_and_end_stays():
    assert plan_sync.numbers_to_check(PLAN, {7}) == [5]             # #5 is not open: ask GitHub when it closed
    closed, changes = plan_sync.sync(PLAN, [], {}, {5: "2026-12-19", 7: "2026-12-20"}, TODAY)
    assert changes == ["close #5", "close #7"]
    assert "**Issue:** #5\n**Closed:** 2026-12-19\nFree text under a task stays too." in closed
    assert plan_sync.numbers_to_check(closed, set()) == []          # asked once
    reopened, changes = plan_sync.sync(closed, [issue(7, "Old title", ["bob"])], {}, {5: "2026-12-19"}, TODAY)
    assert changes == ["reopen #7"]
    assert section(reopened, "## #7") == section(PLAN, "## #7")     # End is still there


def test_set_dates_saves_the_days_i_dragged_to_on_claim():
    text, changes = plan_sync.set_dates(PLAN, 7, "Old title", "bob", date(2026, 12, 21), date(2026, 12, 26))
    assert changes == ["dates of #7: 12/21–12/26"]
    assert "**Start:** 2026-12-21\n**End:** 2026-12-26" in section(text, "## #7")
    text, changes = plan_sync.set_dates(PLAN, 12, "Bulk delete", "kiki", TODAY, date(2026, 12, 23))
    assert changes == ["add #12 12/20–12/23"]
    assert plan.parse(text)[0][-1] == plan.Task("#12", "Bulk delete", "kiki", TODAY, date(2026, 12, 23), issue=12)


class FakeGitHub:
    """PLAN.md on the plan branch of one repository, with a teammate who can commit first."""

    def __init__(self, monkeypatch, text=None):
        self.text, self.sha, self.commits, self.before_write = text, "s0", [], []
        monkeypatch.setattr(github, "read_file", self.read_file)
        monkeypatch.setattr(github, "write_file", self.write_file)
        monkeypatch.setattr(github, "create_branch", self.create_branch)
        monkeypatch.setattr(github, "issue_closed", lambda owner, name, n: "")

    def read_file(self, owner, name, path, branch):
        assert (path, branch) == ("PLAN.md", "impactmap/plan")
        return None if self.text is None else (self.text, self.sha)

    def write_file(self, owner, name, path, branch, text, sha, message):
        if self.before_write:
            self.before_write.pop(0)()                 # someone else commits in between
        if sha != self.sha:
            raise github.Conflict("changed")
        self.text, self.sha = text, f"s{len(self.commits) + 1}"
        self.commits.append(message)

    def create_branch(self, owner, name, branch, path, text, message):
        self.text = text
        self.commits.append(message)


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "PLAN.md").write_text(PLAN)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "plan")
    return tmp_path


def test_the_first_sync_makes_the_plan_branch_from_the_base_branchs_plan(monkeypatch, repo):
    hub = FakeGitHub(monkeypatch)
    result = plan_sync.sync_github(repo, "main", ("o", "r"), [issue(9, "New", ["cat"])], {}, TODAY)
    assert hub.commits == ["Sync PLAN.md: create impactmap/plan, add #9"]
    assert result.saved and not result.unsaved and hub.text.startswith(PLAN.rstrip("\n"))
    assert [t.id for t in result.tasks] == ["T1", "#7", "#9"]


def test_a_commit_that_loses_to_a_teammate_is_redone_on_their_text(monkeypatch, repo):
    hub = FakeGitHub(monkeypatch, PLAN)

    def teammate():
        hub.text, hub.sha = hub.text + "\n## T2 — Theirs\n**Owner:** ann\n**Start:** 2026-12-20\n", "s-theirs"
    hub.before_write.append(teammate)
    result = plan_sync.sync_github(repo, "main", ("o", "r"), [issue(9, "Mine", ["cat"])], {}, TODAY)
    assert hub.commits == ["Sync PLAN.md: add #9"]
    assert [t.id for t in plan.parse(hub.text)[0]] == ["T1", "#7", "T2", "#9"]    # both kept
    assert result.text == hub.text


def test_nothing_is_written_when_writing_is_off_or_github_refuses(monkeypatch, repo):
    hub = FakeGitHub(monkeypatch, PLAN)
    monkeypatch.setenv("IMPACTMAP_PLAN_WRITE", "0")
    result = plan_sync.sync_github(repo, "main", ("o", "r"), [issue(9, "Mine", ["cat"])], {}, TODAY)
    assert hub.commits == [] and result.unsaved == ["add #9"] and "#9" in [t.id for t in result.tasks]

    monkeypatch.delenv("IMPACTMAP_PLAN_WRITE")

    def refuse(*a):
        raise github.WriteError("GitHub refused PLAN.md on impactmap/plan (HTTP 403).")
    monkeypatch.setattr(github, "write_file", refuse)
    result = plan_sync.sync_github(repo, "main", ("o", "r"), [issue(9, "Mine", ["cat"])], {}, TODAY)
    assert result.unsaved == ["add #9"] and "#9" in [t.id for t in result.tasks]   # the page still shows it
    assert "Not saved to PLAN.md on `impactmap/plan` (add #9): GitHub refused" in result.warnings[0]


def test_github_unreachable_falls_back_to_the_plan_as_last_fetched(repo):
    result = plan_sync.sync_github(repo, "main", ("o", "r"), [], {}, TODAY)      # conftest: GitHub is offline
    assert [t.id for t in result.tasks] == ["T1", "#7"] and "Could not read PLAN.md from GitHub" in result.warnings[0]


def test_a_local_repository_commits_to_its_plan_branch_without_touching_the_checkout(repo):
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    saved = plan.append(repo, "main", [plan.Task("T1", "Clash", "kiki", TODAY, TODAY)], "kiki")
    assert [t.id for t in saved] == ["T2"]                         # T1 was taken
    assert subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout == head
    assert (repo / "PLAN.md").read_text() == PLAN                  # the working tree is as it was
    assert plan.plan_ref(repo, "main") == "impactmap/plan"
    assert [t.id for t in plan.read(repo, "main")[0]] == ["T1", "#7", "T2"]
    files = subprocess.run(["git", "-C", str(repo), "ls-tree", "--name-only", "impactmap/plan"],
                           capture_output=True, text=True).stdout.split()
    assert files == ["PLAN.md"]                                    # the branch holds only the plan
    plan.append(repo, "main", [plan.Task("T3", "Next", "kiki", TODAY, TODAY)], "kiki")
    log = subprocess.run(["git", "-C", str(repo), "log", "--format=%s", "impactmap/plan"],
                         capture_output=True, text=True).stdout.split("\n")
    assert log[:2] == ["Plan T3", "Plan T2"]                       # every change is a commit


# --- The timeline ---

def card(id, kind="branch", **kw):
    kw.setdefault("author", "zoe")
    return Card(id=id, kind=kind, title=kw.pop("title", id), files=[], **kw)


def test_a_branch_whose_issue_was_closed_ends_on_the_closed_day():
    tasks = plan.parse("## #9 — Done already\n**Owner:** zoe\n**Start:** 2026-12-14\n**Closed:** 2026-12-18\n")[0]
    # The branch is linked by its name: the card has no issue, only open issues are linked.
    bars = timeline.bars([card("branch:9-x", branch="9-x", commits=["s"])], TODAY, {"s": "2026-12-15"}, tasks)
    assert (bars[0].end, bars[0].ongoing) == (date(2026, 12, 18), False)
    assert "issue closed 12/18" in bars[0].subtitle


def test_planned_tasks_without_a_card_are_drawn_and_others_are_not():
    tasks = plan.parse("## T1 — Has a branch\n**Owner:** a\n**Start:** 2026-12-18\n**Branch:** b\n\n"
                       "## T2 — Planned\n**Owner:** b, c\n**Start:** 2026-12-22\n**End:** 2026-12-24\n\n"
                       "## T3 — Done\n**Owner:** a\n**Start:** 2026-12-01\n**End:** 2026-12-02\n\n"
                       "## #4 — Closed issue\n**Owner:** a\n**Start:** 2026-12-01\n**Closed:** 2026-12-03\n")[0]
    status = {"T1": "in progress", "T2": "not started", "T3": "done", "#4": "not started"}
    bars = timeline.plan_bars(tasks, status, [card("branch:b", branch="b", commits=["s"])], TODAY)
    assert [(b.card_id, b.kind, b.people, b.start, b.end) for b in bars] == [
        ("plan:T2", "plantask", ["b", "c"], date(2026, 12, 22), date(2026, 12, 24))]


def test_my_task_can_be_dragged_but_never_starts_before_today_or_ends_before_it_starts():
    assert timeline.draft_dates(TODAY) == (TODAY, date(2026, 12, 23))
    assert timeline.draft_dates(TODAY, (date(2026, 12, 10), date(2026, 12, 9))) == (TODAY, TODAY)
    mine = timeline.my_bar("Mine", "new feature", "kiki", TODAY, (date(2026, 12, 21), date(2026, 12, 30)))
    assert (mine.start, mine.end, mine.ongoing, mine.resizable) == (date(2026, 12, 21), date(2026, 12, 30), False, True)
    out = timeline.html([mine], TODAY, {"draft": ("mine", "You")})
    assert 'data-from="2026-12-21" data-to="2026-12-30"' in out and out.count('class="imt-handle ') == 2
    # The chart runs DAYS_AFTER past my task's end, so that it can be dragged further.
    assert f'--n:{timeline.DAYS_BEFORE + 10 + timeline.DAYS_AFTER + 1}' in out
    others = timeline.html(timeline.bars([card("branch:a", branch="a", commits=["s"])], TODAY, {"s": "2026-12-19"}), TODAY)
    assert "imt-handle" not in others and "data-from" not in others


def test_a_claims_files_go_into_its_section_and_follow_the_claim():
    """The notification and the timeline compare PLAN.md's Files: a claimed issue's come from its claim."""
    claims = {9: Claim("cat", ["a.py", "b.py"], updated_at="2026-12-18T09:00:00Z")}
    text, _ = plan_sync.sync(PLAN, [issue(9, "Claimed")], claims, {}, TODAY)
    assert {t.id: t for t in plan.parse(text)[0]}["#9"].files == ["a.py", "b.py"]
    claims[9] = Claim("cat", ["c.py"], updated_at="2026-12-19T09:00:00Z")      # Update claim #9
    text, changes = plan_sync.sync(text, [issue(9, "Claimed")], claims, {}, TODAY)
    assert changes == ["files of #9"] and {t.id: t for t in plan.parse(text)[0]}["#9"].files == ["c.py"]
    # Dates set on Claim (set_dates) come first, without files: the next sync adds them.
    dated, _ = plan_sync.set_dates(PLAN, 11, "New", "cat", TODAY, TODAY)
    text, changes = plan_sync.sync(dated, [issue(11, "New")], {11: Claim("cat", ["d.py"])}, {}, TODAY)
    assert changes == ["files of #11"] and "**Files:** `d.py`" in section(text, "## #11")


def test_git_input_is_sent_as_bytes_so_windows_keeps_the_line_endings(monkeypatch, repo):
    """PR #46 review: on Windows, text sent to git in text mode turned "\\n" into "\\r\\n", so mktree
    named the file "PLAN.md\\r" and the local plan branch could not be read back."""
    import impactmap.repo_scan as repo_scan
    real, seen = subprocess.run, []

    def run(cmd, **kw):
        seen.append((kw.get("input"), kw.get("encoding"), kw.get("text")))
        return real(cmd, **kw)
    monkeypatch.setattr(repo_scan.subprocess, "run", run)
    plan.append(repo, "main", [plan.Task("T2", "Next", "kiki", TODAY, TODAY)], "kiki")
    sent = [i for i, _, _ in seen if i is not None]
    assert sent and all(isinstance(i, bytes) for i in sent)                  # never text mode
    assert all(enc is None and not text for i, enc, text in seen if i is not None)
    names = real(["git", "-C", str(repo), "ls-tree", "--name-only", "-z", "impactmap/plan"],
                 capture_output=True).stdout
    assert names == b"PLAN.md\x00"
    blob = real(["git", "-C", str(repo), "show", "impactmap/plan:PLAN.md"], capture_output=True).stdout
    assert b"\r" not in blob


def test_a_plan_committed_with_crlf_is_written_back_with_lf_only(monkeypatch, repo):
    """PR #46 review: git() keeps the bytes, so a CRLF PLAN.md got mixed endings when a section was added."""
    (repo / "PLAN.md").write_bytes(PLAN.replace("\n", "\r\n").encode())
    git(repo, "commit", "-qam", "crlf plan", "--allow-empty")   # Windows: the fixture is CRLF already
    assert "\r" not in plan.read_text(repo, "main")
    plan.append(repo, "main", [plan.Task("T2", "Next", "kiki", TODAY, TODAY)], "kiki")
    blob = subprocess.run(["git", "-C", str(repo), "show", "impactmap/plan:PLAN.md"], capture_output=True).stdout
    assert b"\r" not in blob and b"## T2" in blob
    hub = FakeGitHub(monkeypatch, PLAN.replace("\n", "\r\n"))       # the same file read from GitHub
    plan_sync.sync_github(repo, "main", ("o", "r"), [issue(9, "New", ["cat"])], {}, TODAY)
    assert hub.commits and "\r" not in hub.text


def test_a_saved_change_also_saves_the_sync_in_one_commit(monkeypatch, repo):
    hub = FakeGitHub(monkeypatch, PLAN)
    task = plan.Task("T2", "Gift notes", "kiki", TODAY, TODAY)
    edit = plan_sync.then(plan_sync.sync_edit(("o", "r"), [issue(9, "New", ["cat"])], {}, TODAY),
                          lambda text: plan_sync.add_tasks(text, [task]))
    result = plan_sync.commit(repo, "main", edit, ("o", "r"))
    assert hub.commits == ["Sync PLAN.md: add #9, add T2"] and result.saved == ["add #9", "add T2"]


def test_the_page_syncs_in_memory_only(monkeypatch, repo):
    hub = FakeGitHub(monkeypatch)
    result = plan_sync.sync_github(repo, "main", ("o", "r"), [issue(9, "New", ["cat"])], {}, TODAY, write=False)
    assert hub.commits == [] and not result.warnings and "#9" in [t.id for t in result.tasks]


def test_claim_saves_after_and_adds_the_section_when_missing():
    text, changes = plan_sync.set_after(PLAN, 7, "Old title", "bob", ["T1"], TODAY)
    assert changes == ["after of #7: T1"] and "**After:** T1" in section(text, "## #7")
    again, changes = plan_sync.set_after(text, 7, "Old title", "bob", ["T1"], TODAY)
    assert (again, changes) == (text, [])                          # nothing new: nothing to commit
    text, changes = plan_sync.set_after(PLAN, 12, "New", "cat", ["T1"], TODAY)
    assert changes == ["add #12", "after of #12: T1"]
    assert {t.id: t for t in plan.parse(text)[0]}["#12"].after == ["T1"]

import subprocess
from dataclasses import replace
from datetime import date

import pytest

from impactmap import plan
from impactmap.plan import Task

PLAN = """# Plan

Free text before the first task is ignored.

## T1 — Planning page
**Owner:** Hans
**Start:** 2026-12-13
**End:** 2026-12-15
**Branch:** feat/planning-page
**Files:** `impactmap/plan.py`, `app.py`

A line of description is ignored too.

## T2 — Notify when done
**Owner:** kiki
**Start:** 2026-12-13
**End:** 2026-12-15
**Branch:** notify
**Files:** app.py
**Issue:** #41

## T3 — Dependency arrows
**Owner:** Sheng-Wei
**Start:** 2026-12-15
**End:** 2026-12-16
**After:** T1
**Files:** impactmap/plan.py
"""


def test_parse_reads_every_field():
    tasks, warnings = plan.parse(PLAN)
    assert warnings == []
    assert [t.id for t in tasks] == ["T1", "T2", "T3"]
    t1, t2, t3 = tasks
    assert t1 == Task("T1", "Planning page", "Hans", date(2026, 12, 13), date(2026, 12, 15),
                      branch="feat/planning-page", files=["impactmap/plan.py", "app.py"])
    assert t2.issue == 41
    assert t3.after == ["T1"] and t3.branch == ""


def test_entry_round_trips_through_parse():
    tasks, _ = plan.parse(PLAN)
    assert plan.parse("\n".join(plan.entry(t) for t in tasks)) == (tasks, [])


def test_entry_leaves_out_empty_fields():
    text = plan.entry(Task("T9", "Docs", "Hans", date(2026, 12, 14), date(2026, 12, 14)))
    assert text == "## T9 — Docs\n**Owner:** Hans\n**Start:** 2026-12-14\n**End:** 2026-12-14\n"


def test_bad_tasks_are_skipped_with_a_warning_and_the_rest_are_kept():
    text = """## T1 — No dates
**Owner:** Hans

## T2 — Bad date
**Owner:** Hans
**Start:** 12/14
**End:** 2026-12-15

## T3 — Ends before it starts
**Owner:** Hans
**Start:** 2026-12-15
**End:** 2026-12-14

## T4 — Good
**Owner:** Hans
**Start:** 2026-12-14
**End:** 2026-12-15
**After:** T1, T9, T4

## T4 — Same id again
**Owner:** kiki
**Start:** 2026-12-14
**End:** 2026-12-15
"""
    tasks, warnings = plan.parse(text)
    assert [t.title for t in tasks] == ["Good"]
    assert tasks[0].after == []          # T1 was skipped, T9 does not exist, T4 is itself
    joined = "\n".join(warnings)
    for words in ("T1", "Start", "T2", "12/14", "T3", "before", "T9", "T4"):
        assert words in joined


def test_headings_inside_code_blocks_are_not_tasks():
    text = "Example:\n\n```markdown\n## T1 — Example\n**Owner:** x\n```\n"
    assert plan.parse(text) == ([], [])


def test_next_id_and_branch_name():
    tasks, _ = plan.parse(PLAN)
    assert plan.next_id(tasks) == "T4"
    assert plan.next_id([]) == "T1"
    assert plan.branch_name("T4", "Add export to CSV!") == "t4-add-export-to-csv"
    assert plan.branch_name("T4", "依賴箭頭") == "t4"


def test_overlaps_only_count_unfinished_tasks():
    tasks, _ = plan.parse(PLAN)
    status = {"T1": "in progress", "T2": "done", "T3": "waiting"}
    found = plan.overlaps(tasks, status, ["app.py", "impactmap/plan.py", "README.md"])
    assert [(t.id, shared) for t, shared in found] == [("T1", ["app.py", "impactmap/plan.py"]),
                                                       ("T3", ["impactmap/plan.py"])]


TODAY = date(2026, 12, 14)


def test_steps_put_free_files_first_and_group_the_rest_by_what_they_wait_for():
    tasks, _ = plan.parse(PLAN)
    status = {"T1": "in progress", "T2": "done", "T3": "waiting"}   # T3 starts 12-15, after today
    steps = plan.steps(["app.py", "impactmap/plan.py", "README.md"], tasks, status, TODAY)
    assert [(s.files, [t.id for t in s.blockers], s.ready, [t.id for t in s.before]) for s in steps] == [
        (["README.md"], [], TODAY, []),
        (["app.py", "impactmap/plan.py"], ["T1"], date(2026, 12, 15), ["T3"])]
    # Something can start now: start today, wait for nobody as a whole, end when the last step can.
    assert plan.schedule(steps, TODAY) == (TODAY, date(2026, 12, 15), [])
    # Everything waits: start when the first step can, after what blocks it.
    assert plan.schedule(plan.steps(["app.py"], tasks, status, TODAY), TODAY) == (
        date(2026, 12, 15), date(2026, 12, 15), ["T1"])
    assert plan.schedule([], TODAY) == (TODAY, TODAY, [])


def test_steps_move_when_a_blocking_task_is_done():
    tasks, _ = plan.parse(PLAN)
    before = plan.steps(["app.py"], tasks, {"T1": "in progress", "T2": "in progress", "T3": "waiting"}, TODAY)
    after = plan.steps(["app.py"], tasks, {"T1": "done", "T2": "done", "T3": "not started"}, TODAY)
    assert [t.id for t in before[0].blockers] == ["T1", "T2"] and after[0].blockers == []
    assert plan.steps(["app.py"], tasks, {"T1": "in progress"}, TODAY, skip="T1")[0].blockers[0].id == "T2"


def test_a_task_in_progress_is_not_held_up_by_tasks_planned_after_it():
    tasks, _ = plan.parse(PLAN)
    status = {"T1": "done", "T2": "in progress", "T3": "not started"}
    late = replace(tasks[2], start=TODAY, files=["app.py"])       # planned for today, not started
    steps = plan.steps(["app.py"], [tasks[1], late], status, TODAY, skip="T2", started=True)
    assert steps[0].blockers == [] and [t.id for t in steps[0].before] == ["T3"]
    # A new task (not started) does wait for it.
    assert [t.id for t in plan.steps(["app.py"], [late], status, TODAY)[0].blockers] == ["T3"]


def test_notes_flag_overdue_tasks_and_tasks_that_did_not_wait():
    tasks, _ = plan.parse(PLAN)
    status = {"T1": "in progress", "T2": "done", "T3": "in progress"}
    assert plan.notes(tasks, status, date(2026, 12, 16)) == {"T1": "overdue: due 12/15",
                                                             "T3": "started before T1 is done"}
    assert plan.notes(tasks, {**status, "T1": "done"}, TODAY) == {}


def run(repo, *args):
    env = {"GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@x", "GIT_COMMITTER_NAME": "a",
           "GIT_COMMITTER_EMAIL": "a@x", "PATH": "/usr/bin:/bin:/opt/homebrew/bin"}
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path):
    run(tmp_path, "init", "-b", "main")
    (tmp_path / "PLAN.md").write_text(PLAN)
    run(tmp_path, "add", ".")
    run(tmp_path, "commit", "-m", "plan")
    # T1's branch was merged with a pull request and then deleted, as GitHub does.
    run(tmp_path, "switch", "-c", "feat/planning-page")
    run(tmp_path, "commit", "--allow-empty", "-m", "work")
    run(tmp_path, "switch", "main")
    run(tmp_path, "merge", "--no-ff", "-m", "Merge pull request #40 from org/feat/planning-page",
        "feat/planning-page")
    run(tmp_path, "branch", "-D", "feat/planning-page")
    # T2's branch exists and is not merged.
    run(tmp_path, "branch", "notify")
    return tmp_path


def test_read_takes_plan_md_from_the_base_branch(repo):
    (repo / "PLAN.md").write_text("uncommitted edits are not read")
    tasks, warnings = plan.read(repo, "main")
    assert [t.id for t in tasks] == ["T1", "T2", "T3"] and warnings == []
    run(repo, "rm", "-qf", "PLAN.md")
    run(repo, "commit", "-m", "no plan")
    assert plan.read(repo, "main") is None


def test_status_comes_from_git(repo):
    tasks, _ = plan.parse(PLAN)
    assert plan.statuses(repo, "main", tasks) == {"T1": "done", "T2": "in progress", "T3": "not started"}


def test_a_task_waits_until_everything_it_is_after_is_done(repo):
    tasks, _ = plan.parse(PLAN.replace("**After:** T1", "**After:** T1, T2"))
    assert plan.statuses(repo, "main", tasks)["T3"] == "waiting"


def test_an_open_pull_request_counts_as_in_progress(repo):
    tasks, _ = plan.parse(PLAN.replace("**Branch:** notify", "**Branch:** someone/fork-branch"))
    prs = [{"number": 7, "branch": "someone/fork-branch"}]
    assert plan.statuses(repo, "main", tasks)["T2"] == "not started"
    assert plan.statuses(repo, "main", tasks, prs)["T2"] == "in progress"


def test_ui_plan_view_shows_steps_and_drafts_tasks_that_follow_each_other(monkeypatch, repo):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from impactmap import github, planning_page
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [])
    monkeypatch.setattr(github, 'current_login', lambda: 'hans')
    monkeypatch.setattr(planning_page, '_today', lambda: TODAY)
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'], app.session_state['view'] = str(repo), 'Plan'   # as after the start page
    app.run()
    assert not app.exception
    table = app.dataframe[0].value
    assert list(table['status']) == ['done', 'in progress', 'not started']

    # The sentence is analyzed by itself (mock mode falls back to keywords on this repository).
    next(t for t in app.text_input if t.label == 'Task').input('Draw arrows').run()
    assert any('predicted by keyword' in c.value for c in app.caption)   # mock covers another repo
    next(t for t in app.text_area if t.label.startswith('Files')).input('impactmap/plan.py').run()
    assert not app.exception
    steps = app.info[0].value       # T1 is done; T3 starts tomorrow on the same file: go first
    assert '**Next:** start now with `impactmap/plan.py`' in steps and "T3 starts 12/15" in steps
    assert not app.code                           # nothing to publish until it is added
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert not app.exception
    section = app.code[0].value
    assert '## T4 — Draw arrows' in section and '**Owner:** hans' in section
    assert '**Start:** 2026-12-14' in section and '**After:**' not in section
    assert list(app.dataframe[0].value['status']) == ['done', 'in progress', 'not started', 'draft']
    assert next(t for t in app.text_input if t.label == 'Task').value == ''      # form emptied
    assert any(i.value.startswith('**T4 Draw arrows** (draft)') for i in app.info)   # my next step, on top

    # A second draft on the same file waits for the first one.
    next(t for t in app.text_input if t.label == 'Task').input('Label arrows').run()
    next(t for t in app.text_area if t.label.startswith('Files')).input('impactmap/plan.py').run()
    assert any("**Next:** wait for hans's T4" in i.value for i in app.info)
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert '## T5 — Label arrows' in app.code[0].value and '**After:** T4' in app.code[0].value

    next(b for b in app.button if b.label == 'Clear drafts').click().run()
    assert not app.code and list(app.dataframe[0].value['status']) == ['done', 'in progress', 'not started']


def test_ui_a_new_task_is_predicted_by_itself_and_can_be_predicted_again(monkeypatch, repo):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from impactmap import github, planning_page
    from impactmap.analyze import ImpactRow, Report
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [])
    monkeypatch.setattr(github, 'current_login', lambda: 'hans')
    monkeypatch.setattr(planning_page, '_today', lambda: TODAY)
    monkeypatch.delenv('IMPACTMAP_MOCK', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('AI_PROVIDER', 'openai')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    calls = []

    def fake_analyze(repo_path, text, **kwargs):
        calls.append((text, kwargs))
        rows = [ImpactRow('app.py', 'predicted', 'r', 0.9, 'ai', [], [], []),
                ImpactRow('README.md', 'worth checking', 'r', 0.4, 'ai', [], [], [])]
        return Report(rows, [], [], 'ai', warnings=['Dropped made/up.py: not in the repository.'],
                      provider='claude', model='claude-haiku-5-5')
    monkeypatch.setattr(planning_page, 'analyze', fake_analyze)

    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'], app.session_state['view'] = str(repo), 'Plan'   # as after the start page
    app.run()
    assert not calls                              # nothing to predict from yet
    next(t for t in app.text_input if t.label == 'Task').input('Notify kiki').run()
    assert not app.exception
    assert calls[0][0] == 'Notify kiki' and calls[0][1]['provider'] == 'claude'   # the one with a key
    files = next(t for t in app.text_area if t.label.startswith('Files'))
    assert files.value == 'app.py'                # only files it will edit, not "worth checking"
    assert any('1 file predicted by ai, claude claude-haiku-5-5' in c.value for c in app.caption)
    assert any('made/up' in w.value for w in app.warning)
    # kiki's T2 is in progress on app.py: wait, or build on her branch.
    assert "wait for kiki's T2, due 12/15, or start now on top of `notify`" in app.info[0].value
    app.run()
    assert len(calls) == 1                        # not asked again on a rerun
    next(b for b in app.button if b.label == 'Predict files again').click().run()
    assert len(calls) == 2
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert '**Start:** 2026-12-15' in app.code[0].value and '**After:** T2' in app.code[0].value


def test_ui_an_analysis_opens_on_the_plan_view_without_asking_the_ai_again(monkeypatch, repo):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from impactmap import analyze as analyze_module, github, planning_page
    from impactmap.analyze import ImpactRow, Report
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [])
    monkeypatch.setattr(github, 'current_login', lambda: 'hans')
    monkeypatch.setattr(planning_page, '_today', lambda: TODAY)
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    rows = [ImpactRow('app.py', 'predicted', 'r', 0.9, 'ai', [], [], []),
            ImpactRow('README.md', 'worth checking', 'r', 0.4, 'ai', [], [], [])]
    monkeypatch.setattr(analyze_module, 'analyze',
                        lambda *a, **k: Report(rows, [], [], 'ai', provider='claude', model='claude-haiku-5-5'))
    plan_calls = []
    monkeypatch.setattr(planning_page, 'analyze', lambda *a, **k: plan_calls.append(a))

    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'], app.session_state['view'] = str(repo), 'Analyze'   # as after the start page
    app.run()
    app.text_area[0].input('  Email a receipt\nafter payment')
    next(b for b in app.button if b.label == 'Analyze').click().run()
    assert not app.exception
    next(b for b in app.button if b.label == 'Plan this task').click().run()
    assert not app.exception
    assert app.segmented_control[0].value == 'Plan'
    assert next(t for t in app.text_input if t.label == 'Task').value == 'Email a receipt'
    assert next(t for t in app.text_area if t.label.startswith('Files')).value == 'app.py'   # not "worth checking"
    assert any('1 file predicted on the Analysis view by ai, claude claude-haiku-5-5' in c.value for c in app.caption)
    assert "wait for kiki's T2" in app.info[0].value    # the plan's steps use the files at once
    assert not plan_calls                                # the Analysis view's answer, not a new one
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert '## T4 — Email a receipt' in app.code[0].value and '`app.py`' in app.code[0].value


def _plan_view(repo, issues, me="hans"):
    from impactmap import planning_page
    planning_page.show(repo, "main", [], me, issues=issues)


@pytest.fixture
def no_ai(monkeypatch):
    """The form asks the AI as soon as a task is typed: answer with no files, and fix today."""
    from impactmap import planning_page
    from impactmap.analyze import Report
    monkeypatch.setattr(planning_page, 'analyze', lambda *a, **k: Report([], [], [], 'ai'))
    monkeypatch.setattr(planning_page, '_provider', lambda: ('claude', 'fake'))
    monkeypatch.setattr(planning_page, '_today', lambda: TODAY)


def test_ui_picking_an_issue_fills_the_task_and_links_the_branch_and_section(repo, no_ai):
    from streamlit.testing.v1 import AppTest
    issues = [{"number": 30, "title": "Add export to CSV"}]
    app = AppTest.from_function(_plan_view, args=(str(repo), issues), default_timeout=30).run()
    next(s for s in app.selectbox if s.label == 'Issue (optional)').set_value(30).run()
    assert not app.exception
    assert next(t for t in app.text_input if t.label == 'Task').value == 'Add export to CSV'
    assert next(t for t in app.text_input if t.label == 'Branch').value == '30-add-export-to-csv'
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    section = app.code[0].value
    assert '**Owner:** hans' in section and '**Issue:** #30' in section
    assert '**Branch:** 30-add-export-to-csv' in section


def test_example_buttons_fill_the_task(monkeypatch, repo, no_ai):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv('IMPACTMAP_EXAMPLES', 'Add export | Fix login')
    app = AppTest.from_function(_plan_view, args=(str(repo), []), default_timeout=30).run()
    next(g for g in app.button_group if g.label == 'Try an example').set_value('Fix login').run()
    assert next(t for t in app.text_input if t.label == 'Task').value == 'Fix login'


def test_demo_repository_has_every_status(tmp_path):
    from demo.make_demo_repo import build
    path = build(tmp_path / "bookshop", today=date(2026, 12, 14))
    tasks, warnings = plan.read(path, "main")
    assert warnings == []
    assert plan.statuses(path, "main", tasks) == {"T1": "done", "T2": "in progress", "T3": "in progress",
                                                  "T4": "in progress", "T5": "waiting", "T6": "not started"}
    # The first example ("pay with a saved card") collides with tasks that change payments.py.
    status = plan.statuses(path, "main", tasks)
    assert [t.id for t, _ in plan.overlaps(tasks, status, ["shop/payments.py"])] == ["T2", "T5"]


def test_history_reads_commit_and_merge_days_from_git(repo):
    tasks, _ = plan.parse(PLAN)
    tracks = plan.history(repo, "main", tasks)
    assert tracks["T1"].merged == date.today() and len(tracks["T1"].commits) == 1     # merged, branch deleted
    assert tracks["T2"].commits == [] and tracks["T2"].merged is None                # branch without commits
    assert "T3" not in tracks                                                        # no branch at all


def test_demo_teammates_start_and_merge_and_saved_drafts_reach_plan_md(tmp_path):
    from demo.act import act
    from demo.make_demo_repo import build
    path = build(tmp_path / "bookshop", today=TODAY)
    tasks, _ = plan.read(path, "main")
    # Bob plans a card payment: orders.py is free, payments.py waits for alice's T2.
    steps = plan.steps(["shop/orders.py", "shop/payments.py"], tasks, plan.statuses(path, "main", tasks), TODAY)
    assert [(s.files, [t.id for t in s.blockers]) for s in steps] == [(["shop/orders.py"], []),
                                                                     (["shop/payments.py"], ["T2"])]
    act(path, "merge", "T2")
    act(path, "start", "T5")
    tasks, _ = plan.read(path, "main")
    status = plan.statuses(path, "main", tasks)
    assert status["T2"] == "done" and status["T5"] == "in progress"
    # Now payments.py waits for dave's T5, which started on it.
    steps = plan.steps(["shop/payments.py"], tasks, status, TODAY)
    assert [t.id for t in steps[0].blockers] == ["T5"]

    plan.append(path, "main", [Task("T7", "Pay with a saved card", "bob", TODAY, TODAY,
                                    files=["shop/orders.py"])], "bob")
    tasks, warnings = plan.read(path, "main")
    assert warnings == [] and tasks[-1].id == "T7" and tasks[-1].owner == "bob"


def test_ui_demo_repository_saves_drafts_and_announces_merged_tasks(tmp_path, no_ai):
    from streamlit.testing.v1 import AppTest
    from demo.act import act
    from demo.make_demo_repo import build
    path = str(build(tmp_path / "bookshop", today=TODAY))
    app = AppTest.from_function(_plan_view, args=(path, [], "bob"), default_timeout=30).run()
    assert app.info[0].value.startswith('**T3 Filter search results by price** (in progress)')
    next(t for t in app.text_input if t.label == 'Task').input('Pay with a saved card').run()
    next(t for t in app.text_area if t.label.startswith('Files')).input('shop/orders.py').run()
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    next(b for b in app.button if b.label == 'Save to PLAN.md').click().run()
    assert not app.exception and not app.error
    tasks, _ = plan.read(path, "main")
    assert tasks[-1].title == 'Pay with a saved card'
    assert 'draft' not in list(app.dataframe[0].value['status'])

    act(path, "merge", "T2")
    app.run()
    assert any('alice merged T2 Coupon codes at checkout' in t.value for t in app.toast)


def test_file_names_with_spaces_stay_whole():
    tasks, _ = plan.parse("## T1 — x\n**Owner:** a\n**Start:** 2026-12-15\n**End:** 2026-12-15\n"
                          "**Files:** `docs/My File.md`, `app.py`\n")
    assert tasks[0].files == ["docs/My File.md", "app.py"]


def test_renumber_gives_taken_ids_the_next_free_number_and_follows_them_in_after():
    taken = [Task("T7", "Alice task", "alice", TODAY, TODAY)]
    drafts = [Task("T7", "Pay by card", "bob", TODAY, TODAY, branch="t7-pay-by-card"),
              Task("T8", "Card receipts", "bob", TODAY, TODAY, branch="my-branch", after=["T7"])]
    renamed = plan.renumber(drafts, taken)
    assert [(t.id, t.branch, t.after) for t in renamed] == [("T8", "t8-pay-by-card", []),
                                                           ("T9", "my-branch", ["T8"])]
    assert plan.renumber(renamed, taken) == renamed          # nothing taken: unchanged


def test_two_people_saving_the_same_new_id_both_keep_their_task(tmp_path):
    from demo.make_demo_repo import build
    path = build(tmp_path / "bookshop", today=TODAY)
    tasks, _ = plan.read(path, "main")
    tid = plan.next_id(tasks)                  # both windows offer the same id
    plan.append(path, "main", [Task(tid, "Alice task", "alice", TODAY, TODAY)], "alice")
    saved = plan.append(path, "main", [Task(tid, "Bob task", "bob", TODAY, TODAY)], "bob")
    assert saved[0].id != tid
    tasks, warnings = plan.read(path, "main")
    assert warnings == [] and [t.title for t in tasks[-2:]] == ["Alice task", "Bob task"]


def test_ui_a_draft_whose_id_was_saved_by_someone_else_moves_to_the_next_id(tmp_path, no_ai):
    from streamlit.testing.v1 import AppTest
    from demo.make_demo_repo import build
    path = str(build(tmp_path / "bookshop", today=TODAY))
    bob = AppTest.from_function(_plan_view, args=(path, [], "bob"), default_timeout=30).run()
    next(t for t in bob.text_input if t.label == 'Task').input('Bob task').run()
    next(b for b in bob.button if b.label == 'Add to plan as a draft').click().run()
    tid = plan.next_id(plan.read(path, "main")[0])
    plan.append(path, "main", [Task(tid, "Alice task", "alice", TODAY, TODAY)], "alice")
    bob.run()
    assert not bob.exception
    assert f'## T{int(tid[1:]) + 1} — Bob task' in bob.code[0].value
    next(b for b in bob.button if b.label == 'Save to PLAN.md').click().run()
    assert [t.title for t in plan.read(path, "main")[0][-2:]] == ["Alice task", "Bob task"]


def test_ui_after_an_ai_error_the_next_task_is_predicted_again(repo, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from impactmap import planning_page
    from impactmap.analyze import ImpactRow, Report
    from impactmap.predictor import OffTopic
    monkeypatch.setattr(planning_page, '_provider', lambda: ('claude', 'fake'))
    monkeypatch.setattr(planning_page, '_today', lambda: TODAY)
    answers = {'Log out idle users': ['app.py'], 'Add a wishlist page': ['README.md']}

    def fake_analyze(repo_path, text, **kwargs):
        if text not in answers:
            raise OffTopic("This does not describe a change to the code.")
        return Report([ImpactRow(f, 'predicted', 'r', 0.9, 'ai', [], [], []) for f in answers[text]], [], [], 'ai')
    monkeypatch.setattr(planning_page, 'analyze', fake_analyze)
    app = AppTest.from_function(_plan_view, args=(str(repo), []), default_timeout=30).run()
    for text in ('Log out idle users', 'What is the weather today?', 'Add a wishlist page'):
        next(t for t in app.text_input if t.label == 'Task').input(text).run()
    assert next(t for t in app.text_area if t.label.startswith('Files')).value == 'README.md'


def test_a_task_in_progress_with_free_files_is_told_to_carry_on():
    from impactmap import planning_page
    steps = [plan.Step(["app.py"], [], TODAY, [])]
    assert 'Start any time' in planning_page._step_lines(steps, {})[0]
    assert 'Start any time' not in planning_page._step_lines(steps, {}, started=True)[0]


def test_the_demo_reset_clears_read_only_files(tmp_path):
    """Git's object files are read-only, and Windows refuses to delete those (PermissionError)."""
    import os, stat
    from demo.make_demo_repo import _writable_and_retry, build
    locked = tmp_path / "object"
    locked.write_text("x")
    os.chmod(locked, stat.S_IREAD)
    _writable_and_retry(os.remove, str(locked), PermissionError())
    assert not locked.exists()
    path = build(tmp_path / "bookshop", today=TODAY)
    assert build(path, today=TODAY) == path              # built again over the first one


# --- What branches really change: files not in the plan, and branches not in the plan ---

def _edit(repo, branch, path, who, new=True):
    """`who` commits a change to `path` on `branch`, then main is checked out again."""
    run(repo, 'checkout', '-q', *(['-b', branch, 'main'] if new else [branch]))
    with open(repo / path, 'a', encoding='utf-8') as out:
        out.write('\n# edit\n')
    run(repo, 'add', '.')
    run(repo, 'commit', '-qm', f'edit {path}', f'--author={who} <{who.split()[0].lower()}@example.com>')
    run(repo, 'checkout', '-q', 'main')


@pytest.fixture
def shop(tmp_path):
    from demo.make_demo_repo import build
    return build(tmp_path / 'bookshop', today=TODAY)


def _plan_page(repo, me, also_me=()):
    from impactmap import planning_page
    planning_page.show(repo, "main", [], me, also_me=also_me)


def _open(shop, me, also_me=()):
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_function(_plan_page, args=(str(shop), me, also_me), default_timeout=30).run()
    assert not app.exception
    return app


def _type(app, title, files):
    next(t for t in app.text_input if t.label == 'Task').input(title).run()
    next(t for t in app.text_area if t.label.startswith('Files')).input(files).run()
    assert not app.exception
    return app.info[-1].value


def test_match_branches_fills_changed_files_and_keeps_the_rest_apart():
    from impactmap.repo_scan import Branch
    tasks = [Task("T1", "Login", "carol", TODAY, TODAY, branch="fix/login", files=["auth.py", "db.py"]),
             Task("T2", "Old", "dave", TODAY, TODAY, branch="feat/old", files=["old.py"]),
             Task("T3", "Pay", "alice", TODAY, TODAY, branch="feat/pay", files=["pay.py"])]
    status = {"T1": "in progress", "T2": "done", "T3": "in progress"}
    prs = [{"number": 7, "title": "Pay by card", "login": "alice", "branch": "feat/pay"},
           {"number": 8, "title": "Fix typo", "login": "zoe", "branch": "typo"}]
    branches = [Branch("origin/fix/login", "Carol C", ["auth.py", "emails.py"], "c@x.org"),
                Branch("origin/feat/pay", "Alice A", ["pay.py"], "a@x.org"),     # the same branch as pr/7
                Branch("pr/7", "Alice A", ["pay.py", "cart.py"], "a@x.org"),
                Branch("pr/8", "Zoe Z", ["README.md"], "z@x.org"),
                Branch("feat/old", "Dave D", ["old.py"], "d@x.org")]             # commits after its merge
    found, others = plan.match_branches(tasks, status, [(b, [TODAY]) for b in branches], prs)
    t1, t2, t3 = found
    assert (t1.off_plan, t1.all_files) == (["emails.py"], ["auth.py", "db.py", "emails.py"])   # db.py: still planned
    assert (t2.changed, t3.off_plan) == ([], ["cart.py"])
    assert [(o.branch, o.title, o.owner, o.email) for o in others] == [
        ("typo", "Fix typo", "zoe", ""), ("feat/old", "feat/old", "Dave D", "d@x.org")]
    assert plan.entry(t1) == plan.entry(tasks[0])              # never written into PLAN.md


def test_a_file_changed_outside_the_plan_holds_up_a_task_like_a_planned_one():
    carol = Task("T4", "Login", "carol", TODAY, TODAY, files=["auth.py"], changed=["auth.py", "emails.py"])
    step, = plan.steps(["emails.py"], [carol], {"T4": "in progress"}, TODAY)
    assert step.blockers == [carol]
    assert plan.notes([carol], {"T4": "in progress"}, TODAY) == {"T4": "changes 1 file not in its plan"}


def test_ui_a_branch_that_is_not_in_the_plan_is_drawn_and_its_files_are_not_called_free(shop, no_ai):
    _edit(shop, 'zoe/hotfix', 'shop/catalog.py', 'zoe')
    app = _open(shop, 'bob')
    table = app.dataframe[0].value
    row = table[table['status'] == 'not in the plan'].iloc[0]
    assert (row['owner'], row['branch'], row['changed, not in plan']) == ('zoe', 'zoe/hotfix', 'shop/catalog.py')
    steps = _type(app, 'Sort the catalog', 'shop/catalog.py')
    assert 'Check with zoe first: `shop/catalog.py` is already changed on `zoe/hotfix`' in steps
    assert 'Start any time' not in steps and 'start now' not in steps
    steps = _type(app, 'Sort the catalog', 'shop/catalog.py\nshop/db.py')
    assert 'start now with `shop/db.py`.' in steps and 'Check with zoe first' in steps


def test_ui_a_file_changed_outside_its_plan_says_so(shop, no_ai):
    _edit(shop, 'fix/4-login-timeout', 'shop/catalog.py', 'carol', new=False)
    steps = _type(_open(shop, 'bob'), 'Sort the catalog', 'shop/catalog.py')
    assert "wait for carol's T4" in steps
    assert "`shop/catalog.py` is already changed on T4's branch, not in its plan" in steps


def test_ui_a_colliding_branch_that_is_not_in_the_plan_changes_the_headline(shop, no_ai):
    _edit(shop, 'zoe/hotfix', 'shop/search.py', 'zoe')
    headline = _open(shop, 'bob').info[0].value
    assert 'T3' in headline and 'Check with zoe first' in headline and 'nobody else' not in headline
    assert 'carry on with `shop/models.py`' in headline


def test_ui_my_own_branch_that_is_not_in_the_plan_is_no_collision(shop, no_ai):
    _edit(shop, 'zoe/hotfix', 'shop/catalog.py', 'Zoe Z')
    assert 'Check with' in _type(_open(shop, 'zoe1'), 'Sort the catalog', 'shop/catalog.py')
    steps = _type(_open(shop, 'zoe1', ('zoe@example.com',)), 'Sort the catalog', 'shop/catalog.py')
    assert 'Start any time' in steps


def test_ui_a_repository_without_plan_md_still_shows_its_branches(shop, no_ai):
    run(shop, 'rm', '-q', 'PLAN.md')
    run(shop, 'commit', '-qm', 'no plan')
    assert set(_open(shop, 'bob').dataframe[0].value['status']) == {'not in the plan'}


def test_a_branch_with_its_own_history_does_not_hide_the_others(shop):
    from impactmap.repo_scan import in_flight_branches
    _edit(shop, 'zoe/hotfix', 'shop/catalog.py', 'zoe')
    run(shop, 'checkout', '-q', '--orphan', 'gh-pages')
    run(shop, 'commit', '-qm', 'site')
    run(shop, 'checkout', '-q', 'main')
    names = [b.name for b in in_flight_branches(shop, 'main')]
    assert 'zoe/hotfix' in names and 'gh-pages' not in names


def test_ui_also_me_can_be_picked_on_the_plan_view(monkeypatch, shop, no_ai):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from impactmap import github
    _edit(shop, 'zoe/hotfix', 'shop/search.py', 'Zoe Z')
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    import streamlit as st
    monkeypatch.setattr(github, 'current_login', lambda: 'bob')     # the token's login
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    monkeypatch.setenv('IMPACTMAP_BASE', 'main')
    st.cache_data.clear()                                        # my_login is cached per token
    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'] = str(shop)                        # as after the start page
    app.query_params['view'] = 'Plan'
    app.run()
    assert 'Check with Zoe Z first' in app.info[0].value
    picker = next(m for m in app.multiselect if m.label.startswith('Also me'))
    picker.set_value(['zoe@example.com']).run()
    assert not app.exception and 'Carry on' in app.info[0].value
    app.segmented_control[0].set_value('Analyze').run()           # both views share the picks
    app.segmented_control[0].set_value('Plan').run()
    assert not app.exception and 'Carry on' in app.info[0].value


def test_tasks_on_one_branch_do_not_wait_for_each_other():
    from impactmap.repo_scan import Branch
    tasks = [Task("T1", "a", "bob", TODAY, TODAY, branch="x", files=["a.py"]),
             Task("T2", "b", "bob", TODAY, TODAY, branch="x", files=["b.py"])]
    status = {"T1": "in progress", "T2": "in progress"}
    tasks, _ = plan.match_branches(tasks, status, [(Branch("x", "bob", ["a.py", "b.py", "c.py"]), [TODAY])])
    assert [t.off_plan for t in tasks] == [["c.py"], ["c.py"]]
    assert [s.blockers for s in plan.steps(tasks[0].all_files, tasks, status, TODAY, skip="T1", started=True)] == [[]]


def test_a_renamed_file_counts_under_its_old_name_too(shop):
    from impactmap.repo_scan import in_flight_branches
    run(shop, 'checkout', '-q', '-b', 'zoe/rename')
    run(shop, 'mv', 'shop/catalog.py', 'shop/books.py')
    run(shop, 'commit', '-qm', 'rename')
    run(shop, 'checkout', '-q', 'main')
    files = next(b.files for b in in_flight_branches(shop, 'main') if b.name == 'zoe/rename')
    assert sorted(files) == ['shop/books.py', 'shop/catalog.py']


def test_only_the_first_unplanned_branches_are_named():
    from impactmap import planning_page
    talk = [(plan.Unplanned(f"fix/{n}", f"fix/{n}", f"dev{n}", "", ["a.py"], [TODAY]), ["a.py"]) for n in range(4)]
    text = planning_page._check_first(talk)
    assert "dev1" in text and "dev2" not in text and "2 more branches outside the plan also change these files" in text


def test_ui_two_tasks_that_both_changed_a_file_are_not_told_to_wait_for_each_other(shop, no_ai):
    _edit(shop, 'feat/3-search-filters', 'README.md', 'bob', new=False)
    assert 'Carry on' in _open(shop, 'bob').info[0].value               # only bob changed it so far
    _edit(shop, 'feat/2-coupon-codes', 'README.md', 'alice', new=False)
    for me, other, theirs in (('bob', 'alice', 'T2'), ('alice', 'bob', 'T3')):
        headline = _open(shop, me).info[0].value
        assert f"Agree with {other} who merges first: `README.md` is already changed on your branch and on {theirs}'s." in headline
        assert 'wait for' not in headline


def test_ui_a_github_plan_view_fetches_again_and_keeps_the_last_data_when_that_fails(monkeypatch, repo, no_ai):
    import dotenv
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    from impactmap import github, planning_page
    calls = []

    def prepare(url):
        calls.append(url)
        if calls.count(url) > 2:
            raise RuntimeError('offline')
        return str(repo), [], []

    st.cache_data.clear()
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'prepare', prepare)
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: calls.append('issues') or [])
    monkeypatch.setattr(github, 'issue_claims', lambda *a: calls.append('comments') or ({}, []))
    monkeypatch.setattr(github, 'current_login', lambda: 'hans')
    monkeypatch.setattr(planning_page, '_today', lambda: TODAY)
    monkeypatch.delenv('GITHUB_TOKEN', raising=False)
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    monkeypatch.setenv('IMPACTMAP_BASE', 'main')
    url = 'https://github.com/octo/shop'
    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'], app.session_state['view'] = url, 'Plan'     # as after the start page
    app.run()
    assert not app.exception and calls.count(url) == 1
    assert any('fetches from GitHub every 5 minutes' in c.value for c in app.caption)
    assert 'comments' not in calls            # the Plan view reads the issue list only: 2 requests a fetch

    app.session_state['plan_fetched_at'] = 0          # 5 minutes have passed
    app.run()
    assert not app.exception and calls.count(url) == 2
    fetched_at = app.session_state['repo_last'][3]
    app.run()                                          # a rerun without a fetch keeps the fetch's time
    assert app.session_state['repo_last'][3] == fetched_at

    app.session_state['plan_fetched_at'] = 0          # and again, but now GitHub cannot be reached
    app.run()
    assert not app.exception and calls.count(url) == 3
    assert any(f'Could not fetch from GitHub again (offline); showing what was fetched at {fetched_at:%H:%M}'
               in w.value for w in app.warning)
    assert list(app.dataframe[0].value['status']) == ['done', 'in progress', 'not started']   # last data kept
    app.run()
    assert calls.count(url) == 3                       # not tried again on every rerun
    assert 'comments' not in calls


def test_a_local_plan_view_never_fetches(monkeypatch, repo, no_ai):
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_function(_plan_view, args=(str(repo), []), default_timeout=30).run()
    assert not app.exception
    assert any('does not fetch: run `git fetch` there' in c.value for c in app.caption)
    assert 'plan_fetched_at' not in app.session_state

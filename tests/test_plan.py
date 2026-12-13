import subprocess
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


def test_overlaps_only_count_unfinished_tasks_and_suggest_starting_after_them():
    tasks, _ = plan.parse(PLAN)
    status = {"T1": "in progress", "T2": "done", "T3": "waiting"}
    found = plan.overlaps(tasks, status, ["app.py", "impactmap/plan.py", "README.md"])
    assert [(t.id, shared) for t, shared in found] == [("T1", ["app.py", "impactmap/plan.py"]),
                                                       ("T3", ["impactmap/plan.py"])]
    assert plan.suggestion(found) == (date(2026, 12, 16), ["T1", "T3"])
    assert plan.suggestion([]) is None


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


def test_ui_plan_view_shows_the_plan_and_drafts_a_task_after_overlapping_tasks(monkeypatch, repo):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from impactmap import github
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [])
    monkeypatch.setattr(github, 'current_login', lambda: 'hans')
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    app = AppTest.from_file('../app.py', default_timeout=30).run()
    app.text_input[0].input(str(repo)).run()
    app.segmented_control[0].set_value('Plan').run()
    assert not app.exception
    table = app.dataframe[0].value
    assert list(table['status']) == ['done', 'in progress', 'not started']

    next(t for t in app.text_input if t.label == 'Task').input('Draw arrows').run()
    next(t for t in app.text_area if t.label.startswith('Files')).input('impactmap/plan.py').run()
    assert not app.exception
    assert 'T3' in app.warning[0].value and 'T1' not in app.warning[0].value   # T1 is done
    assert not app.code                           # nothing to publish until it is added
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert not app.exception
    section = app.code[0].value
    assert '## T4 — Draw arrows' in section
    assert '**Owner:** hans' in section
    assert '**Start:** 2026-12-16' in section and '**After:** T3' in section
    assert list(app.dataframe[0].value['status']) == ['done', 'in progress', 'not started', 'draft']
    assert next(t for t in app.text_input if t.label == 'Task').value == ''      # form emptied

    # A second draft on the same file is scheduled after the first one.
    next(t for t in app.text_input if t.label == 'Task').input('Label arrows').run()
    next(t for t in app.text_area if t.label.startswith('Files')).input('impactmap/plan.py').run()
    assert 'T4' in app.warning[0].value
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert '## T5 — Label arrows' in app.code[0].value and '**After:** T3, T4' in app.code[0].value

    next(b for b in app.button if b.label == 'Clear drafts').click().run()
    assert not app.code and list(app.dataframe[0].value['status']) == ['done', 'in progress', 'not started']


def test_ui_predict_files_fills_the_box_and_the_overlap_follows(monkeypatch, repo):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from impactmap import github, planning_page
    from impactmap.analyze import ImpactRow, Report
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [])
    monkeypatch.setattr(github, 'current_login', lambda: 'hans')
    monkeypatch.delenv('IMPACTMAP_MOCK', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('AI_PROVIDER', 'openai')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    calls = []

    def fake_analyze(repo_path, text, **kwargs):
        calls.append((text, kwargs))
        rows = [ImpactRow('impactmap/plan.py', 'predicted', 'r', 0.9, 'ai', [], [], []),
                ImpactRow('README.md', 'worth checking', 'r', 0.4, 'ai', [], [], [])]
        return Report(rows, [], [], 'ai', warnings=['Dropped made/up.py: not in the repository.'],
                      provider='claude', model='claude-haiku-5-5')
    monkeypatch.setattr(planning_page, 'analyze', fake_analyze)

    app = AppTest.from_file('../app.py', default_timeout=30).run()
    app.text_input[0].input(str(repo)).run()
    app.segmented_control[0].set_value('Plan').run()
    predict = next(b for b in app.button if b.label == 'Predict files with AI')
    assert predict.disabled                       # nothing to predict from yet
    next(t for t in app.text_input if t.label == 'Task').input('Draw arrows').run()
    next(b for b in app.button if b.label == 'Predict files with AI').click().run()
    assert not app.exception
    assert calls[0][0] == 'Draw arrows' and calls[0][1]['provider'] == 'claude'   # the one with a key
    files = next(t for t in app.text_area if t.label.startswith('Files'))
    assert files.value == 'impactmap/plan.py'     # only files it will edit, not "worth checking"
    assert any('1 file predicted by ai, claude claude-haiku-5-5' in c.value for c in app.caption)
    warnings = [w.value for w in app.warning]
    assert any('made/up' in w for w in warnings) and any('T3' in w for w in warnings)
    next(b for b in app.button if b.label == 'Add to plan as a draft').click().run()
    assert '**After:** T3' in app.code[0].value


def _plan_view(repo, issues):
    from impactmap import planning_page
    planning_page.show(repo, "main", [], "hans", issues=issues)


def test_ui_picking_an_issue_fills_the_task_and_links_the_branch_and_section(repo):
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


def test_example_buttons_fill_the_task(monkeypatch, repo):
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

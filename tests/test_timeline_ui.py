"""The timeline page: Add Task (A3) and the collisions drawn on the timeline (A4), with a fake AI."""
from datetime import date

import pytest

TODAY = date(2026, 12, 17)


@pytest.fixture
def app(tmp_path, monkeypatch):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from demo.make_demo_repo import build
    from impactmap import analyze, github
    # Imported before analyze is patched: it binds `analyze` at import and would keep the fake.
    import impactmap.planning_page  # noqa: F401
    for key in ('IMPACTMAP_MOCK', 'AI_PROVIDER', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GITHUB_TOKEN'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'current_login', lambda: '')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    monkeypatch.setenv('AI_PROVIDER', 'claude')
    monkeypatch.setenv('IMPACTMAP_BASE', 'main')
    asked = []

    def fake_analyze(repo, text, **kw):
        asked.append(text)
        row = analyze.ImpactRow('shop/cart.py', 'predicted', 'cart', 0.9, 'ai', [], [], [])
        return analyze.Report([row], [], [], 'ai', provider='claude', model='fake')
    monkeypatch.setattr(analyze, 'analyze', fake_analyze)
    shop = build(tmp_path / 'bookshop', today=TODAY)
    test = AppTest.from_file('../app.py', default_timeout=30)
    test.session_state['repo'] = str(shop)
    test.session_state['view'] = 'Timeline'
    test.asked = asked
    return test.run()


def button(app, label):
    return next(b for b in app.button if b.label == label)


def html_text(app):
    return "".join(h.proto.body for h in app.get('html'))


def test_add_task_draws_my_task_and_marks_who_edits_the_same_files(app):
    assert not app.exception
    assert 'Open PR' not in html_text(app) and 'Branch' in html_text(app)    # legend of kinds
    button(app, 'Add Task').click().run()
    button(app, 'Analyze').click().run()            # nothing typed yet
    assert app.error[0].value == 'Describe the change first.' and not app.asked
    next(t for t in app.text_area if t.label == 'Describe the change').input('Let a cart hold a gift note').run()
    button(app, 'Analyze').click().run()
    assert not app.exception
    assert app.asked == ['Let a cart hold a gift note']
    shown = html_text(app)
    # feat/2-coupon-codes edits shop/cart.py too; the other two branches and PLAN.md's two tasks
    # nobody started (T5, T6) are unrelated.
    assert '1 edits the same files' in shown and '4 unrelated, dimmed' in shown
    assert 'AI (claude · fake)' in shown and 'Edits the same files' in shown   # source and role legend
    assert [b.label for b in app.button if b.label in ('Edit file list', 'Clear')] == ['Edit file list', 'Clear']
    # A new feature has no issue to claim.
    assert not any(b.label.startswith('Review & claim') for b in app.button)


def test_what_to_do_next_is_written_once_and_names_who_git_found(app, no_real_summary_call):
    button(app, 'Add Task').click().run()
    next(t for t in app.text_area if t.label == 'Describe the change').input('Let a cart hold a gift note').run()
    button(app, 'Analyze').click().run()
    assert not app.exception
    shown = html_text(app)
    assert 'What to do next' in [h.value for h in app.subheader]
    assert '<span>Fake AI summary.</span>' in shown and 'title="Written by AI (claude · fake)' in shown
    assert '<div class="im-step-who">Alice Chen · in progress</div>' in shown          # who, under the step
    # The fake AI left out the branch that edits shop/cart.py: git puts it back, with its author.
    assert '<span class="im-tok im-tok-branch">feat/2-coupon-codes</span>' in shown and '<span class="im-tok im-tok-file">shop/cart.py</span>' in shown
    assert 'added from git' in ' '.join(w.value for w in app.warning)
    assert len(no_real_summary_call) == 1 and '"relation": "same_files"' in no_real_summary_call[0]
    app.run()                                       # a rerun with the same facts asks again for nothing
    assert len(no_real_summary_call) == 1


def test_an_edited_file_list_is_compared_without_asking_the_ai_again(app):
    button(app, 'Add Task').click().run()
    next(t for t in app.text_area if t.label == 'Describe the change').input('Gift notes').run()
    button(app, 'Analyze').click().run()
    button(app, 'Edit file list').click().run()
    next(t for t in app.text_area if t.label == 'Files').input('shop/auth.py\nshop/search.py').run()
    button(app, 'Save').click().run()
    assert not app.exception
    assert len(app.asked) == 1
    shown = html_text(app)
    assert '2 edit the same files' in shown and '2 unrelated, dimmed' in shown     # 1 branch and T5
    # T6 is only planned (no branch yet), but shop/web.py, in its PLAN.md files, imports both of mine.
    assert '1 imports your files' in shown
    button(app, 'Clear').click().run()
    assert 'files predicted' not in html_text(app) and 'Add Task' in [b.label for b in app.button]



def test_merged_work_is_on_the_timeline_but_not_counted_as_in_progress(app):
    shown = html_text(app)
    assert '3 items in progress' in shown and 'Merged' in shown       # legend: the demo's merged T1
    chart = app.get('bidi_component')[0].proto.json
    assert 'T1 Order history page' in chart and 'imt-past' in chart


def test_a_teammate_starting_or_merging_a_planned_task_is_announced_on_the_timeline(app):
    """The Plan view's toasts (impactmap/live.py) show on the timeline too, once per change."""
    from demo.act import act
    repo = app.session_state['repo']
    assert not app.toast                       # nothing is announced on the first look
    act(repo, "merge", "T2")
    act(repo, "start", "T5")
    app.run()
    toasts = [t.value for t in app.toast]
    assert any('alice merged T2 Coupon codes at checkout' in t for t in toasts)
    assert any('started T5 Email a receipt after payment' in t for t in toasts)
    app.run()
    assert not app.toast                       # announced once


def chart_html(app):
    import json
    return json.loads(app.get('bidi_component')[0].proto.json)['html']


def test_my_task_has_drag_handles_and_keeps_the_days_it_was_dragged_to(app):
    from datetime import date as day
    button(app, 'Add Task').click().run()
    next(t for t in app.text_area if t.label == 'Describe the change').input('Gift notes').run()
    button(app, 'Analyze').click().run()
    today = day.today()
    assert f'data-from="{today.isoformat()}"' in chart_html(app) and 'imt-handle-end' in chart_html(app)
    # What app.py keeps when timeline_board reports `resized` (an end dragged five days later).
    later = day.fromordinal(today.toordinal() + 5)
    app.session_state['intention']['dates'] = (today, later)
    app.run()
    assert not app.exception
    assert f'data-from="{today.isoformat()}" data-to="{later.isoformat()}"' in chart_html(app)


def test_a_new_feature_saved_to_the_plan_shows_on_a_teammates_open_timeline(app, tmp_path):
    """Save to plan commits my new feature to PLAN.md on the plan branch; another session (B)
    that already has the timeline open draws it on its next run (live.py reruns on the new commit)."""
    from streamlit.testing.v1 import AppTest
    from impactmap import plan
    repo = app.session_state['repo']
    teammate = AppTest.from_file('../app.py', default_timeout=30)
    teammate.session_state['repo'] = repo
    teammate.session_state['view'] = 'Timeline'
    teammate.run()
    assert 'Gift notes' not in chart_html(teammate)

    button(app, 'Add Task').click().run()
    next(t for t in app.text_area if t.label == 'Describe the change').input('Gift notes').run()
    button(app, 'Analyze').click().run()
    button(app, 'Save to plan').click().run()
    in_dialog = lambda: [b for b in app.button if b.label == 'Save to plan'][-1]   # after the summary bar's
    assert in_dialog().disabled                # no token, so no login: the owner must be typed
    next(t for t in app.text_input if t.label == 'Your GitHub login').input('kiki').run()
    in_dialog().click().run()
    assert not app.exception
    assert any('Saved T7 Gift notes' in s.value for s in app.success)
    assert 'intention' not in app.session_state           # my draft became a PLAN.md task
    assert 'T7 Gift notes' in chart_html(app)               # drawn as a planned task, also for me
    text = plan.read_text(repo, 'main')
    assert '## T7 — Gift notes\n**Owner:** kiki\n' in text and '**Files:** `shop/cart.py`' in text
    assert '**End:**' not in text.split('## T7')[1]          # not dragged: no End yet

    teammate.run()
    assert not teammate.exception
    assert 'T7 Gift notes' in chart_html(teammate)


def test_a_claimed_issue_is_not_saved_through_save_to_plan(app):
    """Only a new feature gets Save to plan; an issue reaches PLAN.md through Claim."""
    app.session_state['intention'] = {'repo': app.session_state['repo'], 'text': '#3 x', 'issue': 3,
                                      'report': None, 'warnings': [], 'files': ['shop/cart.py']}
    app.run()
    assert not app.exception
    assert 'Save to plan' not in [b.label for b in app.button]

def test_branches_and_files_the_ai_left_bare_are_still_tags(app, monkeypatch):
    import json
    from impactmap import next_steps
    text = "Agree on cart.py with feat/2-coupon-codes, and watch fix/4-login-timeout."
    monkeypatch.setattr(next_steps, '_complete', lambda *a, **k: json.dumps(
        {"headline": "Talk first.", "steps": [{"text": text, "refs": ["feat/2-coupon-codes"]}]}))
    button(app, 'Add Task').click().run()
    next(t for t in app.text_area if t.label == 'Describe the change').input('Gift notes').run()
    button(app, 'Analyze').click().run()
    shown = html_text(app)
    assert ('Agree on <span class="im-tok im-tok-file">cart.py</span> with <span class="im-tok im-tok-branch">feat/2-coupon-codes</span>, '
            'and watch <span class="im-tok im-tok-branch">fix/4-login-timeout</span>.') in shown


def _github_repo(app, monkeypatch, token):
    """The demo shop as a GitHub repository with issue #30 (assigned to bob) and #31 (nobody's);
    returns the list of commits made to PLAN.md on the plan branch, which does not exist yet."""
    from impactmap import github
    import streamlit as st
    shop, commits = app.session_state['repo'], []
    if token:
        monkeypatch.setenv('GITHUB_TOKEN', token)
    monkeypatch.setenv('IMPACTMAP_PLAN_WRITE', '1')
    monkeypatch.setattr(github, 'current_login', lambda: 'kiki' if token else '')
    monkeypatch.setattr(github, 'prepare', lambda url: (shop, [], []))

    def issue(n, title, assignees):
        return {'number': n, 'title': title, 'login': 'bob', 'assignees': assignees, 'comments': 0, 'body': '',
                'url': f'https://github.com/octo/shop/issues/{n}', 'labels': [], 'created_at': '', 'due': ''}
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [issue(30, 'Gift wrap', ['bob']),
                                                                    issue(31, 'Show the cart total', [])])
    monkeypatch.setattr(github, 'issue_claims', lambda *a: ({}, []))
    monkeypatch.setattr(github, 'remote_heads', lambda *a: 'same')
    monkeypatch.setattr(github, 'issue_closed', lambda owner, name, n: '')
    monkeypatch.setattr(github, 'read_file', lambda *a: None)
    monkeypatch.setattr(github, 'write_file', lambda *a: commits.append(a[-1]))
    monkeypatch.setattr(github, 'create_branch', lambda owner, name, branch, path, text, message:
                        commits.append((message, text)))
    st.cache_data.clear()
    app.session_state['repo'] = 'https://github.com/octo/shop'
    return commits


def test_opening_a_github_repository_never_writes_to_it(app, monkeypatch):
    """PR #46 review: with a token that can write, opening the page created impactmap/plan."""
    commits = _github_repo(app, monkeypatch, 'test-sync-token')
    app.run()
    assert not app.exception and commits == []
    assert not any('Not saved' in w.value for w in app.warning)


def test_without_a_token_the_synced_plan_shows_with_no_warning(app, monkeypatch):
    """PR #46 review: every view warned "No GitHub token: nothing is saved" to visitors who saved nothing."""
    commits = _github_repo(app, monkeypatch, None)
    app.run()
    assert not app.exception and commits == []
    assert not any('Not saved' in w.value or 'No GitHub token' in w.value for w in app.warning)


def test_a_claim_saves_the_sync_and_the_claimed_section_with_its_files(app, monkeypatch):
    from impactmap import github
    commits = _github_repo(app, monkeypatch, 'test-sync-token')
    posted = []
    monkeypatch.setattr(github, 'save_claim', lambda owner, name, n, body, comment_id=0, login='':
                        posted.append(n) or ('https://github.com/octo/shop/issues/31#c1', []))
    app.run()
    button(app, 'Add Task').click().run()
    app.segmented_control(key='task_kind').set_value('Claim an issue').run()
    app.radio(key='task_issue').set_value(31).run()
    button(app, 'Next: predict files').click().run()
    button(app, 'Review & claim #31').click().run()
    button(app, 'Post comment and assign me').click().run()
    assert not app.exception and posted == [31]
    assert len(commits) == 1                               # one commit: the sync and the claim together
    message, text = commits[0]
    assert message.startswith('Sync PLAN.md: create impactmap/plan') and '#30' in message and '#31' in message
    section = text[text.index('## #31'):]
    assert '**Owner:** kiki' in section and 'shop/cart.py' in section     # its files, for the merge notification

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
    # feat/2-coupon-codes edits shop/cart.py too; the other two branches are unrelated.
    assert '1 edits the same files' in shown and '2 unrelated, dimmed' in shown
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
    assert '2 edit the same files' in shown and '1 unrelated, dimmed' in shown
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

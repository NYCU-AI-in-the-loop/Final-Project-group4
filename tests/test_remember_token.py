"""Remember this token in this browser: the start page asks token_store (localStorage) to save,
forget or load it. AppTest has no browser, so "the browser answered" is set as `saved_token`."""
import json
from datetime import date

import pytest


@pytest.fixture
def start(tmp_path, monkeypatch):
    import dotenv
    from streamlit.testing.v1 import AppTest
    from demo.make_demo_repo import build
    from impactmap import github
    for key in ('GITHUB_TOKEN', 'IMPACTMAP_GITHUB_ONLY', 'AI_PROVIDER'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'current_login', lambda: '')
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    monkeypatch.setenv('IMPACTMAP_BASE', 'main')
    shop = str(build(tmp_path / 'bookshop', today=date(2026, 12, 17)))

    def page(**state):
        app = AppTest.from_file('../app.py', default_timeout=30)
        for k, v in state.items():
            app.session_state[k] = v
        app.shop = shop
        return app.run()
    return page


def store_actions(app):
    return [json.loads(c.proto.json).get('action') for c in app.get('bidi_component')
            if 'impactmap.github_token' in c.proto.json]


def fill(app, url, token='', remember=None):
    next(t for t in app.text_input if t.label == 'GitHub repository URL').input(url)
    if token:
        next(t for t in app.text_input if t.label == 'GitHub token').input(token)
    box = next(c for c in app.checkbox if c.label == 'Remember this token in this browser')
    if remember is not None:
        box.check() if remember else box.uncheck()
    next(b for b in app.button if b.label == 'Next').click()
    return app.run()


def test_the_start_page_asks_the_browser_for_a_saved_token(start):
    app = start()
    assert store_actions(app) == ['load']
    box = next(c for c in app.checkbox if c.label == 'Remember this token in this browser')
    assert box.value is False                                 # off unless the browser holds one


def test_a_token_is_saved_only_when_remember_is_ticked(start):
    app = start(saved_token='')                               # the browser answered: nothing saved
    app = fill(app, app.shop, token='tok-typed')
    assert app.session_state['gh_token'] == 'tok-typed' and app.session_state['saved_token'] == ''
    assert store_actions(app) == []                           # nothing written to the browser

    app = start(saved_token='')
    app = fill(app, app.shop, token='tok-typed', remember=True)
    assert not app.exception
    assert store_actions(app) == ['save'] and app.session_state['saved_token'] == 'tok-typed'


def test_a_saved_token_is_used_and_unticking_remember_forgets_it(start):
    app = start(saved_token='tok-saved', gh_token='tok-saved')
    box = next(c for c in app.checkbox if c.label == 'Remember this token in this browser')
    token_box = next(t for t in app.text_input if t.label == 'GitHub token')
    assert box.value is True and token_box.placeholder == 'Using the token saved in this browser'
    kept = fill(app, app.shop)                                # Next with the empty box: the saved one
    assert kept.session_state['gh_token'] == 'tok-saved' and store_actions(kept) == []

    app = start(saved_token='tok-saved', gh_token='tok-saved')
    app = fill(app, app.shop, remember=False)
    assert store_actions(app) == ['forget']
    assert app.session_state['saved_token'] == '' and app.session_state['gh_token'] == ''


def test_a_saved_token_github_refuses_is_forgotten(start, monkeypatch):
    from impactmap import github

    def refused(url, cache_dir=None):
        raise RuntimeError('HTTP 401')
    monkeypatch.setattr(github, 'prepare', refused)
    app = start(saved_token='tok-old', gh_token='tok-old')
    app = fill(app, 'https://github.com/org/private')
    assert any('no longer works, so it was forgotten' in e.value for e in app.error)
    assert app.session_state['gh_token'] == ''
    app.run()                                                 # the next run tells the browser
    assert store_actions(app) == ['forget'] and app.session_state['saved_token'] == ''

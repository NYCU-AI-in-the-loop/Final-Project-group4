import json
from types import SimpleNamespace

import pytest

from impactmap.predictor import predict, resolve_model, OffTopic
from impactmap.analyze import analyze
from test_analyze import fake_client, people, repo  # noqa: F401


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ('AI_PROVIDER', 'OPENAI_MODEL', 'ANTHROPIC_MODEL', 'IMPACTMAP_MOCK',
                'OPENAI_API_KEY', 'ANTHROPIC_API_KEY'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv('GITHUB_TOKEN', raising=False)
    # The UI reads issues and the token's login from GitHub; tests never touch the network.
    from impactmap import github
    monkeypatch.setattr(github, 'open_issues', lambda owner, name: [])
    monkeypatch.setattr(github, 'current_login', lambda: '')


def claude_client(payload, sent, stop='end_turn'):
    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(stop_reason=stop, content=[
            SimpleNamespace(type='thinking'),
            SimpleNamespace(type='text', text='```json\n' + json.dumps(payload) + '\n```')])
    return SimpleNamespace(messages=SimpleNamespace(create=create))


PAYLOAD = {'off_topic': False, 'files': [
    {'path': 'api/auth.py', 'reason': 'Update auth', 'confidence': .9}]}


def test_claude_complete_report(repo):
    sent = {}
    client = claude_client(PAYLOAD, sent)
    report = analyze(repo, 'Add authentication', provider='claude',
                     predictor=lambda d, f, **kw: predict(d, f, client=client, **kw))
    assert report.provider == 'claude'
    assert report.model == 'claude-haiku-5-5'
    assert report.rows[0].risk == 'high'
    assert any(r.path == 'api/users.py' for r in report.rows)
    assert 'temperature' not in sent
    assert sent['max_tokens'] == 4096


def test_selection_precedence(monkeypatch):
    monkeypatch.setenv('AI_PROVIDER', 'claude')
    monkeypatch.setenv('ANTHROPIC_MODEL', 'custom-claude')
    assert resolve_model() == ('claude', 'custom-claude')
    assert resolve_model('openai') == ('openai', 'gpt-6-luna')
    assert resolve_model('claude', 'override') == ('claude', 'override')
    with pytest.raises(ValueError):
        resolve_model('invalid')


def test_ui_unavailable_repository_says_so(monkeypatch):
    import dotenv
    import streamlit as st
    from impactmap import github

    def unavailable_repo(url):
        raise ValueError('Repository unavailable')

    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'prepare', unavailable_repo)
    st.cache_data.clear()
    app = open_app()
    assert not app.exception
    assert 'Repository unavailable' in app.error[0].value and 'HOME' in app.error[0].value


DEFAULT_REPO = 'https://github.com/fastapi/full-stack-fastapi-template'


def open_app(repo=DEFAULT_REPO):
    """The app with a repository already chosen (as after the start page): the timeline."""
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'] = repo
    return app.run()


def add_task(app, text=None):
    """Open Add Task; with `text`, describe the change and press Analyze."""
    button(app, 'Add Task').click().run()
    if text is not None:
        next(t for t in app.text_area if t.label == 'Describe the change').input(text).run()
        button(app, 'Analyze').click().run()
    return app


def model_choice(app):
    return next((c for c in app.segmented_control if c.label == 'AI model'), None)


def providers_shown(choice):
    """The choice's labels without the model: "OpenAI · gpt-…" -> "OpenAI"."""
    return [o.split(' · ')[0] for o in choice.options]


def button(app, label):
    return next(b for b in app.button if b.label == label)



def test_ui_every_visit_starts_on_the_start_page(monkeypatch):
    """Even with a repository in the URL or IMPACTMAP_REPO set: those only fill in the box."""
    import dotenv
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setenv('IMPACTMAP_REPO', '/demo/bookshop')
    app = AppTest.from_file('../app.py', default_timeout=30).run()
    assert not app.exception
    assert [t.label for t in app.text_input] == ['GitHub repository URL', 'GitHub token']
    assert app.text_input[0].value == '/demo/bookshop'
    assert not app.segmented_control                  # the views appear once a repository is open


def counting_analyze(monkeypatch, calls):
    import importlib
    from impactmap import github
    module = importlib.import_module('impactmap.analyze')

    def fake_analyze(*args, **kwargs):
        calls.append(kwargs['provider'])
        return module.Report([], [], [], 'ai', provider=kwargs['provider'], model=kwargs['model'])
    monkeypatch.setattr(github, 'prepare', lambda url: ('.', [], []))
    monkeypatch.setattr(module, 'analyze', fake_analyze)


def test_ui_add_task_picks_the_model_and_keeps_the_choice(monkeypatch):
    import dotenv
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    calls = []
    counting_analyze(monkeypatch, calls)
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    app = add_task(open_app())
    choice = model_choice(app)
    assert providers_shown(choice) == ['OpenAI', 'Claude'] and choice.value == 'openai'   # AI_PROVIDER's default
    choice.set_value('claude').run()
    next(t for t in app.text_area if t.label == 'Describe the change').input('Add authentication').run()
    button(app, 'Analyze').click().run()
    assert not app.exception and calls == ['claude']
    assert app.session_state['ai_provider'] == 'claude'
    next(b for b in app.button if b.label == 'Clear').click().run()
    assert model_choice(add_task(app)).value == 'claude'          # kept for the next task


@pytest.mark.parametrize('key_value', [None, '', '   '])
def test_ui_add_task_says_which_key_is_missing_and_mock_needs_none(monkeypatch, key_value):
    import dotenv
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    counting_analyze(monkeypatch, [])
    if key_value is not None:
        monkeypatch.setenv('ANTHROPIC_API_KEY', key_value)
    app = open_app()
    assert not app.exception
    assert not any('Missing API key' in w.value for w in app.warning)   # the timeline needs no AI
    add_task(app)
    warning = next(w.value for w in app.warning if 'Missing API key' in w.value)
    assert 'OPENAI_API_KEY' in warning and 'ANTHROPIC_API_KEY' in warning and '.env' in warning
    assert button(app, 'Analyze').disabled and model_choice(app) is None
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    app.run()
    assert not button(app, 'Analyze').disabled
    assert model_choice(app) is None                                    # one key: nothing to choose
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    app.run()
    assert not button(app, 'Analyze').disabled
    assert providers_shown(model_choice(app)) == ['OpenAI', 'Claude'] and model_choice(app).disabled
    assert not any('Missing API key' in w.value for w in app.warning)


@pytest.mark.parametrize('configured_provider', ['gemini', '', '   '])
def test_ui_invalid_provider_defaults_to_openai(monkeypatch, configured_provider):
    import dotenv
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    calls = []
    counting_analyze(monkeypatch, calls)
    monkeypatch.setenv('AI_PROVIDER', configured_provider)
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    app = add_task(open_app())
    assert not app.exception
    assert model_choice(app).value == 'openai'
    assert any('Invalid AI_PROVIDER' in w.value for w in app.warning)
    next(t for t in app.text_area if t.label == 'Describe the change').input('Update auth flow').run()
    button(app, 'Analyze').click().run()
    assert not app.exception and calls == ['openai']


def test_ui_also_me_hides_my_emails_without_a_new_analysis(monkeypatch, people):
    import dotenv
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    from impactmap import github
    calls = []
    counting_analyze(monkeypatch, calls)
    monkeypatch.setattr(github, 'prepare', lambda url: (str(people), [], []))
    monkeypatch.setattr(github, 'current_login', lambda: 'alice')     # the token's login
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    monkeypatch.setenv('IMPACTMAP_BASE', 'main')
    import streamlit as st
    st.cache_data.clear()                                # other UI tests cached another repository
    app = add_task(open_app(), 'Add password reset to login')
    assert not app.exception

    def in_effect():
        return next(c.value for c in app.caption if 'Hiding' in c.value or 'Nothing is hidden' in c.value)
    picker = next(m for m in app.multiselect if m.label.startswith('Also me'))
    assert in_effect().startswith('Hiding work by `alice`')
    assert picker.options[0] == 'Alice Smith <alice@gmail.com> · maybe you'
    picker.select('alice@gmail.com').run()
    assert not app.exception
    assert '`alice@gmail.com`' in in_effect()            # as code: no mailto link
    assert len(calls) == 1                               # no new analysis
    next(b for b in app.button if b.label == 'Clear').click().run()
    assert app.session_state['also_me'] == ['alice@gmail.com']     # kept after my task is cleared


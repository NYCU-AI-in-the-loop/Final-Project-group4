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


@pytest.mark.parametrize('payload,stop', [(PAYLOAD, 'max_tokens'), ({'files': []}, 'end_turn'),
                                         ([], 'end_turn')])
def test_bad_claude_output_falls_back(payload, stop):
    result = predict('Update auth flow', ['api/auth.py'], provider='claude',
                     client=claude_client(payload, {}, stop))
    assert result.source == 'keyword'
    assert result.provider == 'claude'


def test_claude_off_topic():
    with pytest.raises(OffTopic):
        predict('Tell me a joke', ['api/auth.py'], provider='claude',
                client=claude_client({'off_topic': True, 'files': []}, {}))


def test_mock_does_not_call_provider(monkeypatch):
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    monkeypatch.setenv('IMPACTMAP_MOCK_DELAY', '0')
    result = predict('Add password reset', ['backend/app/api/routes/login.py'], provider='claude')
    assert result.source == 'mock'
    assert result.provider == result.model == ''


def test_missing_key_fallback():
    result = predict('Update auth flow', ['api/auth.py'], provider='claude')
    assert result.source == 'keyword'


def test_ui_selection_and_result(monkeypatch):
    import dotenv
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    from streamlit.testing.v1 import AppTest
    from impactmap import github
    import importlib
    module = importlib.import_module('impactmap.analyze')
    calls = []
    def fake_analyze(*args, **kwargs):
        calls.append(kwargs)
        return module.Report([], [], [], 'ai', provider=kwargs['provider'], model=kwargs['model'])
    monkeypatch.setattr(github, 'prepare', lambda url: ('.', [], []))
    monkeypatch.setattr(module, 'analyze', fake_analyze)
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    monkeypatch.setenv('IMPACTMAP_MOCK', '0')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    app = open_app()
    assert not app.exception
    app.session_state['model_picker'] = {'provider': 'claude'}
    app.text_area[0].input('Add authentication')
    button(app, 'Analyze').click().run()
    assert not app.exception
    assert calls[0]['provider'] == 'claude'
    assert 'claude-haiku-5-5' in app.info[0].value
    app.session_state['model_picker'] = {'provider': 'openai'}
    app.run()
    assert len(calls) == 1
    assert 'claude-haiku-5-5' in app.info[0].value


def test_openai_request_uses_selected_model():
    sent = {}
    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
            message=SimpleNamespace(content=json.dumps(PAYLOAD)))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    result = predict('Update auth flow', ['api/auth.py'], provider='openai', client=client)
    assert result.provider == 'openai'
    assert sent['model'] == 'gpt-6-luna'
    assert sent['reasoning_effort'] == 'none'
    assert 'temperature' not in sent


@pytest.mark.parametrize('key_value', [None, '', '   '])
def test_ui_missing_key_and_mock(monkeypatch, key_value):
    import dotenv
    from impactmap import github
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'prepare', lambda url: ('.', [], []))
    if key_value is not None:
        monkeypatch.setenv('ANTHROPIC_API_KEY', key_value)
    app = open_app()
    assert not app.exception
    assert button(app, 'Analyze').disabled
    assert all(o['disabled'] for o in picker_data(app)['options'])
    assert not picker_data(app)['disabled']
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    app.run()
    assert not button(app, 'Analyze').disabled
    assert [o['value'] for o in picker_data(app)['options'] if not o['disabled']] == ['openai']
    assert picker_data(app)['selected'] == 'openai'
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    app.run()
    assert picker_data(app)['disabled']
    assert not button(app, 'Analyze').disabled
    assert [o['label'] for o in picker_data(app)['options']] == ['OpenAI', 'Claude']
    assert any('MOCK mode' in c.value for c in app.caption)
    assert not any('Missing API key' in w.value for w in app.warning)


@pytest.mark.parametrize('key_value', [None, '', '   '])
def test_ui_missing_keys_visible_before_typing(monkeypatch, key_value):
    import dotenv
    from impactmap import github

    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'prepare', lambda url: ('.', [], []))
    if key_value is not None:
        for name in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY'):
            monkeypatch.setenv(name, key_value)
    app = open_app()
    assert not app.exception
    warning = next(w.value for w in app.warning if 'Missing API key' in w.value)
    assert 'OPENAI_API_KEY' in warning
    assert 'ANTHROPIC_API_KEY' in warning
    assert '.env' in warning
    # The timeline needs no AI, so it does not warn.
    app.session_state['view'] = 'Timeline'
    app.run()
    assert not any('Missing API key' in w.value for w in app.warning)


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


@pytest.mark.parametrize('provider,key,label,missing_label', [
    ('openai', 'OPENAI_API_KEY', 'OpenAI', 'Claude'),
    ('claude', 'ANTHROPIC_API_KEY', 'Claude', 'OpenAI'),
])
def test_ui_only_reports_unconfigured_key(monkeypatch, provider, key, label, missing_label):
    import dotenv
    from impactmap import github
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'prepare', lambda url: ('.', [], []))
    monkeypatch.setenv(key, 'test-placeholder')
    app = open_app()
    assert not app.exception
    assert not any('Missing API key' in w.value for w in app.warning)
    options = picker_data(app)['options']
    assert any(o['label'] == label and not o['disabled'] for o in options)
    assert any(o['label'] == f'{missing_label} (Missing API key)' and o['disabled'] for o in options)
    assert picker_data(app)['selected'] == provider
    assert not button(app, 'Analyze').disabled
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    app.run()
    assert not any('Missing API key' in w.value for w in app.warning)
    assert [o['label'] for o in picker_data(app)['options']] == ['OpenAI', 'Claude']
    assert not button(app, 'Analyze').disabled


@pytest.mark.parametrize('configured_provider', ['gemini', '', '   '])
def test_ui_invalid_provider_defaults_to_openai(monkeypatch, configured_provider):
    import dotenv
    import importlib
    from impactmap import github
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    monkeypatch.setattr(github, 'prepare', lambda url: ('.', [], []))
    monkeypatch.setenv('AI_PROVIDER', configured_provider)
    monkeypatch.setenv('OPENAI_API_KEY', 'test-placeholder')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-placeholder')
    module = importlib.import_module('impactmap.analyze')
    calls = []

    def fake_analyze(*args, **kwargs):
        calls.append(kwargs['provider'])
        return module.Report([], [], [], 'ai', provider=kwargs['provider'], model=kwargs['model'])

    monkeypatch.setattr(module, 'analyze', fake_analyze)
    app = open_app()
    assert not app.exception
    assert picker_data(app)['selected'] == 'openai'
    assert any('Invalid AI_PROVIDER' in w.value for w in app.warning)

    app.text_area[0].input('Update auth flow')
    button(app, 'Analyze').click().run()
    assert not app.exception
    assert calls == ['openai']

    app.session_state['model_picker'] = {'provider': 'claude'}
    button(app, 'Analyze').click().run()
    assert not app.exception
    assert calls == ['openai', 'claude']


DEFAULT_REPO = 'https://github.com/fastapi/full-stack-fastapi-template'


def open_app(view='Analyze', repo=DEFAULT_REPO):
    """The app with a repository already chosen (as after the start page), showing `view`."""
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file('../app.py', default_timeout=30)
    app.session_state['repo'] = repo
    app.session_state['view'] = view
    return app.run()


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


def picker_data(app):
    # The page has several custom components; the model picker is the one with options.
    return next(d for d in (json.loads(c.proto.json) for c in app.get('bidi_component')) if 'options' in d)


def test_ui_also_me_hides_my_emails_without_a_new_analysis(monkeypatch, people):
    import dotenv
    monkeypatch.setattr(dotenv, 'load_dotenv', lambda *a, **k: None)
    from streamlit.testing.v1 import AppTest
    from impactmap import github, repo_scan
    import importlib
    module = importlib.import_module('impactmap.analyze')
    real_analyze, calls = module.analyze, []
    files = repo_scan.list_files(people)
    client = fake_client({'off_topic': False, 'files': [{'path': f, 'reason': 'x', 'confidence': .5} for f in files]})

    def counted(*args, **kwargs):
        calls.append(kwargs)
        kwargs.pop('provider'), kwargs.pop('model')
        return real_analyze(*args, predictor=lambda d, f, readme='', **k: predict(d, f, readme, client=client), **kwargs)
    monkeypatch.setattr(github, 'prepare', lambda url: (str(people), [], []))
    monkeypatch.setattr(module, 'analyze', counted)
    monkeypatch.setattr(github, 'current_login', lambda: 'alice')     # the token's login
    monkeypatch.setenv('IMPACTMAP_MOCK', '1')
    monkeypatch.setenv('IMPACTMAP_BASE', 'main')
    import streamlit as st
    st.cache_data.clear()                                # other UI tests cached another repository
    app = open_app()
    app.text_area[0].input('Add password reset to login')
    button(app, 'Analyze').click().run()
    assert not app.exception

    def table():
        return next(h.proto.body for h in app.get('html') if 'im-table' in h.proto.body)
    def in_effect():
        return next(c.value for c in app.caption if 'Hiding' in c.value or 'Nothing is hidden' in c.value)
    picker = app.multiselect[0]
    assert in_effect().startswith('Hiding work by `alice`')
    assert picker.options[0] == 'Alice Smith <alice@gmail.com> · maybe you'
    assert 'Alice Smith' in table() and 'alice-local' in table()
    picker.select('alice@gmail.com').run()
    assert not app.exception
    assert 'Alice Smith' not in table() and 'alice-local' not in table()
    assert '`alice@gmail.com`' in in_effect()            # as code: no mailto link
    assert len(calls) == 1                               # no new analysis

    # The picker is drawn only while an intention is shown; its picks must outlive Clear.
    next(b for b in app.button if b.label == 'Clear').click().run()
    assert not app.multiselect
    assert app.session_state['also_me'] == ['alice@gmail.com']
    app.text_area[0].input('Add password reset to login')
    next(b for b in app.button if b.label == 'Analyze').click().run()
    assert not app.exception
    assert app.multiselect[0].value == ['alice@gmail.com']
    assert 'Alice Smith' not in table() and 'alice-local' not in table()

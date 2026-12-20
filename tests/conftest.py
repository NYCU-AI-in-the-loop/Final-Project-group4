import pytest


@pytest.fixture(autouse=True)
def fresh_streamlit_cache():
    """Every test starts with an empty st.cache_data.

    The app caches across sessions (e.g. my_login, keyed by the token, which is empty in tests), and
    AppTest runs share the process: a login cached by one test would hide another test's patch.
    """
    import streamlit as st
    st.cache_data.clear()
    yield


@pytest.fixture(autouse=True)
def no_github_network(monkeypatch):
    """No test reaches GitHub: an unpatched github.api call fails as if GitHub were offline.

    The page reads PLAN.md from GitHub's plan branch whenever a GitHub URL is open; tests that
    need answers patch github.api (or the function calling it) themselves, which overrides this.
    """
    from impactmap import github

    def offline(path, method="GET", body=None):
        raise RuntimeError("GitHub is not reachable in tests")
    monkeypatch.setattr(github, "api", offline)
    yield


@pytest.fixture(autouse=True)
def no_real_summary_call(monkeypatch):
    """The UI writes "What to do next" with the model whenever a key is set, and UI tests set a fake
    key. A call without a fake client would go to the real API: answer with a fixed summary instead
    and record it, so tests stay offline and can see the summary was asked for."""
    import json
    from impactmap import next_steps
    real, calls = next_steps._complete, []

    def fake(client, provider, model, system, user, source="ai"):
        if client is not None:
            return real(client, provider, model, system, user, source)
        calls.append(user)
        return json.dumps({"headline": "Fake AI summary.", "steps": [{"text": "Fake step.", "refs": []}]})
    monkeypatch.setattr(next_steps, "_complete", fake)
    return calls


@pytest.fixture(autouse=True)
def no_real_task_text_call(monkeypatch):
    """Save to plan asks the model for a title and description whenever a key is set: without a
    fake client, answer as if the model failed, so the rules write them and tests stay offline."""
    from impactmap import task_text
    real = task_text._complete

    def fake(client, provider, model, system, user, source="ai"):
        if client is not None:
            return real(client, provider, model, system, user, source)
        raise ValueError("no model in tests")
    monkeypatch.setattr(task_text, "_complete", fake)

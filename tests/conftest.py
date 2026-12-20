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

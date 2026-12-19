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

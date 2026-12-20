"""The GitHub token remembered in this browser, when the user asks for it on the start page.

The token is kept in the browser's localStorage under STORAGE_KEY, never on the server: the server
still gets it per session (app.py's `gh_token`, then github.use_token()). The component draws
nothing; app.py sends it one action per run (see token_store.js) and hides its slot with CSS.
"""
from pathlib import Path

import streamlit as st

STORAGE_KEY = "impactmap.github_token"

token_store = st.components.v2.component(
    "impactmap_token_store",
    html="<span></span>",
    js=Path(__file__).with_name("token_store.js").read_text(),
)

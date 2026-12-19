"""Timeline component: the chart from timeline.html(), where a card can be clicked.

A click reports the card as `clicked` (app.py shows its details); a double-click opens its
GitHub page in a new tab and reports nothing. st.html cannot do this: it runs no script.
"""
from pathlib import Path

import streamlit as st

from impactmap import timeline

timeline_board = st.components.v2.component(
    "impactmap_timeline",
    html='<div class="imt-root"></div>',
    css=timeline.CSS,
    js=Path(__file__).with_name("timeline_board.js").read_text(),
)

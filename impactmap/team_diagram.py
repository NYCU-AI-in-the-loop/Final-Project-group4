"""Team diagram component: a git graph with issue cards, drawn by Cytoscape.js in the browser.

Python computes every element and position (see impactmap/diagram.py); the browser only draws
them and reports the clicked card as `selected`.
"""
from pathlib import Path

import streamlit as st

team_diagram = st.components.v2.component(
    "impactmap_team_diagram",
    html='<div class="im-diagram"></div>',
    css="""
        .im-diagram { width: 100%; min-height: 200px; border-radius: 8px;
            border: 1px solid var(--st-border-color, #ddd); }
    """,
    js=Path(__file__).with_name("team_diagram.js").read_text(),
)

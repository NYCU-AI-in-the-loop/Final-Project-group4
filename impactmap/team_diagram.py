"""Team diagram component: a git graph with issue cards, drawn by Cytoscape.js in the browser.

Python computes every element and position (see impactmap/diagram.py); the browser draws them on
a pannable, zoomable canvas, shows hover tips, and reports the clicked card as `selected`.
"""
from pathlib import Path

import streamlit as st

team_diagram = st.components.v2.component(
    "impactmap_team_diagram",
    html="""
        <div class="im-board">
          <div class="im-diagram"></div>
          <div class="im-tip" hidden></div>
          <div class="im-zoom">
            <button type="button" data-zoom="out" title="Zoom out">−</button>
            <button type="button" data-zoom="fit" title="Fit everything" class="im-level">100%</button>
            <button type="button" data-zoom="in" title="Zoom in">+</button>
            <button type="button" class="im-full" title="Full screen (Esc to leave)">⛶</button>
          </div>
        </div>
    """,
    css="""
        .im-board { position: relative; border-radius: 12px; overflow: hidden;
            background-color: #1b1d23; border: 1px solid #2c2f38;
            --dot: rgba(255, 255, 255, 0.09); }
        /* As tall as its rows need (--rows-height, from diagram.elements(), 320 to 620px), so a few
           cards do not sit on an empty board; the whole screen in full-screen mode. */
        .im-diagram { width: 100%; height: var(--rows-height, 520px); cursor: grab;
            background-image: radial-gradient(var(--dot) 1.2px, transparent 1.2px);
            background-size: 22px 22px; }
        .im-diagram:active { cursor: grabbing; }
        .im-tip { position: absolute; z-index: 5; max-width: 340px; pointer-events: none;
            padding: 10px 12px; border-radius: 10px; background: #2a2d36; color: #e6e8ef;
            border: 1px solid #3a3e4a; box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
            font: 12px/1.45 ui-sans-serif, system-ui, sans-serif; }
        .im-tip div { overflow-wrap: anywhere; }
        .im-tip .title { font-weight: 600; font-size: 13px; margin-bottom: 2px; }
        .im-tip .muted, .im-tip .hint { color: #9aa1b1; }
        .im-tip .hint { margin-top: 6px; font-size: 11px; }
        .im-tip .head { margin-top: 6px; color: #9aa1b1; font-size: 11px; text-transform: uppercase;
            letter-spacing: 0.04em; }
        .im-tip .file { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; }
        .im-tip .warn { color: #ff8a80; margin-top: 4px; }
        .im-zoom { position: absolute; right: 12px; bottom: 12px; display: flex; gap: 2px;
            padding: 3px; border-radius: 10px; background: #2a2d36; border: 1px solid #3a3e4a; }
        .im-zoom button { min-width: 30px; height: 28px; padding: 0 6px; border: 0; border-radius: 7px;
            background: transparent; color: #e6e8ef; font: 13px ui-sans-serif, system-ui, sans-serif;
            cursor: pointer; }
        .im-zoom button:hover { background: #3a3e4a; }
        .im-zoom .im-level { min-width: 48px; font-variant-numeric: tabular-nums; }
        .im-zoom .im-full { font-size: 15px; border-left: 1px solid #3a3e4a; border-radius: 0 7px 7px 0; }
        .im-board:fullscreen { border: 0; border-radius: 0; }
        .im-board:fullscreen .im-diagram { height: 100vh; }
        /* Fallback when the browser refuses full screen: cover the browser window. */
        .im-board.im-max { position: fixed; inset: 0; z-index: 999990; border: 0; border-radius: 0; outline: none; }
        .im-board.im-max .im-diagram { height: 100vh; }
    """,
    js=Path(__file__).with_name("team_diagram.js").read_text(),
)

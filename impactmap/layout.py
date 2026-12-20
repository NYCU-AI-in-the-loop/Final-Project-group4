"""Page chrome shared by every screen: the dark styling, the top bar and the start page's text.

Colors follow the UI reference in UI_ref/ (dark surface, cyan accent); .streamlit/config.toml
sets the same theme for Streamlit's own widgets.
"""
from urllib.parse import quote

ACCENT = "#67d4f5"

# A branch icon as an image: st.html removes inline <svg>, but keeps <img> with a data URI.
_LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" '
             f'stroke="{ACCENT}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
             '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="9" r="2"/>'
             '<path d="M6 7v10"/><path d="M18 11c0 4-6 3-12 6"/></svg>')
LOGO = f'<img class="im-logo" alt="" src="data:image/svg+xml,{quote(_LOGO_SVG)}">'

BRAND = f'<div class="im-brand">{LOGO}<span class="im-brand-name">Impact Map</span></div>'

HERO = ('<div class="im-hero"><div class="im-h1">End your merge conflicts</div>'
        '<p>Reads unmerged branches, open PRs and claimed issues, and flags the work that may collide '
        'with yours.</p></div>')

# Nothing that looks like a tag may appear inside this text, not even in a comment: st.html's
# sanitizer then drops the whole style block.
CSS = """
<style>
/* The token_store component draws nothing: no gap where it sits. */
.st-key-im_token_store { display: none; }
/* Streamlit's own top bar is replaced by ours, which stays fixed at the top of the window. */
header[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] { padding-top: 6rem; }
.st-key-im_header { position: fixed; top: 0; left: 0; right: 0; z-index: 999990; min-height: 64px;
  padding: 0 2rem; justify-content: center; background: #0e121a; border-bottom: 1px solid #1f2532; }
/* The name takes only the room it needs. */
.st-key-im_header [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
  flex: 0 0 auto; width: auto; min-width: 0; margin-right: 2.5rem; }
/* The Claim dialog (UI_ref A5). Its own title becomes a small label above the issue's title. The
   dialog's content has 24px padding at the sides: header, body and footer reach past it to its edges,
   so their rules run across the whole dialog, and the column rule runs from one to the other. */
[role="dialog"]:has(.st-key-im_claim_head) > h2 { padding: 24px 28px 0; }
[role="dialog"]:has(.st-key-im_claim_head) > h2 p { font-size: 13px; font-weight: 600; letter-spacing: 0.06em;
  text-transform: uppercase; color: #9aa4b2; }
[data-testid="stLayoutWrapper"]:has(> .st-key-im_claim_head),
[data-testid="stLayoutWrapper"]:has(> .st-key-im_claim_body),
[data-testid="stLayoutWrapper"]:has(> .st-key-im_claim_foot) { margin-left: -24px; margin-right: -24px;
  width: calc(100% + 48px) !important; max-width: none; }
.st-key-im_claim_head { margin-top: -8px; padding: 0 28px 22px;
  border-bottom: 1px solid #262d3a; }
.im-claim-title { font-size: 23px; font-weight: 700; line-height: 1.35; color: #e6edf3; }
.im-claim-title a { color: #67d4f5; text-decoration: none; }
.st-key-im_claim_body { margin-top: -16px; }
.st-key-im_claim_body > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] { gap: 0; }
.st-key-im_claim_body > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"]
  > [data-testid="stColumn"] { padding: 22px 28px 22px; }
.st-key-im_claim_body > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"]
  > [data-testid="stColumn"]:last-child { border-left: 1px solid #262d3a; }
.st-key-im_claim_foot { margin: -16px 0 -24px; padding: 18px 28px; gap: 12px;
  border-top: 1px solid #262d3a; }
.st-key-im_edit_foot { padding-top: 18px; border-top: 1px solid #262d3a; gap: 12px; }
.st-key-im_claim_foot button, .st-key-im_edit_foot button { height: 44px; padding: 0 20px; }
/* The comment in short (A5). */
.im-preview { border: 1px solid #262d3a; border-radius: 10px; background: #0f141c; padding: 16px 16px 12px;
  font-size: 14px; line-height: 1.5; color: #e6edf3; }
.im-preview p { margin: 8px 0 6px; }
.im-preview ul { margin: 0 0 4px; padding-left: 18px; }
.im-preview li { margin: 2px 0; }
.im-preview code { font-size: 12.5px; color: #c9d1d9; background: transparent; overflow-wrap: anywhere; }
.im-preview .im-more { color: #9aa4b2; }
.im-preview .im-overlap { color: #f87171; }
/* A file checklist (Claim, Edit file list): ruled rows, folders on a band, files indented under them. */
[class*="st-key-im_checklist_"] { padding: 0 !important; }
[class*="st-key-im_ckfolder_"], [class*="st-key-im_ckrow_"] { min-height: 44px; padding: 0 14px;
  border-bottom: 1px solid #1f2633; }
[class*="st-key-im_ckfolder_"] { background: #161c26; }
[class*="st-key-im_ckrow_in_"] { padding-left: 44px; }
[class*="st-key-im_checklist_"] label code, [class*="st-key-im_ckfolder_"] label code { color: #e6edf3;
  background: transparent; padding: 0; font-size: 14px; }
[class*="st-key-im_ckfolder_"] label code { font-weight: 600; }
/* The two kinds of task in Add Task (UI_ref A3): the chosen one filled with the accent color. */
.st-key-task_kind [role="radiogroup"] { width: 100%; padding: 4px; gap: 4px; border: 1px solid #262d3a;
  border-radius: 10px; background: #0e121a; }
.st-key-task_kind [role="radiogroup"] button { flex: 1; height: 40px; border: 0; border-radius: 7px;
  background: transparent; color: #e6edf3; box-shadow: none; }
.st-key-task_kind [role="radiogroup"] button[aria-checked="true"],
.st-key-task_kind [role="radiogroup"] button[aria-checked="true"]:hover { background: #67d4f5; color: #0b1220; }
.st-key-task_kind [role="radiogroup"] button p { font-weight: 600; display: flex; align-items: center; gap: 6px; }
.st-key-task_kind [role="radiogroup"] button p::before { font: 400 18px "Material Symbols Rounded";
  -webkit-font-feature-settings: "liga"; font-feature-settings: "liga"; }
.st-key-task_kind [role="radiogroup"] button:nth-child(1) p::before { content: "add"; }
.st-key-task_kind [role="radiogroup"] button:nth-child(2) p::before { content: "task_alt"; }
/* Next to Add Task: the buttons that move the timeline (timeline.NAV), as tall as Add Task. */
.im-nav { display: flex; gap: 6px; }
.im-nav button { height: 2.5rem; min-width: 2.5rem; padding: 0 10px; border: 1px solid #262d3a;
  border-radius: 8px; background: #161b24; color: #c3cad5; cursor: pointer;
  font: 400 22px "Material Symbols Rounded"; -webkit-font-feature-settings: "liga";
  font-feature-settings: "liga"; display: inline-flex; align-items: center; justify-content: center; }
.im-nav button.im-nav-today { font: 600 15px ui-sans-serif, system-ui, -apple-system, sans-serif; }
.im-nav button:hover { border-color: #3b4558; color: #e6edf3; }
.st-key-add_task_button button { min-width: 9rem; }
/* Add Task keeps Streamlit's 40px height but has larger text and icon, less padding, and its
   content centered top to bottom. */
.st-key-add_task_button button { height: 2.5rem; min-height: 2.5rem; padding: 0 0.5rem; display: flex;
  align-items: center; justify-content: center; gap: 6px; }
.st-key-add_task_button button > div { display: flex; align-items: center; gap: 6px; }
.st-key-add_task_button button p { font-size: 17px; font-weight: 600; line-height: 1; margin: 0; }
/* The icon font draws its symbols a little above the middle of their box, so centered boxes still
   leave the icon above the text; translateY moves only the drawing down (raise it for more). */
.st-key-add_task_button button [data-testid="stIconMaterial"] { font-size: 24px; line-height: 1;
  display: inline-flex; align-items: center; height: 24px; transform: translateY(2px); }
.im-brand { display: flex; align-items: center; gap: 10px; }
.im-logo { width: 22px; height: 22px; }
.im-brand-name { font-weight: 700; font-size: 17px; }
/* HOME and GitHub in the top bar read as links, not buttons. */
.st-key-nav_home button, .st-key-nav_github a { background: transparent; border: 0; box-shadow: none;
  color: #c9d1db; padding: 0 6px; min-height: 0; }
.st-key-nav_home button:hover, .st-key-nav_github a:hover { color: #fff; background: transparent; }
.im-hero { margin: 14vh 0 28px; }
/* A div, not a heading: Streamlit gives headings its own spacing and a link icon. */
.im-hero .im-h1 { font-size: 2.6rem; font-weight: 800; line-height: 1.2; margin: 0 0 14px; }
.im-hero p { color: #b6bfcc; font-size: 1.1rem; margin: 0; }
.im-repo { font: 14px ui-monospace, SFMono-Regular, Menlo, monospace; color: #e6edf3; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.im-repo span { font-family: ui-sans-serif, system-ui, sans-serif; color: #9aa4b2; margin-left: 8px; }

/* Toasts (teammates starting or merging work, impactmap/live.py) open below the top bar and the
   Add Task row, not over their buttons. */
[data-testid="stToastContainer"] { top: 150px !important; }
/* A4: the band above the timeline that sums up my task and what it collides with. */
.st-key-im_summary { background: #121722; border: 1px solid #1f2532; border-radius: 10px;
  padding: 10px 16px; }
.im-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 10px; font-size: 15px;
  color: #e6edf3; }
.im-ok { font: 400 20px "Material Symbols Rounded"; color: #67d4f5; }
.im-muted { color: #9aa4b2; }
.im-pill { padding: 2px 10px; border-radius: 6px; font-size: 13px; font-weight: 600; }
.im-pill.im-same { background: #4a1d22; color: #fca5a5; }
.im-pill.im-near { background: #4a3d0c; color: #fde047; }
.im-source { margin-top: 4px; color: #7d8696; font-size: 12.5px; }
/* "What to do next" (impactmap/next_steps.py), under the summary band. Made to be
   read: one verdict line, then numbered sentences with room between them. Color is used for the
   verdict only (red = talk to someone first, cyan = you can start, grey = no files yet); people and
   status sit in a muted line under each sentence instead of inside it. */
.im-next { margin-top: 0; padding: 16px 20px 14px; background: #151c28; border: 1px solid #253045;
  border-radius: 10px; color: #e6edf3; }
.im-next-head { display: flex; align-items: flex-start; gap: 8px; font-size: 18px; font-weight: 700;
  line-height: 1.4; margin-bottom: 12px; }
.im-next-icon { font: 400 22px/1.15 "Material Symbols Rounded"; flex: none; }
.im-next-talk .im-next-icon { color: #f87171; }
.im-next-ok .im-next-icon { color: #67d4f5; }
.im-next-empty .im-next-icon { color: #8b95a7; }
.im-steps { list-style: none; counter-reset: step; margin: 0; padding: 0; }
.im-steps li { counter-increment: step; position: relative; padding: 10px 0 10px 36px;
  border-top: 1px solid #222b3b; }
.im-steps li::before { content: counter(step); position: absolute; left: 0; top: 10px; width: 24px;
  height: 24px; border-radius: 50%; background: #253045; color: #cbd5e1; font-size: 13px; font-weight: 700;
  display: flex; align-items: center; justify-content: center; }
.im-step-text { font-size: 15.5px; line-height: 1.65; color: #e6edf3; }
.im-step-who { margin-top: 2px; font-size: 13px; color: #8b95a7; }
.im-step-who span { display: inline-block; width: 18px; }
/* Code inside a sentence (files, branches, other code): inline, as wide as its text,
   monospace on a tint (as strong as GitHub's inline code), with a little space on both sides. A long path may break anywhere instead of
   jumping whole to the next line; a broken tag keeps its tint on both lines.
   Files are blue; branches are purple and start with a branch mark, so they differ by shape too.
   Classes start with im-tok- because .im-file is the affected-files table cell (display: flex). */
.im-tok { display: inline; white-space: normal; word-break: break-all; overflow-wrap: anywhere;
  font: 500 .9em ui-monospace, SFMono-Regular, Menlo, monospace; padding: .1em .4em; margin: 0 .25em;
  border-radius: 4px;
  background: rgba(110, 118, 129, .4); color: #e6edf3;
  box-decoration-break: clone; -webkit-box-decoration-break: clone; }
.im-tok-file { background: rgba(56, 139, 253, .28); color: #b6dcff; }
.im-tok-branch { background: rgba(163, 113, 247, .32); color: #e2d2ff; }
.im-tok-branch::before { content: "call_split"; font: 400 1.05em/1 "Material Symbols Rounded";
  vertical-align: -.15em; margin-right: .2em; }
/* The loading screen (UI_ref L3): over everything below the top bar until the first page is drawn. */
.st-key-im_loading { position: fixed; top: 64px; left: 0; right: 0; bottom: 0; z-index: 999980;
  background: #0e121a; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 0; text-align: center; }
.st-key-im_loading > div { width: auto; }
.im-load { display: flex; flex-direction: column; align-items: center; }
.im-load img { width: 240px; height: 110px; margin-bottom: 28px; }
.im-load-title { font-size: 1.9rem; font-weight: 800; color: #f5f7fa; margin: 0 0 12px; }
.im-load p { color: #b6bfcc; font-size: 1.05rem; max-width: 500px; margin: 0 0 32px; line-height: 1.5; }
.im-load-bar { position: relative; width: 480px; height: 3px; border-radius: 2px; background: #1f2532;
  overflow: hidden; }
.im-load-bar::after { content: ""; position: absolute; top: 0; left: 0; width: 22%; height: 100%;
  border-radius: 2px; background: #67d4f5; animation: im-load-run 1.6s ease-in-out infinite alternate; }
@keyframes im-load-run { from { transform: translateX(0); } to { transform: translateX(355%); } }
/* Every dialog (Add Task, Claim, Edit file list...) is centered vertically. Auto margins, not
   align-items: a dialog taller than the window then starts at the top and scrolls, never cut off. */
[data-testid="stDialog"] > div { margin-top: auto; margin-bottom: auto; }
/* A card's details (UI_ref D1-D3): a panel along the right edge, full height, over the dimmed page.
   Its dialog title is only for screen readers; the header and body rules run edge to edge. */
[data-testid="stDialog"]:has(.st-key-im_details_head) { padding: 0; justify-content: flex-end;
  align-items: stretch; background: rgba(5, 8, 12, 0.6); }
[data-testid="stDialog"]:has(.st-key-im_details_head) > div { width: min(600px, 100vw) !important; max-width: none;
  height: 100vh; max-height: none; margin: 0; overflow-y: auto; border-radius: 0; border: 0;
  border-left: 1px solid #262d3a; background: #10151d; animation: im-slide 0.18s ease-out; }
[role="dialog"]:has(.st-key-im_details_head) { width: 100% !important; max-width: none; min-height: 100%;
  border-radius: 0; border: 0; background: transparent; }
.st-key-im_details_desc h1, .st-key-im_details_desc h2, .st-key-im_details_desc h3,
.st-key-im_details_desc h4 { font-size: 16px; font-weight: 700; padding: 10px 0 2px; }
@keyframes im-slide { from { transform: translateX(40px); opacity: 0; } to { transform: none; opacity: 1; } }
[role="dialog"]:has(.st-key-im_details_head) > h2 { position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip-path: inset(50%); padding: 0; margin: 0; }
[role="dialog"]:has(.st-key-im_details_head) > button[aria-label="Close"] { top: 26px; right: 26px; z-index: 2; }
[data-testid="stLayoutWrapper"]:has(> .st-key-im_details_head) { margin: -8px -24px 0; width: calc(100% + 48px) !important;
  max-width: none; }
.st-key-im_details_head { padding: 30px 64px 24px 28px; border-bottom: 1px solid #262d3a; }
.st-key-im_details_body { padding: 8px 4px 24px; }
.st-key-im_details_desc { font-size: 15px; }
.st-key-im_details_desc p, .st-key-im_details_desc li { line-height: 1.6; }
.st-key-im_details_about { border: 1px dashed #2c3444; border-radius: 10px; background: #0f141c;
  padding: 16px 18px; gap: 8px; }
.st-key-im_details_unknown { border: 1px solid #1e3a5f; border-radius: 10px; background: #0f1b2b;
  padding: 16px 18px; gap: 14px; color: #cfe3ff; }
.st-key-im_details_body .imd.imd-label { margin-bottom: -6px; }
.im-load-step { margin-top: 12px; font: 13px ui-monospace, SFMono-Regular, Menlo, monospace; color: #9aa4b2;
  min-height: 1.3em; max-width: 640px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
"""


# The loading screen's branch graph: the main line with two branches whose dashes flow and whose
# last commits pulse. An <img> for the same reason as the logo (st.html removes inline <svg>).
_LOADING_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="110" viewBox="0 0 240 110" fill="none">'
    '<style>.flow{stroke-dasharray:7 5;animation:f 1.2s linear infinite}'
    '@keyframes f{to{stroke-dashoffset:-24}}'
    '.dot{transform-box:fill-box;transform-origin:center;animation:p 1.6s ease-in-out infinite}'
    '.late{animation-delay:.8s}@keyframes p{50%{opacity:.35;transform:scale(.7)}}</style>'
    '<path d="M24 55H216" stroke="#2a3140" stroke-width="2.5"/>'
    f'<path class="flow" d="M66 55C82 55 82 19 100 19H150C168 19 168 55 186 55" stroke="{ACCENT}" stroke-width="2.5"/>'
    '<path class="flow" d="M88 55C104 55 104 91 122 91H158" stroke="#a78bfa" stroke-width="2.5"/>'
    '<circle cx="18" cy="55" r="6" fill="#0e121a" stroke="#8b94a3" stroke-width="2.5"/>'
    '<circle cx="60" cy="55" r="6" fill="#0e121a" stroke="#8b94a3" stroke-width="2.5"/>'
    '<circle cx="222" cy="55" r="6" fill="#0e121a" stroke="#4b5563" stroke-width="2.5"/>'
    f'<circle class="dot" cx="125" cy="19" r="6.5" fill="{ACCENT}"/>'
    '<circle class="dot late" cx="162" cy="91" r="5" fill="#7c5cc4"/></svg>')

LOADING = ('<div class="im-load">'
           f'<img alt="" src="data:image/svg+xml,{quote(_LOADING_SVG)}">'
           '<div class="im-load-title">Mapping who works where…</div>'
           '<p>Following every unmerged branch, open PR and claimed issue in your repo.</p>'
           '<div class="im-load-bar"></div></div>')

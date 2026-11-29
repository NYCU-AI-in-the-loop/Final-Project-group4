"""Streamlit UI: describe a planned change, see which files and teammates it affects."""
from html import escape
from pathlib import Path, PurePosixPath

import streamlit as st
from dotenv import load_dotenv

import os

from impactmap import claims as claim_comments, diagram, github, repo_scan, mock
from impactmap.analyze import analyze
from impactmap.predictor import OffTopic, resolve_model, KEY_NAMES
from impactmap.model_picker import model_picker
from impactmap.team_diagram import team_diagram

load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_REPO = "https://github.com/fastapi/full-stack-fastapi-template"


@st.cache_data(ttl=600, show_spinner="Cloning / updating repository and fetching open PRs...")
def load_repo(text):
    """GitHub URL -> cached clone with open PRs; local path -> used as is."""
    if github.parse_url(text):
        path, prs, warnings = github.prepare(text)
        return str(path), prs, warnings
    if not Path(text).is_dir():
        raise ValueError(f"{text} is neither a GitHub URL nor a local directory")
    return text, [], []


@st.cache_data(ttl=120, show_spinner="Reading issues and claims from GitHub...")
def load_team(text):
    """(open issues, {issue: Claim}, warnings); empty for a local path."""
    owner_name = github.parse_url(text)
    if not owner_name:
        return [], {}, []
    try:
        issues = github.open_issues(*owner_name)
        claims, warnings = github.issue_claims(*owner_name, issues)
    except Exception as e:
        return [], {}, [f"Could not read issues from GitHub ({e}); the diagram shows branches only. "
                        "Setting GITHUB_TOKEN in .env avoids rate limits."]
    return issues, claims, warnings


@st.cache_data(ttl=3600, show_spinner=False)
def my_login():
    return github.current_login()


# Affected files table, drawn as HTML so the risk word looks highlighted with a marker and
# each file path gets a copy button on hover. Every value is HTML-escaped (paths, names and
# branch names come from other people's repositories).
TABLE_CSS = """
<style>
.im-wrap { overflow-x: auto; }
.im-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
.im-table th, .im-table td { padding: 0.45rem 0.6rem; text-align: left; vertical-align: top;
  border-bottom: 1px solid rgba(128, 128, 128, 0.25); }
.im-table th { font-weight: 600; opacity: 0.75; white-space: nowrap; }
.im-risk { font-weight: 700; padding: 0.05rem 0.35rem; border-radius: 0.2rem; }
/* Opaque marker + darker text of the same hue, so it reads the same in light and dark theme. */
.im-risk.high { background: #ffc9c9; color: #b71c1c; }
.im-risk.medium { background: #fff3a3; color: #7a5d00; }
.im-risk.low { background: #c8f2d4; color: #146c2e; }
.im-file { display: flex; align-items: flex-start; gap: 0.4rem; min-width: 12rem; max-width: 22rem; }
.im-file-text { flex: 1; min-width: 0; }
.im-name { font-weight: 600; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.im-dir { font-size: 0.75rem; opacity: 0.6; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.im-copy { visibility: hidden; flex: none; margin-left: auto; border: 0; background: none; padding: 0.1rem; cursor: pointer;
  color: inherit; opacity: 0.6; line-height: 0; }
.im-copy:hover { opacity: 1; }
.im-table tr:hover .im-copy, .im-copy:focus-visible { visibility: visible; }
.im-copy .icon { position: relative; display: inline-block; width: 14px; height: 14px; }
.im-copy .icon::before, .im-copy .icon::after { content: ""; position: absolute; border: 1.5px solid currentColor;
  border-radius: 2px; box-sizing: border-box; }
.im-copy .icon::before { left: 0; top: 0; width: 9px; height: 9px; border-right: 0; border-bottom: 0; }
.im-copy .icon::after { left: 4px; top: 4px; width: 10px; height: 10px; }
.im-copy .done { display: none; font-size: 14px; line-height: 14px; font-weight: 700; }
.im-copy.copied .icon { display: none; }
.im-copy.copied .done { display: inline; }
</style>
"""
# Plain spans drawn with CSS: Streamlit's HTML sanitizer removes <svg>.
COPY_ICON = '<span class="icon"></span><span class="done">✓</span>'
COPY_JS = """
<script>
if (!window.imCopyReady) {
  window.imCopyReady = true;
  document.addEventListener("click", (e) => {
    const btn = e.target.closest(".im-copy");
    if (!btn) return;
    const text = btn.dataset.path;
    const done = () => { btn.classList.add("copied"); setTimeout(() => btn.classList.remove("copied"), 1200); };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done);
    } else {  // e.g. opened over plain http on another machine
      const t = document.createElement("textarea");
      t.value = text; document.body.appendChild(t); t.select();
      document.execCommand("copy"); t.remove(); done();
    }
  });
}
</script>
"""


def file_cell(path):
    p = PurePosixPath(path)
    folder = f"{p.parent}/" if str(p.parent) != "." else ""
    full = escape(path)
    return (f'<div class="im-file" title="{full}"><div class="im-file-text">'
            f'<div class="im-name">{escape(p.name)}</div><div class="im-dir">{escape(folder)}</div></div>'
            f'<button class="im-copy" type="button" data-path="{full}" title="Copy path" '
            f'aria-label="Copy path {full}">{COPY_ICON}</button></div>')


def affected_table(rows):
    head = ["risk", "file", "why", "confidence", "from", "in-flight branches", "recent editors", "CODEOWNERS"]
    body = []
    for r in rows:
        cells = [
            f'<span class="im-risk {r.risk}">{r.risk}</span>',
            file_cell(r.path),
            escape(r.reason),
            f"{r.confidence:.2f}",
            escape(r.source),
            escape(", ".join(f"{b} ({a})" for b, a in r.branches)),
            escape(", ".join(f"{a} ({n})" for a, n in r.recent)),
            escape(", ".join(r.owners)),
        ]
        body.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    return (TABLE_CSS + '<div class="im-wrap"><table class="im-table"><thead><tr>'
            + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join(body) + "</tbody></table></div>" + COPY_JS)


st.set_page_config(page_title="Impact Map", layout="wide")
st.title("Impact Map")
st.caption("Before you start, see who is touching the same code.")

available_providers = [p for p, name in KEY_NAMES.items() if os.getenv(name, "").strip()]
if not mock.enabled():
    if not available_providers:
        st.warning(
            "Missing API key: set either `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. "
            "Set the key for the model you want to use in the project root `.env` "
            "(see `.env.example`), then restart Streamlit."
        )

# Settings stay under the title (not in the sidebar: toggling it lagged after an analysis),
# in an expander that starts open so first-time users see the repository, and can fold it away.
with st.expander("Repository and settings", expanded=True):
    repo_input = st.text_input("GitHub URL or local repository path", value=DEFAULT_REPO)
    try:
        repo, prs, repo_warnings = load_repo(repo_input)
        repo_error = None
    except Exception as e:
        repo_error = e
    if not repo_error:
        col_me, col_base, col_days = st.columns(3)
        me = col_me.text_input("Your GitHub login (excluded from warnings)", value=my_login())
        base = col_base.text_input("Base branch", value=repo_scan.default_base(repo))
        days = col_days.number_input("Recent-author window (days)", 7, 365, 90)
if repo_error:
    st.error(f"Could not open repository: {repo_error}. Change it under \"Repository and settings\".")
    st.stop()
st.caption(f"`{repo_input}` · {len(prs)} open PRs loaded as in-flight work" if prs else
           f"`{repo_input}` · local path: run `git fetch` there first so teammates' branches are up to date.")

# A form so that Cmd/Ctrl+Enter in the text area runs the analysis; outside a form it only
# applies the text and the button is not clicked.
with st.form("describe", border=False):
    description = st.text_area("What do you plan to change?",
                               placeholder="e.g. Add password reset by email to the login page")
    button_col, model_col = st.columns([1, 2.5], width=400, vertical_alignment="center")
    try:
        default_provider, _ = resolve_model()
    except ValueError:
        default_provider = "openai"
        st.warning("Invalid AI_PROVIDER configuration. Use openai or claude; defaulting to OpenAI.")
    if not mock.enabled() and available_providers and default_provider not in available_providers:
        default_provider = available_providers[0]
    model_labels = {"openai": "OpenAI", "claude": "Claude"}
    selectable_providers = list(KEY_NAMES) if mock.enabled() else available_providers
    selected_provider = st.session_state.get("model_picker", {}).get("provider")
    if selected_provider not in selectable_providers:
        selected_provider = default_provider if selectable_providers else None
    with model_col:
        selection = model_picker(
            key="model_picker",
            data={
                "selected": selected_provider,
                "disabled": mock.enabled(),
                "options": [
                    {"value": p,
                     "label": label + (" (Missing API key)" if p not in selectable_providers else ""),
                     "disabled": p not in selectable_providers}
                    for p, label in model_labels.items()
                ],
            },
            default={"provider": selected_provider},
            on_provider_change=lambda: None,
        )
    provider = selection.provider
    if provider not in selectable_providers:
        provider = selected_provider
    submitted = button_col.form_submit_button("Analyze", type="primary",
                                              disabled=not mock.enabled() and not available_providers)
    if mock.enabled():
        st.caption("MOCK mode: fixed sample data; no model API is called. Set IMPACTMAP_MOCK=0 to use AI.")

if submitted:
    provider, model = resolve_model(provider)
    if not mock.enabled() and not os.getenv(KEY_NAMES[provider], "").strip():
        st.error(f"Missing API key: {KEY_NAMES[provider]}. "
                 "Set it in the project root .env, then restart Streamlit.")
        st.stop()
    try:
        with st.spinner("Asking the AI and reading git history..."):
            report = analyze(repo, description, me=me, base=base, days=int(days), prs=prs, provider=provider, model=model)
    except (OffTopic, ValueError, RuntimeError) as e:
        st.error(str(e))
        st.stop()

    st.session_state["analysis_result"] = (repo_input, report, repo_warnings, description)

# The latest analysis is a private draft card: kept in this browser session only, never posted.
result = st.session_state.get("analysis_result")
if result and result[0] != repo_input:
    result = None
draft = None
if result:
    _, report, saved_warnings, draft_text = result
    draft = diagram.Card(id="draft", kind="draft", title=(draft_text.strip().splitlines() or ["draft"])[0],
                         author=me or "you", files=[r.path for r in report.rows if r.kind == "predicted"])

issues, claims, team_warnings = load_team(repo_input)
st.subheader("Who is working on what")
for w in team_warnings:
    st.warning(w)
try:
    cards = diagram.cards(repo, base, prs, issues, claims, repo_scan.in_flight_branches(repo, base))
    if draft:
        cards.append(draft)
        diagram.find_overlaps(cards)
    main_commits = repo_scan.recent_commits(repo, base, diagram.MAIN_COMMITS)
    shown = main_commits + [sha for c in cards for sha in c.commits[-diagram.MAX_DOTS:]]
    elements, height = diagram.elements(main_commits, cards, repo_scan.commit_info(repo, shown))
except RuntimeError as e:
    st.error(f"Could not read the git history: {e}")
    st.stop()
selection = team_diagram(key="team_diagram",
                         data={"elements": elements, "height": height, "scope": repo_input,
                               "selected": st.session_state.get("team_diagram", {}).get("selected")},
                         default={"selected": None}, on_selected_change=lambda: None)
st.caption("Blue = open PR, teal = branch, purple dashed = claimed issue not started, grey dashed = "
           "assigned issue, amber dotted = your draft; red = edits the same files as another card. "
           "Drag the canvas to move around, scroll to zoom, hover anything for details, click a card "
           "to see it below, double-click to open it on GitHub.")
if draft and st.button("Discard draft"):
    del st.session_state["analysis_result"]
    st.rerun()


ISSUE_TEXT_LIMIT = 4000   # characters of an issue sent to the AI


def overlap_labels(files, skip_id):
    """[(label, author, shared files)] for the claim comment: other work touching `files`."""
    found = []
    for c in cards:
        shared = sorted(set(files) & set(c.files))
        if c.id != skip_id and c.kind != "draft" and shared:
            found.append((diagram.work_label(c), c.author, shared))
    return found


@st.dialog("Claim issue", width="large")
def claim_dialog(issue):
    n = issue["number"]
    st.markdown(f"**[#{n}]({issue['url']})**")
    st.text(issue["title"])
    if not me:
        st.error("Fill in your GitHub login above (or set GITHUB_TOKEN in .env) first.")
        return
    files_key = f"claim_files:{repo_input}:{n}"
    if files_key not in st.session_state:
        text = f"{issue['title']}\n\n{issue['body']}"[:ISSUE_TEXT_LIMIT]
        try:
            with st.spinner("Asking the AI which files this issue will touch..."):
                p, m = resolve_model(provider)
                guess = analyze(repo, text, me=me, base=base, days=int(days), prs=prs, provider=p, model=m)
            st.session_state[files_key] = "\n".join(r.path for r in guess.rows if r.kind == "predicted")
        except (OffTopic, ValueError, RuntimeError) as e:
            st.warning(f"Could not predict the files ({e}). List them yourself.")
            st.session_state[files_key] = ""
    listed = st.text_area("Files you expect to touch, one per line. The AI guessed these: check and edit them.",
                          key=files_key, height=180)
    files = [line.strip() for line in listed.splitlines() if line.strip()]
    overlaps = overlap_labels(files, f"issue:{n}")
    for label, author, shared in overlaps:
        st.warning(f"{label} ({author}) also edits " + ", ".join(f"`{f}`" for f in shared))
    body = claim_comments.build(me, files, overlaps)
    st.caption(f"Posting adds this comment to #{n} (public) and assigns {me}:")
    st.code(body, language="markdown")
    if st.button("Post comment and assign me", type="primary", disabled=not files):
        try:
            url, warnings = github.save_claim(*github.parse_url(repo_input), n, body, login=me)
        except github.WriteError as e:
            st.error(str(e))
            return
        load_team.clear()
        del st.session_state[files_key]
        st.session_state["claim_posted"] = (n, url, warnings)
        st.rerun()




def show_card(card):
    # Titles come from other people's PRs and issues: shown as plain text, not markdown.
    st.text(f"{diagram.work_label(card)}  {card.title}")
    if card.url.startswith("https://github.com/"):
        st.markdown(f"[Open on GitHub ↗]({card.url})")
    st.caption(f"{card.author} · {diagram.STATUS[card.kind]}"
               + (f" · issue #{card.issue}" if card.issue else "")
               + (f" · claimed {card.since[:10]}" if card.since else ""))
    for other_id, shared in card.overlaps.items():
        other = next(c for c in cards if c.id == other_id)
        st.warning(f"Overlaps with {diagram.work_label(other)} ({other.author}): " + ", ".join(f"`{f}`" for f in shared))
    if card.files:
        st.markdown("\n".join(f"- `{f}`" for f in card.files))
    elif card.kind == "unknown":
        st.info("Assigned, but nobody has listed the files yet: no claim comment and no commits.")


def show_draft():
    for w in saved_warnings + report.warnings:
        st.warning(w)
    label = {"ai": f"AI ({report.provider} · {report.model})", "mock": "MOCK data (AI not called)"}.get(
        report.source, "keyword matching (not AI)")
    st.info(f"Predicted files come from **{label}**. They are guesses: check them before acting.")
    for r in (r for r in report.rows if r.risk == "high"):
        who = ", ".join(f"{a} on `{b}`" for b, a in r.branches)
        st.warning(f"`{r.path}` is also being edited by {who}. Consider talking to them before you start.")
    st.html(affected_table(report.rows), unsafe_allow_javascript=True)


# Details of the clicked card; right after an analysis, the draft's.
selected = next((c for c in cards if c.id == selection.selected), draft)
if selected is not None:
    st.divider()
    if selected is draft:
        st.subheader("Your draft: affected files")
        show_draft()
    else:
        show_card(selected)

posted = st.session_state.pop("claim_posted", None)
if posted:
    st.success(f"Claimed #{posted[0]}: {posted[1]}")
    for w in posted[2]:
        st.warning(w)

# Issues nobody has started: no branch, no claim comment, and not assigned to someone else.
started = {c.issue for c in cards if c.kind in ("pr", "branch", "planned") and c.issue}
takeable = [i for i in issues if i["number"] not in started and (not i["assignees"] or me in i["assignees"])]
if takeable:
    with st.expander(f"Issues you can take ({len(takeable)})", expanded=True):
        for issue in takeable:
            text_col, button_col = st.columns([8, 1], vertical_alignment="center")
            text_col.text(f"#{issue['number']}  {issue['title']}")
            if button_col.button("Claim", key=f"claim:{issue['number']}"):
                claim_dialog(issue)

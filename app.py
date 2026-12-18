"""Streamlit UI: describe a planned change, see which files and teammates it affects."""
import re
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path, PurePosixPath

import streamlit as st
from dotenv import load_dotenv

import os

from impactmap import claims as claim_comments, diagram, github, identity, intention, repo_scan, mock
from impactmap.analyze import analyze, for_user, next_steps
from impactmap.predictor import OffTopic, resolve_model, KEY_NAMES
from impactmap.model_picker import model_picker
from impactmap.team_diagram import team_diagram
from impactmap import planning_page

load_dotenv(Path(__file__).resolve().parent / ".env")

# IMPACTMAP_REPO / IMPACTMAP_BASE only change what the fields start with (e.g. a local clone for testing).
DEFAULT_REPO = os.getenv("IMPACTMAP_REPO") or "https://github.com/fastapi/full-stack-fastapi-template"


@st.cache_data(ttl=600, max_entries=4, show_spinner="Cloning / updating repository and fetching open PRs...")
def load_repo(text, fetch=0):
    """GitHub URL -> cached clone with open PRs; local path -> used as is.

    `fetch` is only part of the cache key: the Plan view raises it to fetch from GitHub again.
    """
    if github.parse_url(text):
        path, prs, warnings = github.prepare(text)
        return str(path), prs, warnings
    if not Path(text).is_dir():
        raise ValueError(f"{text} is neither a GitHub URL nor a local directory")
    return text, [], []


def fetch_every():
    """Seconds between the Plan view's fetches from GitHub. Without GITHUB_TOKEN the API allows 60
    requests an hour; each fetch costs 2 (open PRs, open issues), about 24 an hour for one open tab."""
    return 60 if os.getenv("GITHUB_TOKEN", "").strip() else 300


def open_repo(text):
    """(path, prs, warnings) from load_repo(). When fetching again fails (offline, GitHub down),
    the page keeps what it fetched last time, with a warning, instead of stopping."""
    fetch = st.session_state.get(planning_page.FETCH_KEY, 0)
    last = st.session_state.get("repo_last")                 # (text, fetch, result, when)
    if not (fetch and last and last[0] == text):
        result = load_repo(text, fetch)
    else:
        failed = st.session_state.get("repo_failed")         # (text, fetch, message)
        if not (failed and failed[:2] == (text, fetch)):     # tried once per fetch, not on every rerun
            try:
                result = load_repo(text, fetch)
            except Exception as e:
                failed = (text, fetch, f"Could not fetch from GitHub again ({e}); "
                                       f"showing what was fetched at {last[3]:%H:%M}.")
                st.session_state["repo_failed"] = failed
        if failed and failed[:2] == (text, fetch):
            path, prs, warnings = last[2]
            return path, prs, warnings + [failed[2]]
    if not (last and last[:2] == (text, fetch)):            # a fetch, not a cached rerun: note its time
        st.session_state["repo_last"] = (text, fetch, result, datetime.now())
    return result


@st.cache_data(ttl=120, show_spinner=False)
def load_issues(text):
    """Open issues only, for the Plan view: one request, where load_team() also reads comments."""
    owner_name = github.parse_url(text)
    try:
        return github.open_issues(*owner_name) if owner_name else []
    except Exception:
        return []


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


def md_text(text):
    """Show text from other people literally inside markdown (no links, emphasis or headings)."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", text)


def md_code(text):
    """User-typed text as inline code: shown literally, and an email does not become a mailto link."""
    return f"`{text.replace('`', '')}`"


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
# Two views of the same repository. Not pages in the sidebar (see the settings note below); the
# choice is kept in the URL (?view=Plan), so a link opens the plan directly.
view = st.segmented_control("View", ["Analysis", "Plan"], default="Analysis", required=True, key="view",
                            bind="query-params", label_visibility="collapsed")

available_providers = [p for p, name in KEY_NAMES.items() if os.getenv(name, "").strip()]
if not mock.enabled():
    if not available_providers:
        st.warning(
            "Missing API key: set either `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. "
            "Set the key for the model you want to use in the project root `.env` "
            "(see `.env.example`), then restart Streamlit."
        )

# Emails the user picked as theirs under "Also me" (issue #22). The list is drawn with the results,
# but every part of the page leaves those commits and branches out.
also_me = st.session_state.get("also_me", [])

# Settings stay under the title (not in the sidebar: toggling it lagged after an analysis),
# in an expander that starts open so first-time users see the repository, and can fold it away.
# It starts folded when IMPACTMAP_REPO picks the repository (a demo): the caption below still names it.
with st.expander("Repository and settings", expanded=not os.getenv("IMPACTMAP_REPO")):
    repo_input = st.text_input("GitHub URL or local repository path", value=DEFAULT_REPO)
    try:
        repo, prs, repo_warnings = open_repo(repo_input)
        repo_error = None
    except Exception as e:
        repo_error = e
    if not repo_error:
        col_me, col_base, col_days = st.columns(3)
        # In the URL too (?me=bob): two windows can be two people, e.g. in a demo.
        me = col_me.text_input("Your GitHub login (excluded from warnings)", value=my_login(), key="me",
                               bind="query-params")
        base = col_base.text_input("Base branch", value=os.getenv("IMPACTMAP_BASE") or repo_scan.default_base(repo))
        days = col_days.number_input("Recent-author window (days)", 7, 365, 90)
        # What is in effect now, next to the login: one typed but not applied with Enter shows the old one.
        st.caption(identity.describe(me, also_me, fmt=md_code))
if repo_error:
    st.error(f"Could not open repository: {repo_error}. Change it under \"Repository and settings\".")
    st.stop()
st.caption(f"`{repo_input}` · {len(prs)} open PRs loaded as in-flight work" if prs else
           f"`{repo_input}` · local path: run `git fetch` there first so teammates' branches are up to date.")


@st.cache_data(ttl=600, show_spinner=False)
def recent_people(repo_path, days, heads):
    """(name, email) of everyone with a recent commit, most commits first; `heads` is the cache key."""
    counts = Counter()
    for per_file in repo_scan.recent_authors(repo_path, days).values():
        counts.update(per_file)
    return [author for author, _ in counts.most_common()]


def also_me_picker(branches):
    """Emails the user marks as their own. Commits by their login's name or noreply email need none."""
    heads = repo_scan.git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    people = recent_people(repo, int(days), heads) + [(b.author, b.email) for b in branches]
    options = identity.suggestions(people, me)
    label = {email: f"{name} <{email}>" + (" · maybe you" if maybe else "") for name, email, maybe in options}
    picked = [e for e in st.session_state.get("also_me", []) if e not in label]   # typed in, not in git
    # What is in effect now: a login typed but not applied with Enter still shows the old one here.
    st.caption(identity.describe(me, also_me, hint=False, fmt=md_code))
    # Streamlit drops a widget's state on a run where it is not drawn (after Clear), so the picks live
    # in "also_me", which no widget owns, and the widget starts from them each time it is drawn again.
    if "also_me_widget" not in st.session_state:
        st.session_state["also_me_widget"] = list(also_me)
    st.multiselect("Also me: hide these commit emails from the warnings", list(label) + picked,
                   key="also_me_widget",
                   on_change=lambda: st.session_state.update(also_me=st.session_state["also_me_widget"]),
                   format_func=lambda e: label.get(e, e), accept_new_options=True,
                   select_all=False,    # "select all" would hide every teammate
                   placeholder="Pick or type an email",
                   help="Git commits record a name and an email, not a GitHub login. Commits whose author "
                        "name is your login, or that use your GitHub noreply email, are hidden already; "
                        "pick your other emails here. Nothing is sent anywhere.")


if view == "Plan":
    for w in repo_warnings:          # e.g. GitHub's rate limit: open PRs are missing from the plan
        st.warning(w)
    planning_page.show(repo, base, prs, me, issues=load_issues(repo_input),
                       also_me=also_me, also_me_picker=also_me_picker,
                       fetch_every=fetch_every() if github.parse_url(repo_input) else 0)
    st.stop()

ISSUE_TEXT_LIMIT = 4000   # characters of an issue sent to the AI
MAX_ISSUE_HINTS = 6



@st.cache_data(ttl=600, show_spinner="Reading branches...")
def load_branches(repo_path, base, heads):
    """Unmerged branches, their commits and the commits shown on the board.

    `heads` (every ref and the commit it points to) is only the cache key: the git history is
    read again when a branch moves, not on every rerun or card click.
    """
    branches = repo_scan.in_flight_branches(repo_path, base)
    history = {b.name: repo_scan.branch_commits(repo_path, base, b.name) for b in branches}
    main_commits = repo_scan.recent_commits(repo_path, base, diagram.MAIN_COMMITS)
    shown = main_commits + [sha for _, commits in history.values() for sha in commits[-diagram.MAX_DOTS:]]
    return branches, history, main_commits, repo_scan.commit_info(repo_path, shown)


# Everyone's in-flight work, read before the form so "#12" can be looked up.
issues, claims, team_warnings = load_team(repo_input)
try:
    heads = repo_scan.git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    branches, history, main_commits, commit_info = load_branches(repo, base, heads)
    cards = diagram.cards(repo, base, prs, issues, claims, branches, history)
except RuntimeError as e:
    st.error(f"Could not read the git history: {e}")
    st.stop()


@st.cache_data(ttl=600, show_spinner="Finding files that import yours...")
def importers_of(repo_path, files):
    return repo_scan.importers(repo_path, list(files))


def short(text, n):
    return text if len(text) <= n else text[:n - 1] + "…"


def my_issue_card(number):
    """My card for issue `number` that already lists files (my branch, PR or claim)."""
    return next((c for c in cards if number and c.issue == number and c.files
                 and diagram.owned_by(c, me, also_me)), None)


def others_on(number):
    """Other people's cards for issue `number`: their branch, PR, claim or assignment."""
    return [c for c in cards if number and c.issue == number and not diagram.owned_by(c, me, also_me)]


# One box for both kinds of intention. A form so that Cmd/Ctrl+Enter runs the analysis; outside a
# form it only applies the text and the button is not clicked.
with st.form("describe", border=False):
    description = st.text_area("What do you want to do?",
                               placeholder='e.g. "Add password reset by email to the login page", '
                                           'or "I\'m working on #12"')
    if issues:
        lines = [f"- #{i['number']} {md_text(short(i['title'], 80))}" for i in issues[:MAX_ISSUE_HINTS]]
        if len(issues) > MAX_ISSUE_HINTS:
            lines.append(f"- … and {len(issues) - MAX_ISSUE_HINTS} more")
        st.caption("Open issues:\n" + "\n".join(lines))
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
    text = description.strip()
    issue, unknown = intention.referenced_issue(text, issues)
    if unknown and not issue:
        st.warning(", ".join(f"#{n}" for n in unknown) + " is not an open issue here; "
                   "treating your text as a description of the change.")
    saved = {"repo": repo_input, "text": text, "issue": issue["number"] if issue else 0,
             "report": None, "warnings": list(repo_warnings)}
    # An issue whose branch or claim already lists its files needs no AI: mine, or someone else's
    # (then I would edit the same files). Those are resolved below on every run, so they stay
    # current. Otherwise the AI predicts the files.
    if not my_issue_card(saved["issue"]) and not any(c.files for c in others_on(saved["issue"])):
        provider, model = resolve_model(provider)
        if not mock.enabled() and not os.getenv(KEY_NAMES[provider], "").strip():
            st.error(f"Missing API key: {KEY_NAMES[provider]}. "
                     "Set it in the project root .env, then restart Streamlit.")
            st.stop()
        ai_text = f"{issue['title']}\n\n{issue['body']}\n\n{text}"[:ISSUE_TEXT_LIMIT] if issue else text
        try:
            with st.spinner("Asking the AI which files this will touch..."):
                saved["report"] = analyze(repo, ai_text, me=me, base=base, days=int(days), prs=prs,
                                          provider=provider, model=model)
        except (OffTopic, ValueError, RuntimeError) as e:
            st.error(str(e))
            st.stop()
    st.session_state["intention"] = saved

# My intention (kept in this browser session only, never posted) and what collides with it.
intent = st.session_state.get("intention")
if intent and intent["repo"] != repo_input:
    intent = None
mine, my_files, my_importers, hits, report = None, [], [], {}, None
if intent:
    # The analysis is kept as is; who "me" is applies on every run, so changing it needs no new AI call.
    report = for_user(intent["report"], me, also_me) if intent["report"] else None
    existing = my_issue_card(intent["issue"])
    if existing:                     # my branch or claim for "#12": that card is me
        mine, my_files = existing, existing.files
        my_importers = importers_of(repo, tuple(my_files))
    else:
        if report:
            my_files = [r.path for r in report.rows if r.kind == "predicted"]
            # Only files that import mine are indirect collisions; "worth checking" files are ones
            # the AI read and expects to stay unchanged.
            my_importers = [r.path for r in report.rows if r.kind == "imports a predicted file"]
        else:                        # someone else's branch or claim for "#12" lists the files
            my_files = sorted({f for c in others_on(intent["issue"]) for f in c.files})
            my_importers = importers_of(repo, tuple(my_files))
        # My own assignment without files is replaced by my card; other people's work stays.
        cards = [c for c in cards if not (intent["issue"] and c.issue == intent["issue"]
                                          and diagram.owned_by(c, me, also_me))]
        title = next((i["title"] for i in issues if i["number"] == intent["issue"]), intent["text"])
        mine = diagram.Card(id="draft", kind="draft", title=title.strip().splitlines()[0] if title.strip() else "you",
                            author=me or "you", files=my_files, issue=intent["issue"])
        cards.append(mine)
    hits = diagram.collisions(cards, mine.id, my_files, my_importers, issue=intent["issue"], me=me,
                              emails=also_me)

st.subheader("Who is working on what")
for w in team_warnings:
    st.warning(w)
elements, height = diagram.elements(main_commits, cards, commit_info, mine=mine.id if mine else None, hits=hits)
selection = team_diagram(key="team_diagram",
                         data={"elements": elements, "height": height, "scope": repo_input,
                               "selected": st.session_state.get("team_diagram", {}).get("selected")},
                         default={"selected": None}, on_selected_change=lambda: None)
if mine:
    st.caption("Your intention is on the top row. Red = edits the same files as you; amber = edits files "
               "that import yours; everything else is dimmed. Hover for details, click a card to see it "
               "below, double-click to open it on GitHub. Drag to move, scroll to zoom.")
else:
    st.caption("Blue = open PR, teal = branch, purple dashed = claimed issue not started, grey dashed = "
               "assigned issue. Describe what you want to do above to see whose work you would collide "
               "with. Drag to move, scroll to zoom, hover for details.")


def overlap_labels(files, skip_issue):
    """[(label, author, shared files)] for the claim comment: other work touching `files`."""
    found = []
    for c in cards:
        shared = sorted(set(files) & set(c.files))
        if c.kind != "draft" and c.issue != skip_issue and shared:
            found.append((diagram.work_label(c), c.author, shared))
    return found


@st.dialog("Claim issue", width="large")
def claim_dialog(issue, files_guess, comment_id=0):
    n = issue["number"]
    st.markdown(f"**[#{n}]({issue['url']})**")
    st.text(issue["title"])
    if not me:
        st.error("Fill in your GitHub login above (or set GITHUB_TOKEN in .env) first.")
        return
    files_key = f"claim_files:{repo_input}:{n}"
    if files_key not in st.session_state:
        st.session_state[files_key] = "\n".join(files_guess)
    listed = st.text_area("Files you expect to touch, one per line. Check and edit the guess.",
                          key=files_key, height=180)
    files = [line.strip() for line in listed.splitlines() if line.strip()]
    overlaps = overlap_labels(files, n)
    for label, author, shared in overlaps:
        st.warning(f"{label} ({author}) also edits " + ", ".join(f"`{f}`" for f in shared))
    body = claim_comments.build(me, files, overlaps)
    if comment_id:
        st.caption(f"Saving replaces your claim comment on #{n} (public) with this:")
    else:
        st.caption(f"Posting adds this comment to #{n} (public) and assigns {me}:")
    st.code(body, language="markdown")
    label = "Update comment" if comment_id else "Post comment and assign me"
    if st.button(label, type="primary", disabled=not files):
        try:
            url, warnings = github.save_claim(*github.parse_url(repo_input), n, body,
                                              comment_id=comment_id, login=me)
        except github.WriteError as e:
            st.error(str(e))
            return
        load_team.clear()
        del st.session_state[files_key]
        st.session_state["claim_posted"] = (n, url, warnings)
        st.rerun()


def planned_files_source():
    """Where my files came from, for the Plan view's caption "N files ..."."""
    if report:
        return (f"predicted on the Analysis view by {report.source}"
                + (f", {report.provider} {report.model}" if report.provider else ""))
    if mine.kind != "draft":
        return "from your branch" if mine.commits else f"from your claim on #{mine.issue}"
    return f"from other people's work on #{mine.issue}"


def plan_on_plan_view(title, files, issue, source):
    """Switch to the Plan view with this task in its form (runs before the page is drawn again)."""
    planning_page.prefill(title, files, issue, source)
    st.session_state["view"] = "Plan"


def show_intention():
    st.divider()
    st.subheader("Your intention")
    st.text(intent["text"])
    also_me_picker(branches)
    if report:
        for w in intent["warnings"] + report.warnings:
            st.warning(w)
        label = {"ai": f"AI ({report.provider} · {report.model})", "mock": "MOCK data (AI not called)"}.get(
            report.source, "keyword matching (not AI)")
        st.info(f"Predicted files come from **{label}**. They are guesses: check them before acting.")
    elif mine.kind != "draft":
        where = "your branch" if mine.commits else f"the claim comment on #{mine.issue}"
        st.caption(f"Files from {where}.")
    elif my_files:
        st.caption(f"Files from other people's work on #{mine.issue} (no AI call).")
    by_id = {c.id: c for c in cards}
    # Someone else on my issue first, then same files, then files that import mine.
    ordered = sorted(hits.items(), key=lambda kv: (not (mine.issue and by_id[kv[0]].issue == mine.issue),
                                                   kv[1][0] != "direct"))
    for card_id, (level, shared) in ordered:
        other = by_id[card_id]
        if mine.issue and other.issue == mine.issue:
            where = f"branch `{other.branch}`" if other.branch else diagram.STATUS[other.kind]
            st.error(f"🔴 #{mine.issue} is already taken by {other.author} ({where}). "
                     "Talk to them before you start.")
        elif level == "direct":
            st.error(f"🔴 {diagram.work_label(other)} ({other.author}) {diagram.hit_text(level, shared)}. "
                     "Talk to them before you start.")
        else:
            st.warning(f"🟠 {diagram.work_label(other)} ({other.author}) {diagram.hit_text(level, shared)}. "
                       "Your change may break their code.")
    if report and report.empty:
        st.error("**No affected files found.** The analysis did not pick any file, so there is "
                 "nothing to compare with other people's work. Next steps:\n\n"
                 + "\n".join(f"- {step}" for step in next_steps(report)))
    elif not hits:
        st.success("Nobody else is working on these files or on files that import them.")
    if report and not report.empty:
        st.html(affected_table(report.rows), unsafe_allow_javascript=True)
    else:
        st.markdown("\n".join(f"- `{f}`" for f in my_files))

    issue = next((i for i in issues if i["number"] == intent["issue"]), None)
    claim_col, plan_col, clear_col = st.columns(3, width=540)
    if my_files:
        plan_col.button("Plan this task", on_click=plan_on_plan_view,
                        args=(mine.title, my_files, intent["issue"], planned_files_source()),
                        help="Opens the Plan view with this task and its files filled in, to pick dates "
                             "and add it to the plan. Nothing is saved yet.")
    # Claiming is offered only while nobody else has the issue and I have not started a branch;
    # my existing claim comment is edited in place, never posted twice.
    if issue and not others_on(issue["number"]) and mine.kind in ("draft", "planned") \
            and github.parse_url(repo_input):
        n = issue["number"]
        if mine.kind == "planned":
            if claim_col.button(f"Update claim #{n}"):
                claim_dialog(issue, my_files, comment_id=claims[n].comment_id)
        elif claim_col.button(f"Claim #{n}", type="primary"):
            claim_dialog(issue, my_files)
    if clear_col.button("Clear"):
        del st.session_state["intention"]
        st.rerun()


def show_card(card):
    st.divider()
    # Titles come from other people's PRs and issues: shown as plain text, not markdown.
    st.text(f"{diagram.work_label(card)}  {card.title}")
    if card.url.startswith("https://github.com/"):
        st.markdown(f"[Open on GitHub ↗]({card.url})")
    st.caption(f"{card.author} · {diagram.STATUS[card.kind]}"
               + (f" · issue #{card.issue}" if card.issue else "")
               + (f" · claimed {card.since[:10]}" if card.since else ""))
    if card.id in hits:
        text = diagram.hit_text(*hits[card.id])
        st.warning(text[0].upper() + text[1:])
    if card.files:
        st.markdown("\n".join(f"- `{f}`" for f in card.files))
    elif card.kind == "unknown":
        st.info("Assigned, but nobody has listed the files yet: no claim comment and no commits.")


posted = st.session_state.pop("claim_posted", None)
if posted:
    st.success(f"Claimed #{posted[0]}: {posted[1]}")
    for w in posted[2]:
        st.warning(w)

if intent and mine:
    show_intention()
# The clicked card, if it is not my own.
clicked = next((c for c in cards if c.id == selection.selected), None)
if clicked is not None and clicked is not mine:
    show_card(clicked)

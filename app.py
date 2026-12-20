"""Streamlit UI: describe a planned change, see which files and teammates it affects."""
import hashlib
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path, PurePosixPath

import streamlit as st
from dotenv import load_dotenv

import os

from impactmap import claims as claim_comments, diagram, github, identity, intention, layout, plan, repo_scan, mock
from impactmap import live, plan_sync, timeline
from impactmap.timeline_board import timeline_board
from impactmap.analyze import analyze, for_user, next_steps
from impactmap.next_steps import build_facts, mark_code, rule_summary, summarize
from impactmap.predictor import OffTopic, resolve_model, KEY_NAMES
from impactmap.model_picker import model_picker
from impactmap.team_diagram import team_diagram
from impactmap.token_store import STORAGE_KEY, token_store
from impactmap import planning_page

load_dotenv(Path(__file__).resolve().parent / ".env")

# IMPACTMAP_REPO fills in the start page's box (a demo); IMPACTMAP_BASE picks the base branch.
DEMO_REPO = os.getenv("IMPACTMAP_REPO", "")
# IMPACTMAP_GITHUB_ONLY=1 on a shared server: only GitHub URLs open. A folder path would open a clone
# on the server without asking GitHub, e.g. a private repository another visitor opened with a token.
# There GITHUB_TOKEN from .env is never used either (github.token()): visitors bring their own.
GITHUB_ONLY = github.shared_server()
EXAMPLE_REPO = "https://github.com/fastapi/full-stack-fastapi-template"


def token_key(token):
    """What the caches below are keyed by instead of the token: a hash, so the token itself is never a key.

    The caches are shared by every browser session; keying them by token keeps one person's
    private repository or login from being served to another.
    """
    return hashlib.sha256(token.encode()).hexdigest()[:16] if token else ""


@st.cache_data(ttl=600, max_entries=4, show_spinner="Cloning / updating repository and fetching open PRs...")
def load_repo(text, token_id, fetch=0):
    """GitHub URL -> cached clone with open PRs; local path -> used as is. `token_id`: token_key().

    `fetch` is only part of the cache key: the Plan view raises it to fetch from GitHub again.
    """
    if github.parse_url(text):
        path, prs, warnings = github.prepare(text)
        return str(path), prs, warnings
    if GITHUB_ONLY:
        raise ValueError(f"{text} is not a GitHub URL like https://github.com/owner/repo")
    if not Path(text).is_dir():
        raise ValueError(f"{text} is neither a GitHub URL nor a local directory")
    return text, [], []


def fetch_every():
    """Seconds between the Plan view's fetches from GitHub. Without a token the API allows 60
    requests an hour; each fetch costs 2 (open PRs, open issues), about 24 an hour for one open tab."""
    return 60 if github.token() else 300


def open_repo(text, token_id):
    """(path, prs, warnings) from load_repo(). When fetching again fails (offline, GitHub down),
    the page keeps what it fetched last time, with a warning, instead of stopping."""
    fetch = st.session_state.get(planning_page.FETCH_KEY, 0)
    last = st.session_state.get("repo_last")                 # (text, fetch, result, when)
    if not (fetch and last and last[0] == text):
        result = load_repo(text, token_id, fetch)
    else:
        failed = st.session_state.get("repo_failed")         # (text, fetch, message)
        if not (failed and failed[:2] == (text, fetch)):     # tried once per fetch, not on every rerun
            try:
                result = load_repo(text, token_id, fetch)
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
def load_issues(text, token_id, fetch=0):
    """Open issues only, for the Plan view: one request, where load_team() also reads comments.
    `token_id`: token_key()."""
    owner_name = github.parse_url(text)
    try:
        return github.open_issues(*owner_name) if owner_name else []
    except Exception:
        return []


@st.cache_data(ttl=120, show_spinner="Reading issues and claims from GitHub...")
def load_team(text, token_id, fetch=0):
    """(open issues, {issue: Claim}, warnings); empty for a local path. `token_id`: token_key();
    `fetch` (live.FETCH_KEY) is only part of the cache key: read again when the page fetches."""
    owner_name = github.parse_url(text)
    if not owner_name:
        return [], {}, []
    try:
        issues = github.open_issues(*owner_name)
        claims, warnings = github.issue_claims(*owner_name, issues)
    except Exception as e:
        return [], {}, [f"Could not read issues from GitHub ({e}); the diagram shows branches only. "
                        "A GitHub token avoids rate limits."]
    return issues, claims, warnings


def md_text(text):
    """Show text from other people literally inside markdown (no links, emphasis or headings)."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", text)


def md_code(text):
    """User-typed text as inline code: shown literally, and an email does not become a mailto link."""
    return f"`{text.replace('`', '')}`"


@st.cache_data(ttl=3600, show_spinner=False)
def my_login(token_id):
    """The token's GitHub login. `token_id`: token_key(), so each token has its own answer."""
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
st.html(layout.CSS)


def browser_token_store():
    """The token remembered in this browser (token_store.js), when the user ticked Remember.

    On the start page (every visit begins there) the browser is asked for it once; it arrives a
    moment later, while the page is still being filled in, and becomes this session's token unless
    one was typed. Next queues ("save", token) or ("forget", "") in `token_store_todo`, done on the
    run after. `saved_token` is what the browser holds ("" for nothing), absent until it answered.
    The component is only on the page for those runs: nothing else needs it.
    """
    todo = st.session_state.pop("token_store_todo", None)
    if todo:
        action, value = todo
        st.session_state["saved_token"] = value
    elif "saved_token" not in st.session_state and not st.session_state.get("repo"):
        action, value = "load", ""
    else:
        return
    with st.container(key="im_token_store"):            # hidden by layout.CSS: it draws nothing
        result = token_store(key="token_store", data={"key": STORAGE_KEY, "action": action, "value": value},
                             on_loaded_change=lambda: None)
    if action == "load" and result.loaded is not None:
        st.session_state["saved_token"] = result.loaded
        if result.loaded and not st.session_state.get("gh_token"):
            st.session_state["gh_token"] = result.loaded


browser_token_store()

def use_session_token():
    """Use the token typed on the start page for GitHub calls in this run; without one, GITHUB_TOKEN
    from .env. It belongs to this browser session only (never the URL or a file).

    Called at the start of every run, and first in every dialog: a button inside a dialog reruns
    only the dialog, in a context where the token set by the last full run is gone.
    """
    github.use_token(st.session_state.get("gh_token"))


use_session_token()
token_id = token_key(github.token())

# The repository chosen on the start page in this session. Every visit starts there, even with
# ?repo=... in the URL or IMPACTMAP_REPO set: those only fill in the box. HOME sets it back to "".
repo_input = st.session_state.setdefault("repo", "")


def go_home():
    """Back to the start page: forget the repository and everything about it, but keep the token."""
    keep = {k: st.session_state[k] for k in ("gh_token", "saved_token") if k in st.session_state}
    st.session_state.clear()
    st.session_state.update(keep, repo="")
    # Only ?repo=: the view and login parameters belong to their widgets, which may not be cleared.
    st.query_params.pop("repo", None)


# Top bar, fixed at the top (layout.CSS): the name; once a repository is open, its three views
# (kept in the URL, ?view=Plan, so a link opens one directly); HOME and the repository on GitHub.
# "Analyze" is the earlier page with the git graph; Add Task on the timeline does the same analysis.
view = None
with st.container(key="im_header"):
    brand, tabs, links = st.columns([1.3, 3, 1.3], vertical_alignment="center")
    brand.html(layout.BRAND)
    if repo_input:
        with tabs:
            # No format_func: ?view= is matched against the shown label. Icons come from layout.CSS.
            view = st.segmented_control("View", ["Timeline", "Plan", "Analyze"], default="Timeline",
                                        required=True, key="view", bind="query-params",
                                        label_visibility="collapsed")
    with links.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
        st.button("HOME", key="nav_home", on_click=go_home)
        if github.parse_url(repo_input):
            # width="content": a container stretches by default, which left the link short of the edge.
            with st.container(key="nav_github", width="content"):
                st.link_button("GitHub", "https://github.com/%s/%s" % github.parse_url(repo_input))


# The loading screen (UI_ref L3) covers the page while a repository is first read, and goes once
# the first view is fully drawn, so it appears all at once instead of piece by piece. Later reruns
# redraw the page in place, without it. The slot sits right below the top bar, the same place on the
# start page and after it, so the screen stays up without a flicker when Next reruns the page.
loading_slot = st.empty()
_loading = {}


def loading(step):
    """Show the loading screen with `step`, the git command or GitHub request running now."""
    if repo_input and st.session_state.get("loaded") == repo_input:
        return
    if "step" not in _loading:
        with loading_slot.container(key="im_loading"):
            st.html(layout.LOADING)
            _loading["step"] = st.empty()
    _loading["step"].html(f'<div class="im-load-step">{escape(step)}</div>')


def done_loading():
    """Take the loading screen away: the page under it is drawn (or an error is about to be)."""
    loading_slot.empty()
    _loading.clear()
    if repo_input:
        st.session_state["loaded"] = repo_input


def saved_token():
    """The token this browser remembers, "" for none (or not answered yet)."""
    return st.session_state.get("saved_token", "")


def token_placeholder():
    """What the empty token box says will be used."""
    current = st.session_state.get("gh_token", "")
    if current and current == saved_token():
        return "Using the token saved in this browser"
    if current:
        return "Using the token you entered before"
    if os.getenv("GITHUB_TOKEN", "").strip() and not GITHUB_ONLY:
        return "Using GITHUB_TOKEN from .env"
    return "github_pat_…"


def start_page():
    """The first screen: a repository and, optionally, a token. Nothing else is asked yet."""
    _, middle, _ = st.columns([1, 2.6, 1])
    with middle:
        st.html(layout.HERO)
        # A form, so Enter in either box is the same as Next.
        with st.form("start", border=False):
            url = st.text_input("GitHub repository URL", value=st.query_params.get("repo") or DEMO_REPO,
                                placeholder="https://github.com/owner/repo",
                                help=None if GITHUB_ONLY else "Or the path of a local clone; run `git fetch` there first.")
            typed = st.text_input("GitHub token", type="password", placeholder=token_placeholder())
            # Ticked when the browser already holds a token: unticking it and pressing Next forgets it.
            remember = st.checkbox("Remember this token in this browser", value=bool(saved_token()))
            go = st.form_submit_button("Next", type="primary", icon=":material/arrow_forward:")
        st.caption(f"No repository at hand? Try `{EXAMPLE_REPO}`.")
    if not go:
        return
    text = url.strip()
    if not text:
        middle.error("Enter a GitHub repository URL.")
        return
    saved, current = saved_token(), st.session_state.get("gh_token", "")
    # A typed token wins; else this session's, unless it is the saved one and Remember was unticked.
    token = typed.strip() or (current if remember or current != saved else "")
    github.use_token(token)          # try it now; it is kept only if the repository opens
    owner_name = github.parse_url(text)
    loading(f"git clone https://github.com/{owner_name[0]}/{owner_name[1]}.git" if owner_name
            else f"git -C {text} for-each-ref")
    try:
        load_repo(text, token_key(github.token()))
    except Exception as e:
        done_loading()
        hint = ""
        if github.parse_url(text):
            hint = (" GitHub refused the token: check that it is valid and can read this repository."
                    if github.token() else " If the repository is private, add a token.")
        if token and token == saved and not github.current_login():
            # The saved token no longer works (expired or revoked): forget it in the browser too.
            st.session_state.update(gh_token="", token_store_todo=("forget", ""))
            browser_token_store()    # now: no rerun follows this error to do it
            hint = " The token saved in this browser no longer works, so it was forgotten: enter a new one."
        middle.error(f"Could not open the repository: {e}.{hint}")
        return
    if remember and token and token != saved:
        st.session_state["token_store_todo"] = ("save", token)
    elif not remember and saved:
        st.session_state["token_store_todo"] = ("forget", "")
    st.session_state.update(gh_token=token, repo=text)
    st.query_params["repo"] = text
    st.rerun()


if not repo_input:
    start_page()
    st.stop()

loading("git fetch origin '+refs/pull/*/head'" if github.parse_url(repo_input)
        else f"git -C {repo_input} for-each-ref")
try:
    repo, prs, repo_warnings = open_repo(repo_input, token_id)
except Exception as e:
    done_loading()
    st.error(f"Could not open the repository `{repo_input}`: {e}. Press HOME to choose another one.")
    st.stop()

# Emails the user picked as theirs under "Also me" (issue #22). The list is drawn with the results,
# but every part of the page leaves those commits and branches out.
also_me = st.session_state.get("also_me", [])

# The second bar: the repository, and (filled in below) what the timeline shows.
repo_col, legend_col, add_col = st.columns([2.4, 4, 2.6], vertical_alignment="center")
repo_slot, legend_slot = repo_col.empty(), legend_col.empty()
# Only the last part of the URL or path: the repository's name. The full text is in the hover tip.
repo_name = (github.parse_url(repo_input)[1] if github.parse_url(repo_input)
             else Path(repo_input).name or repo_input)
repo_slot.html(f'<div class="im-repo" title="{escape(repo_input)}">{escape(repo_name)}</div>')
# No settings on the page: who I am is the token's login (none without a token), the base branch is
# IMPACTMAP_BASE or the repository's default, and recent authors are those of the last RECENT_DAYS.
RECENT_DAYS = 90
me = my_login(token_id)
base = os.getenv("IMPACTMAP_BASE") or repo_scan.default_base(repo)
days = RECENT_DAYS


def open_dialog(name):
    """Keep dialog `name` open over the following reruns, until it closes itself or is dismissed.

    Calling a dialog only on the run its button was clicked is not enough: typing in it reruns
    the whole page in tests (in the browser, only the dialog), and then it would be gone.
    """
    st.session_state["dialog"] = name


def close_dialog():
    st.session_state.pop("dialog", None)


# Add Task opens its dialog further down, once the team's work is loaded.
if view == "Timeline":
    with add_col.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", wrap=False):
        # Plain HTML buttons: they move the chart in the browser (timeline_board.js) without a rerun.
        st.html(timeline.NAV, width="content")
        st.button("Add Task", icon=":material/add:", type="primary", key="add_task_button",
                  on_click=open_dialog, args=("add_task",))
if not github.parse_url(repo_input):
    st.caption("Local path: run `git fetch` there first so teammates' branches are up to date. "
               "Issues are not shown for a local path.")

available_providers = [p for p, name in KEY_NAMES.items() if os.getenv(name, "").strip()]
if view != "Timeline" and not mock.enabled() and not available_providers:
    st.warning(
        "Missing API key: set either `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. "
        "Set the key for the model you want to use in the project root `.env` "
        "(see `.env.example`), then restart Streamlit."
    )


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


@st.cache_data(ttl=120, show_spinner="Syncing PLAN.md with GitHub issues...")
def synced_plan(text, repo_path, base, token_id, fetch, today, facts, _issues, _claims):
    """plan_sync.Result: PLAN.md on the plan branch, brought in step with the open issues. Only in
    memory: opening a repository never writes to it; with_sync() saves the sync with the next Save
    to plan or Claim. A local path is only read. Every argument but `_issues` and `_claims` is the
    cache key; `facts` is what the sync reads from those two."""
    owner_name = github.parse_url(text)
    if not owner_name:
        loaded = plan.read_text(repo_path, base)
        return plan_sync.Result(loaded if loaded is not None else "")
    return plan_sync.sync_github(repo_path, base, owner_name, _issues, _claims, today, write=False)


def current_plan(issues, claims):
    """PLAN.md synced with `issues` and `claims` (plan_sync.Result), read again on every fetch."""
    claimed = {n: (c.user, c.updated_at) for n, c in claims.items()}
    facts = tuple((i["number"], i["title"], tuple(i["assignees"]), i.get("due", ""), claimed.get(i["number"]))
                  for i in issues)
    local = "" if github.parse_url(repo_input) else repo_scan.git(repo, "for-each-ref", "--format=%(objectname)",
                                                                 f"refs/heads/{plan.PLAN_BRANCH}")
    return synced_plan(repo_input, repo, base, token_id, (st.session_state.get(live.FETCH_KEY, 0), local),
                       date.today(), facts, issues, claims)


def with_sync(edit, claims_now=None):
    """`edit` after the issues sync, on a GitHub repository: what the user saves (Save to plan,
    Claim) also saves the sync, which opening the page only does in memory. `claims_now`: the
    claims with one just posted, which load_team() has not read yet."""
    owner_name = github.parse_url(repo_input)
    if not owner_name:
        return edit
    return plan_sync.then(plan_sync.sync_edit(owner_name, issues, claims if claims_now is None else claims_now,
                                              date.today()), edit)


def plan_saved():
    """After this page committed to PLAN.md: read it again on the next run."""
    synced_plan.clear()


def save_plan_tasks(tasks):
    """The Plan view's Save: commit `tasks` to PLAN.md on GitHub's plan branch; returns their ids."""
    result = plan_sync.commit(repo, base, with_sync(lambda text: plan_sync.add_tasks(text, tasks)),
                              github.parse_url(repo_input), author=me or "impactmap")
    if result.unsaved:
        raise RuntimeError(" ".join(result.warnings) or "nothing was saved.")
    plan_saved()
    return [c.removeprefix("add ") for c in result.saved if c.startswith("add ")]


def plan_poll():
    """live.watch()'s `poll`: GitHub's branches (`git ls-remote`, no API request, so also without a
    token); None for a local path, whose refs watch() reads itself."""
    owner_name = github.parse_url(repo_input)
    if not owner_name:
        return None
    return lambda: github.remote_heads(repo, *owner_name)


if view == "Plan":
    for w in repo_warnings:          # e.g. GitHub's rate limit: open PRs are missing from the plan
        st.warning(w)
    loading("git show impactmap/plan:PLAN.md")
    plan_issues = load_issues(repo_input, token_id, st.session_state.get(live.FETCH_KEY, 0))
    # The issue list only (no claim comments): two requests a fetch. Claims reach PLAN.md from the Timeline.
    synced = current_plan(plan_issues, {})
    for w in synced.warnings:
        st.warning(w)
    planning_page.show(repo, base, prs, me, issues=plan_issues,
                       also_me=also_me, also_me_picker=also_me_picker,
                       fetch_every=fetch_every() if github.parse_url(repo_input) else 0,
                       plan_text=synced.text if github.parse_url(repo_input) else None,
                       save=save_plan_tasks if github.parse_url(repo_input) else None, poll=plan_poll())
    done_loading()
    st.stop()

ISSUE_TEXT_LIMIT = 4000   # characters of an issue sent to the AI
MAX_ISSUE_HINTS = 6
MAX_ISSUE_CHOICES = 8     # issues listed in Add Task; the search box finds the others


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
if github.parse_url(repo_input):
    loading("GET /repos/%s/%s/issues?state=open" % github.parse_url(repo_input))
issues, claims, team_warnings = load_team(repo_input, token_id, st.session_state.get(live.FETCH_KEY, 0))
loading(f"git log {base}..refs/remotes/origin/*")
try:
    heads = repo_scan.git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    branches, history, main_commits, commit_info = load_branches(repo, base, heads)
    cards = diagram.cards(repo, base, prs, issues, claims, branches, history)
except RuntimeError as e:
    done_loading()
    st.error(f"Could not read the git history: {e}")
    st.stop()


# PLAN.md on the plan branch, in step with the issues: its dates end bars on the timeline.
synced = current_plan(issues, claims)
plan_tasks = synced.tasks


@st.cache_data(ttl=600, show_spinner="Reading finished work...")
def finished_work(text, repo_path, base, since, token_id, heads):
    """(items, warnings): work finished since `since`, for timeline.past_bars().

    A GitHub URL asks GitHub (squash merges and closed issues included); a local path, or GitHub
    failing, reads merge commits from git. `token_id` and `heads` are only cache keys.
    """
    owner_name = github.parse_url(text)
    if owner_name:
        try:
            return github.closed_work(*owner_name, since), []
        except Exception as e:
            warning = (f"Could not read closed PRs and issues from GitHub ({e}); finished work on the "
                       "timeline comes from merge commits only. A GitHub token avoids rate limits.")
    else:
        warning = None
    try:
        return repo_scan.merged_work(repo_path, base, since), [warning] if warning else []
    except RuntimeError as e:
        return [], [w for w in (warning, f"Could not read merged branches from git ({e}).") if w]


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


class AnalysisError(Exception):
    """The intention could not be analyzed; the message says why."""


def default_provider():
    """(provider used when none is picked, warning or None): AI_PROVIDER, else one with a key."""
    warning = None
    try:
        provider, _ = resolve_model()
    except ValueError:
        provider = "openai"
        warning = "Invalid AI_PROVIDER configuration. Use openai or claude; defaulting to OpenAI."
    if not mock.enabled() and available_providers and provider not in available_providers:
        provider = available_providers[0]
    return provider, warning


def analyze_intention(text, issue, provider):
    """My intention as kept in the session: `text`, the open `issue` it names (or None), and the AI's report.

    An issue whose branch or claim already lists its files needs no AI: mine, or someone else's
    (then I would edit the same files). Those are resolved on every run, so they stay current.
    Otherwise the AI predicts the files. Raises AnalysisError.
    """
    saved = {"repo": repo_input, "text": text, "issue": issue["number"] if issue else 0,
             "report": None, "warnings": list(repo_warnings)}
    if my_issue_card(saved["issue"]) or any(c.files for c in others_on(saved["issue"])):
        return saved
    try:
        provider, model = resolve_model(provider)
    except ValueError as e:
        raise AnalysisError(str(e)) from e
    if not mock.enabled() and not os.getenv(KEY_NAMES[provider], "").strip():
        raise AnalysisError(f"Missing API key: {KEY_NAMES[provider]}. "
                            "Set it in the project root .env, then restart Streamlit.")
    ai_text = f"{issue['title']}\n\n{issue['body']}\n\n{text}"[:ISSUE_TEXT_LIMIT] if issue else text
    try:
        with st.spinner("Asking the AI which files this will touch..."):
            saved["report"] = analyze(repo, ai_text, me=me, base=base, days=int(days), prs=prs,
                                      provider=provider, model=model)
    except (OffTopic, ValueError, RuntimeError) as e:
        raise AnalysisError(str(e)) from e
    return saved


if view == "Analyze":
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
        fallback_provider, provider_warning = default_provider()
        if provider_warning:
            st.warning(provider_warning)
        model_labels = {"openai": "OpenAI", "claude": "Claude"}
        selectable_providers = list(KEY_NAMES) if mock.enabled() else available_providers
        selected_provider = st.session_state.get("model_picker", {}).get("provider")
        if selected_provider not in selectable_providers:
            selected_provider = fallback_provider if selectable_providers else None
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
        try:
            st.session_state["intention"] = analyze_intention(text, issue, provider)
        except AnalysisError as e:
            st.error(str(e))
            st.stop()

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
        if intent.get("files") is not None:      # the list as the user edited it (Edit file list)
            my_files = intent["files"]
            my_importers = importers_of(repo, tuple(my_files))
        elif report:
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


def overlap_labels(files, skip_issue):
    """[(label, author, shared files)] for the claim comment: other work touching `files`."""
    found = []
    for c in cards:
        shared = sorted(set(files) & set(c.files))
        if c.kind != "draft" and c.issue != skip_issue and shared:
            found.append((diagram.work_label(c), c.author, shared))
    return found


@st.dialog("Claim issue", width="large", on_dismiss=close_dialog)
def claim_dialog(issue, files_guess, comment_id=0):
    use_session_token()
    n = issue["number"]
    st.markdown(f"**[#{n}]({issue['url']})**")
    st.text(issue["title"])
    if not me:
        st.error("Add a GitHub token on the start page (or set GITHUB_TOKEN in .env) first: "
                 "the claim is posted as the token's account.")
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
    # The days I dragged my task to on the timeline go to PLAN.md with the claim.
    dates = intent.get("dates") if intent and intent["issue"] == n else None
    # A Claim always commits PLAN.md (the first one creates the plan branch): say so before posting.
    if plan_sync.writing_enabled():
        what = (f"your files and {dates[0]:%m/%d} – {dates[1]:%m/%d} as its Start and End" if dates
                else "your files")
        st.caption(f"Also saves #{n} with {what} in {plan.PLAN_FILE} on `{plan.PLAN_BRANCH}`"
                   " (created on the first save).")
    label = "Update comment" if comment_id else "Post comment and assign me"
    if st.button(label, type="primary", disabled=not files):
        try:
            url, warnings = github.save_claim(*github.parse_url(repo_input), n, body,
                                              comment_id=comment_id, login=me)
        except github.WriteError as e:
            st.error(str(e))
            return
        # The claim's section (with its files, for the merge notification) and the days I dragged
        # to reach PLAN.md now, with the rest of the sync.
        posted_claim = claim_comments.Claim(me, files, issue=n, updated_at=datetime.now(timezone.utc).isoformat())
        saved = plan_sync.commit(
            repo, base,
            with_sync((lambda text: plan_sync.set_dates(text, n, issue["title"], me, *dates)) if dates
                      else (lambda text: (text, [])), claims_now={**claims, n: posted_claim}),
            github.parse_url(repo_input), author=me)
        warnings = warnings + saved.warnings
        load_team.clear()
        plan_saved()                 # the claim (and its days) reach PLAN.md on the next run
        del st.session_state[files_key]
        close_dialog()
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


def claimable_issue():
    """(open issue of my intention, comment id of my claim on it or 0), or (None, 0) when it cannot be claimed.

    Claiming is offered only while nobody else has the issue and I have not started a branch;
    my existing claim comment is edited in place, never posted twice.
    """
    issue = next((i for i in issues if intent and i["number"] == intent["issue"]), None)
    if not (issue and mine and not others_on(issue["number"]) and mine.kind in ("draft", "planned")
            and github.parse_url(repo_input)):
        return None, 0
    return issue, claims[issue["number"]].comment_id if mine.kind == "planned" else 0


def source_label():
    """Where my files came from, in a few words."""
    if report:
        return {"ai": f"AI ({report.provider} · {report.model})", "mock": "MOCK data (AI not called)"}.get(
            report.source, "keyword matching (not AI)")
    if mine.kind != "draft":
        return "your branch" if mine.commits else f"the claim comment on #{mine.issue}"
    return f"other people's work on #{mine.issue} (no AI call)" if my_files else "nothing"


def summary_model():
    """(provider, model) that words the next steps, or (None, None) to word them by rules.

    The model that predicted the files if it still has a key, else the one picked or configured.
    Mock mode never calls a model.
    """
    if mock.enabled() or not available_providers:
        return None, None
    if report and report.provider in available_providers:
        return report.provider, report.model
    picked = st.session_state.get("model_picker", {}).get("provider")
    try:
        return resolve_model(picked if picked in available_providers else default_provider()[0])
    except ValueError:
        return None, None


def what_next():
    """The summary of what to do next, written once per set of facts and kept in this session."""
    issue, comment_id = claimable_issue()
    edited = intent.get("files") is not None
    facts = build_facts(mine, my_files, hits, cards,
                        files_from="your edited list" if edited else f"from {source_label()}",
                        claim_issue=issue["number"] if issue else 0, claimed=bool(comment_id))
    empty = next_steps(report) if report and report.empty else ()
    provider, model = summary_model()
    key = hashlib.sha256(json.dumps([facts, provider, model], sort_keys=True).encode()).hexdigest()
    kept = st.session_state.setdefault("next_steps", {})
    if key not in kept:
        if provider:
            with st.spinner("Asking the AI to sum up what to do next..."):
                kept[key] = summarize(facts, provider, model, empty_steps=empty)
        else:
            kept[key] = rule_summary(facts, empty)
    return facts, kept[key]


def next_steps_panel():
    """"What to do next": a headline and numbered steps, right under the analysis result."""
    facts, summary = what_next()
    by_ref = {c["ref"]: c for c in facts["collisions"]}

    paths = set(facts["task"]["files"]) | {f for c in facts["collisions"] for f in c["files"]}
    # Every teammate's branch, not only the colliding ones: the AI may name any of them.
    branch_names = {c.branch for c in cards if c.branch} | {r for r in by_ref if not r.startswith("#")}
    # The text is escaped before tags are found, so compare with escaped names.
    branches = {escape(b) for b in branch_names}
    files = {escape(n) for p in paths for n in (p, PurePosixPath(p).name)}

    def code(m):                     # files, branches and other code each get their own tag
        inner = m.group(1)
        kind = "branch" if inner in branches else "file" if inner in files else "code"
        # im-tok-*: the affected-files table already uses .im-file (display: flex, a line of its own).
        return f'<span class="im-tok im-tok-{kind}">{inner}</span>'

    def words(text):                 # AI or rule text: shown literally, branches, files and `code` as tags
        # Tagged again when shown, so a branch or file the text left bare (or a summary kept from
        # before) is still a tag.
        text, _ = mark_code(text, paths, branch_names)
        return re.sub(r"`([^`]+)`", code, escape(text))

    def who(refs):                   # "ann · in progress   ben · PR open", from git, under the sentence
        people = [f"{escape(by_ref[r]['who'])} · {escape(by_ref[r]['status'])}" for r in refs if r in by_ref]
        return f'<div class="im-step-who">{"<span></span>".join(people)}</div>' if people else ""

    items = "".join(f'<li><div class="im-step-text">{words(s.text)}</div>{who(s.refs)}</li>'
                    for s in summary.steps)
    # Who wrote it is on hover only (vv-chang: the visible line was noise); a fallback still warns below.
    if summary.source == "ai":
        source = f"Written by AI ({summary.provider} · {summary.model}) from git facts."
    else:
        source = "Written by rules from git facts" + (" (MOCK mode: AI not called)." if mock.enabled() else ".")
    level = "empty" if not facts["task"]["files"] else "talk" if any(
        c["relation"] != "imports" for c in facts["collisions"]) else "ok"
    icon = {"talk": "forum", "ok": "check_circle", "empty": "help"}[level]
    st.subheader("What to do next")      # a section heading, like "Who is working on what"
    st.html(f'<div class="im-next im-next-{level}" title="{escape(source)}">'
            f'<div class="im-next-head"><span class="im-next-icon">{icon}</span>'
            f'<span>{words(summary.headline)}</span></div><ol class="im-steps">{items}</ol></div>')
    for w in summary.warnings:
        st.warning(w)


def card_details(card, bar=None):
    """What a card is: its title, link, people, collision with my task, and files.

    `bar`: the card's timeline.Bar, whose title and dates are the ones the timeline shows.
    """
    # Titles come from other people's PRs and issues: shown as plain text, not markdown.
    if bar:
        st.markdown(f"**{md_text(bar.title)}**")
        st.caption(md_text(bar.subtitle) + f" · {bar.start:%m/%d} → "
                   + ("open, no planned end" if bar.ongoing else f"{bar.end:%m/%d}"))
    else:
        st.text(f"{diagram.work_label(card)}  {card.title}")
    if card.url.startswith("https://github.com/"):
        st.markdown(f"[Open on GitHub ↗]({card.url})")
    st.caption(f"{card.author} · {diagram.STATUS[card.kind]}"
               + (f" · issue #{card.issue}" if card.issue else "")
               + (f" · claimed {card.since[:10]}" if card.since else ""))
    if card.id in hits:
        text = diagram.hit_text(*hits[card.id])
        st.warning(text[0].upper() + text[1:])
    # Other teammates' work on this card's files or issue; my task is the warning above.
    others = diagram.overlaps(card, [c for c in cards if c is not mine and c.kind != "draft"])
    if others:
        st.markdown("**Collides with**\n" + "\n".join(
            f"- {md_text(diagram.work_label(o))} ({md_text(o.author)}): "
            + (", ".join(md_code(f) for f in shared) if shared else "same issue")
            for o, shared in others))
    if card.files:
        st.markdown("\n".join(f"- `{f}`" for f in card.files))
    elif card.kind == "unknown":
        st.info("Assigned, but nobody has listed the files yet: no claim comment and no commits.")


@st.dialog("Details", width="medium")
def card_dialog(card, bar):
    use_session_token()
    card_details(card, bar)


@st.dialog("Details", width="medium")
def past_dialog(bar):
    """A merged or closed bar, or a planned task no card shows yet: what it is, when, and who.
    Its files are not read."""
    use_session_token()
    st.markdown(f"**{md_text(bar.title)}**")
    st.caption(md_text(bar.subtitle) + f" · {bar.start:%m/%d} → {bar.end:%m/%d}")
    if bar.url.startswith("https://github.com/"):
        st.markdown(f"[Open on GitHub ↗]({bar.url})")
    if bar.people:
        st.caption(", ".join(bar.people))


@st.dialog("Edit file list", width="large", on_dismiss=close_dialog)
def edit_files_dialog():
    """The files my task will change, as a list I can correct; the timeline compares these."""
    use_session_token()
    st.caption(f"From {source_label()}. One path per line; the timeline compares these with everyone's work.")
    listed = st.text_area("Files", value="\n".join(my_files), height=220, label_visibility="collapsed")
    files = list(dict.fromkeys(line.strip() for line in listed.splitlines() if line.strip()))
    new = [f for f in files if f not in set(repo_scan.list_files(repo, base))]
    if new:
        st.caption("Not in the repository yet (new files): " + ", ".join(md_code(f) for f in new))
    if report and not report.empty:
        with st.expander("Why these files"):
            st.html(affected_table(report.rows), unsafe_allow_javascript=True)
    save_col, reset_col = st.columns(2)
    if save_col.button("Save", type="primary", width="stretch"):
        st.session_state["intention"]["files"] = files
        close_dialog()
        st.rerun()
    if report and reset_col.button("Back to the AI's list", width="stretch"):
        st.session_state["intention"].pop("files", None)
        close_dialog()
        st.rerun()


def opened(created_at, today):
    """'opened today', 'opened 3 days ago'."""
    try:
        age = (today - date.fromisoformat(created_at[:10])).days
    except ValueError:
        return ""
    return "opened today" if age <= 0 else f"opened {age} day{'s' if age > 1 else ''} ago"


@st.dialog("Add Task", width="medium", on_dismiss=close_dialog)
def add_task_dialog():
    """A3: a new feature (described in words) or an open issue nobody has yet, then the analysis."""
    use_session_token()
    st.caption("Tell your team what you're about to change. Impact Map checks it against everyone else's work first.")
    kind = st.segmented_control("Kind", ["New feature", "Claim an issue"], default="New feature",
                                required=True, key="task_kind", label_visibility="collapsed", width="stretch")
    issue, text = None, ""
    if kind == "New feature":
        text = st.text_area("Describe the change", placeholder="e.g. Add password reset by email",
                            key="task_text").strip()
        st.caption("AI predicts which files you'll change and marks who you collide with on the timeline. "
                   "Only you can see this card until you save it to the plan.")
        missing = "" if text else "Describe the change first."
    else:
        free = [i for i in issues if not others_on(i["number"])]
        query = st.text_input("Pick an unclaimed issue", placeholder="Search titles or type #number",
                              key="task_query").strip().lower().lstrip("#")
        found = [i for i in free if not query or query == str(i["number"]) or query in i["title"].lower()]
        if not github.parse_url(repo_input):
            st.info("Issues come from GitHub: open the repository by its GitHub URL to claim one.")
        elif not free:
            st.info("Every open issue is taken (claimed, assigned or has a branch).")
        elif not found:
            st.info("No unclaimed issue matches.")
        by_number = {i["number"]: i for i in found[:MAX_ISSUE_CHOICES]}
        today = date.today()
        picked = by_number and st.radio(
            "Issue", list(by_number), index=None, key="task_issue", label_visibility="collapsed",
            format_func=lambda n: f"#{n} {short(by_number[n]['title'], 70)}",
            captions=[" · ".join(x for x in (", ".join(i.get("labels", [])), opened(i.get("created_at", ""), today))
                                 if x) for i in by_number.values()])
        if len(found) > MAX_ISSUE_CHOICES:
            st.caption(f"… and {len(found) - MAX_ISSUE_CHOICES} more: search to find them.")
        st.caption("Next, we predict the files you'll change. You can edit the list, check overlaps and read "
                   "the comment before it's posted to the issue and you're assigned.")
        issue = by_number.get(picked) if picked else None
        if issue:
            text = f"#{issue['number']} {issue['title']}"
        missing = "" if issue else "Pick an issue first."
    provider, warning = default_provider()
    if warning:
        st.warning(warning)
    no_key = not mock.enabled() and not available_providers
    if no_key:
        st.warning("Missing API key: set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` in the project root `.env`, "
                   "then restart Streamlit.")
    with st.container(horizontal=True, horizontal_alignment="right"):
        if st.button("Cancel"):
            close_dialog()
            st.rerun()
        go = st.button("Analyze" if kind == "New feature" else "Next: predict files", type="primary",
                       icon=":material/arrow_forward:", icon_position="right", disabled=no_key)
    # Not disabled while empty: a text area sends its text only when it loses focus, so the click
    # that does that would hit a disabled button and be lost.
    if go and missing:
        st.error(missing)
    elif go:
        try:
            st.session_state["intention"] = analyze_intention(text, issue, provider)
        except AnalysisError as e:
            st.error(str(e))
            return
        for key in ("task_text", "task_query", "task_issue"):
            st.session_state.pop(key, None)
        close_dialog()
        st.rerun()


POSTED_SECONDS = 10       # how long "Saved T7 ... to PLAN.md" stays on the page


@st.dialog("Save to plan", width="medium", on_dismiss=close_dialog)
def save_plan_dialog():
    """My new feature (no issue) as a task in PLAN.md on the plan branch, so teammates see it too.

    Open pages poll that branch (live.py), so the task appears on everyone's timeline within
    POLL_SECONDS. A claimed issue reaches PLAN.md through Claim instead.
    """
    use_session_token()
    owner_name = github.parse_url(repo_input)
    if owner_name and not me:
        st.error("Add a GitHub token on the start page (or set GITHUB_TOKEN in .env) first: "
                 "the plan is saved on GitHub as the token's account.")
        return
    title = st.text_input("Title", value=short(mine.title, 80)).strip()
    owner = me or st.text_input("Your GitHub login", help="The task's Owner in PLAN.md.").strip()
    start, end = timeline.draft_dates(date.today(), intent.get("dates"))
    dragged = bool(intent.get("dates"))
    st.caption(f"{start:%m/%d} → {end:%m/%d}" + ("" if dragged else
               " (no end date yet: drag your task's ends on the timeline to set one)"))
    st.markdown("\n".join(f"- `{f}`" for f in my_files) if my_files else "No files yet: edit the file list first.")
    where = (f"`{plan.PLAN_BRANCH}` on GitHub. Everyone with this repository open sees it within "
             f"{live.POLL_SECONDS} seconds." if owner_name else f"the local `{plan.PLAN_BRANCH}` branch.")
    st.caption(f"Adds this task to {plan.PLAN_FILE} on {where}")
    if st.button("Save to plan", type="primary", disabled=not (title and owner and my_files)):
        task = plan.Task(plan.next_id(plan_tasks), title, owner, start, end, files=list(my_files),
                         end_set=dragged)
        result = plan_sync.commit(repo, base, with_sync(lambda text: plan_sync.add_tasks(text, [task])),
                                  owner_name, author=owner)
        if result.unsaved or not result.saved:
            st.error(" ".join(result.warnings) or "Nothing was saved.")
            return
        plan_saved()
        del st.session_state["intention"]      # my task is now a PLAN.md task, drawn like everyone's
        close_dialog()
        ids = [c.removeprefix("add ") for c in result.saved if c.startswith("add ")]
        # Kept for a few seconds, not one run: saving moves the plan branch, and live.watch() reruns
        # the page when it sees that.
        st.session_state["plan_posted"] = (", ".join(ids) or task.id, title, time.time() + POSTED_SECONDS)
        st.rerun()


posted = st.session_state.pop("claim_posted", None)
if posted:
    st.success(f"Claimed #{posted[0]}: {posted[1]}")
    for w in posted[2]:
        st.warning(w)
posted = st.session_state.get("plan_posted")
if posted and posted[2] < time.time():
    del st.session_state["plan_posted"]
elif posted:
    st.success(f"Saved {posted[0]} {posted[1]} to {plan.PLAN_FILE}: your team sees it on their timeline.")


def roles_and_mine(all_bars, today):
    """(bars with my task, {card id: (role, badge)}) for the timeline, from `hits`."""
    by_id = {c.id: c for c in cards}
    roles = {}
    for card_id, (level, _) in hits.items():
        if mine.issue and by_id[card_id].issue == mine.issue:
            roles[card_id] = ("same", "Same issue")
        elif level == "direct":
            roles[card_id] = ("same", "Same files")
        else:
            roles[card_id] = ("imports", "Imports yours")
    # Planned tasks that no card shows yet collide through the files PLAN.md lists for them.
    for t in plan_tasks:
        if f"plan:{t.id}" not in {b.card_id for b in planned}:
            continue
        if set(t.files) & set(my_files):
            roles[f"plan:{t.id}"] = ("same", "Same files")
        elif set(t.files) & set(my_importers):
            roles[f"plan:{t.id}"] = ("imports", "Imports yours")
    count = f"{len(my_files)} file{'s' if len(my_files) != 1 else ''} predicted"
    if mine.kind == "draft":
        title = f"#{mine.issue} {mine.title}" if mine.issue else short(mine.title, 80)
        sub = ("claim · " if mine.issue else "new feature · ") + count
        if intent.get("dates"):
            sub += f" · {intent['dates'][0]:%m/%d} → {intent['dates'][1]:%m/%d}"
        all_bars = timeline.with_mine(all_bars, timeline.my_bar(title, sub, me or "me", today, intent.get("dates")),
                                      order=row_order)
        roles["draft"] = ("mine", "You · planned")
    else:
        roles[mine.id] = ("mine", "You")
    return all_bars, roles


def summary_bar(all_bars, roles):
    """A4: my task, how many cards collide with it, and what to do next."""
    same = sum(r == "same" for r, _ in roles.values())
    near = sum(r == "imports" for r, _ in roles.values())
    rest = len(all_bars) - len(roles)
    name = f"#{mine.issue} {mine.title}" if mine.issue and mine.kind == "draft" else (
        mine.title if mine.kind == "draft" else f"{diagram.work_label(mine)} {mine.title}")
    pills = "".join(f'<span class="im-pill im-{cls}">{n} {label}</span>' for n, cls, label in (
        (same, "same", "edit the same files" if same != 1 else "edits the same files"),
        (near, "near", "import your files" if near != 1 else "imports your files")) if n)
    edited = intent.get("files") is not None
    files = f"{len(my_files)} file{'s' if len(my_files) != 1 else ''} " + ("(your list)" if edited else "predicted")
    text_col, buttons_col = st.columns([3, 2], vertical_alignment="center")
    text_col.html(
        f'<div class="im-summary"><span class="im-ok">check_circle</span>'
        f'<b>{escape(short(name, 60))}</b><span class="im-muted">· {files}</span>{pills}'
        + (f'<span class="im-muted">{rest} unrelated, dimmed</span>' if rest else "") + '</div>'
        + (f'<div class="im-source">You edited the list the {escape(source_label())} suggested.</div>' if edited else
         f'<div class="im-source">Files from {escape(source_label())}. They are guesses: check them before acting.</div>'))
    issue, comment_id = claimable_issue()
    with buttons_col.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
        if mine.kind == "draft":
            st.button("Edit file list", on_click=open_dialog, args=("edit_files",))
        if mine.kind == "draft" and not mine.issue:
            st.button("Save to plan", type="primary", on_click=open_dialog, args=("save_plan",),
                      help="Add this task to PLAN.md so your team sees it on their timeline.")
        if issue:
            label = f"Update claim #{issue['number']}" if comment_id else f"Review & claim #{issue['number']}"
            st.button(label, type="primary", on_click=open_dialog, args=("claim",))
        if st.button("Clear", icon=":material/close:", help="Remove your task from the timeline", key="clear_task"):
            del st.session_state["intention"]
            st.rerun()
    next_steps_panel()
    for w in intent["warnings"] + (report.warnings if report else []):
        st.warning(w)


def teammates_news(done_items):
    """Card ids to make glow: PLAN.md tasks a teammate just started or merged, each also announced
    with a toast (live.py, the same as on the Plan view). A started task glows on its branch or
    claim card; a merged one on its finished bar."""
    live.watch(repo, fetch_every() if github.parse_url(repo_input) else 0, plan_poll())
    if not plan_tasks:
        return set()
    tasks = plan.linked(repo, base, plan_tasks, prs)      # a claimed issue's task gets its issue's branch
    recent = live.changes(tasks, plan_status, (repo, base))
    fresh = {c.id for c in cards if (t := timeline.plan_task(c, tasks)) and t.id in recent}
    merged = {t.branch for t in tasks if recent.get(t.id) == "merged" and t.branch}
    return fresh | {i["id"] for i in done_items if i.get("branch") in merged}


if view == "Timeline":
    today = date.today()
    first_commit = repo_scan.commit_dates(repo, [c.commits[0] for c in cards if c.commits])
    # The row order the user dragged the cards into: this browser session only, per repository.
    row_order = st.session_state.setdefault("timeline_order", {}).get(repo_input, ())
    plan_status = plan.statuses(repo, base, plan_tasks, prs) if plan_tasks else {}
    # Tasks in PLAN.md that no card shows yet (planned on the Plan view, or someone's claim just saved).
    planned = timeline.plan_bars(plan_tasks, plan_status, cards, today)
    bars = timeline.pack(timeline.bars(cards, today, first_commit, plan_tasks,
                                       {i["number"]: i["title"] for i in issues}) + planned, row_order)
    in_progress = len(bars) - len(planned)       # planned tasks have not started
    since = today - timedelta(days=timeline.HISTORY_DAYS)
    loading(f"git log --merges --since={since.isoformat()} {base}")
    done_items, done_warnings = finished_work(repo_input, repo, base, since.isoformat(), token_id, heads)
    past = timeline.past_bars(done_items, today, plan_tasks)
    roles = None
    if mine:                     # my task takes a row before finished work fills the free space
        bars, roles = roles_and_mine(bars, today)
    bars = timeline.with_past(bars, past, today)
    fresh = teammates_news(done_items)
    repo_slot.html(f'<div class="im-repo" title="{escape(repo_input)}">{escape(repo_name)}'
                   f'<span>· {in_progress} items in progress</span></div>')
    keys = timeline.role_legend() if roles is not None else timeline.legend({b.kind for b in bars})
    legend_slot.html(timeline.STYLE + f'<div style="text-align:right">{keys}</div>')
    for w in repo_warnings + team_warnings + done_warnings + synced.warnings:
        st.warning(w)
    if mine:
        with st.container(key="im_summary"):
            summary_bar([b for b in bars if b.kind not in timeline.PAST_KINDS], roles)
    board = timeline_board(key="timeline", data={"html": timeline.html(bars, today, roles, fresh)},
                           on_clicked_change=lambda: None, on_moved_change=lambda: None,
                           on_resized_change=lambda: None)
    done_loading()               # the whole timeline is drawn: show it at once
    if board.moved:              # a card dropped in another place: it goes there (already done on screen)
        st.session_state["timeline_order"][repo_input] = timeline.move(
            bars, board.moved.get("id"), board.moved.get("index"))
        st.rerun()
    if board.resized and mine and mine.kind == "draft":
        # My task's ends dragged to other days: kept with the task, in this session, until Claim saves them.
        try:
            dragged = (date.fromisoformat(board.resized["from"]), date.fromisoformat(board.resized["to"]))
        except (KeyError, TypeError, ValueError):
            dragged = None
        if dragged:
            st.session_state["intention"]["dates"] = timeline.draft_dates(today, dragged)
            st.rerun()
    # A click on my own task edits its files; on any other card, shows that card.
    clicked = clicked_past = None
    if board.clicked == "draft" and mine and mine.kind == "draft":
        open_dialog("edit_files")
    elif board.clicked:
        clicked = next((c for c in cards if c.id == board.clicked), None)
        clicked_past = next((b for b in past + planned if b.card_id == board.clicked), None)
    dialog = None if clicked or clicked_past else st.session_state.get("dialog")
    claim_issue, comment_id = claimable_issue()
    if dialog == "add_task":
        add_task_dialog()
    elif dialog == "edit_files" and mine and mine.kind == "draft":
        edit_files_dialog()
    elif dialog == "save_plan" and mine and mine.kind == "draft" and not mine.issue:
        save_plan_dialog()
    elif dialog == "claim" and claim_issue:
        claim_dialog(claim_issue, my_files, comment_id=comment_id)
    else:
        close_dialog()          # a card was clicked, or its task was cleared or claimed meanwhile
        if clicked:
            card_dialog(clicked, next((b for b in bars if b.card_id == clicked.id), None))
        elif clicked_past:
            past_dialog(clicked_past)
    st.stop()


done_loading()
if view == "Analyze" and mine:
    # Right under the Analyze button: the first thing seen once the analysis is done.
    with st.container(key="im_next"):
        next_steps_panel()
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


def show_intention():
    st.divider()
    st.subheader("Your intention")
    st.text(intent["text"])
    also_me_picker(branches)
    if report:
        for w in intent["warnings"] + report.warnings:
            st.warning(w)
        st.info(f"Predicted files come from **{source_label()}**. They are guesses: check them before acting.")
    elif mine.kind != "draft":
        st.caption(f"Files from {source_label()}.")
    elif my_files:
        st.caption(f"Files from {source_label()}.")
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
        st.error("**No affected files found.** See \"What to do next\" above.")
    elif not hits:
        st.success("Nobody else is working on these files or on files that import them.")
    if report and not report.empty and intent.get("files") is None:
        st.html(affected_table(report.rows), unsafe_allow_javascript=True)
    else:
        st.markdown("\n".join(f"- `{f}`" for f in my_files))

    issue, comment_id = claimable_issue()
    claim_col, plan_col, clear_col = st.columns(3, width=540)
    if my_files:
        plan_col.button("Plan this task", on_click=plan_on_plan_view,
                        args=(mine.title, my_files, intent["issue"], planned_files_source()),
                        help="Opens the Plan view with this task and its files filled in, to pick dates "
                             "and add it to the plan. Nothing is saved yet.")
    if issue:
        n = issue["number"]
        if comment_id:
            if claim_col.button(f"Update claim #{n}"):
                claim_dialog(issue, my_files, comment_id=comment_id)
        elif claim_col.button(f"Claim #{n}", type="primary"):
            claim_dialog(issue, my_files)
    if clear_col.button("Clear"):
        del st.session_state["intention"]
        st.rerun()


if intent and mine:
    show_intention()
# The clicked card, if it is not my own.
clicked = next((c for c in cards if c.id == selection.selected), None)
if clicked is not None and clicked is not mine:
    st.divider()
    card_details(clicked)

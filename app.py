"""Streamlit UI: describe a planned change, see which files and teammates it affects."""
import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path, PurePosixPath

import streamlit as st
from dotenv import load_dotenv

import os

from impactmap import claims as claim_comments, diagram, github, identity, layout, plan, repo_scan, mock
from impactmap import details, file_tree, live, plan_sync, schedule_text, task_text, timeline
from impactmap.timeline_board import timeline_board
from impactmap.analyze import analyze, for_user, next_steps
from impactmap.next_steps import build_facts, mark_code, rule_summary, summarize
from impactmap.predictor import OffTopic, resolve_model, KEY_NAMES
from impactmap.token_store import STORAGE_KEY, token_store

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

    `fetch` is only part of the cache key: live.watch() raises it to fetch from GitHub again.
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
    """Seconds between the timeline's full fetches from GitHub. Without a token the API allows 60
    requests an hour; each fetch costs 2 (open PRs, open issues), about 24 an hour for one open tab."""
    return 60 if github.token() else 300


def open_repo(text, token_id):
    """(path, prs, warnings) from load_repo(). When fetching again fails (offline, GitHub down),
    the page keeps what it fetched last time, with a warning, instead of stopping."""
    fetch = st.session_state.get(live.FETCH_KEY, 0)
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


# The Copy markdown button (Claim dialog), drawn as HTML so a click copies without a rerun.
COPY_CSS = """
<style>
.im-copy { visibility: visible; flex: none; margin-left: auto; border: 0; background: none; padding: 0.1rem; cursor: pointer;
  color: inherit; opacity: 0.6; line-height: 0; }
.im-copy:hover { opacity: 1; }
.im-copy .icon { position: relative; display: inline-block; width: 14px; height: 14px; }
.im-copy .icon::before, .im-copy .icon::after { content: ""; position: absolute; border: 1.5px solid currentColor;
  border-radius: 2px; box-sizing: border-box; }
.im-copy .icon::before { left: 0; top: 0; width: 9px; height: 9px; border-right: 0; border-bottom: 0; }
.im-copy .icon::after { left: 4px; top: 4px; width: 10px; height: 10px; }
.im-copy .done { display: none; font-size: 14px; line-height: 14px; font-weight: 700; }
.im-copy.copied .icon { display: none; }
.im-copy.copied .done { display: inline; }
.im-copy-text { visibility: visible; display: inline-flex; align-items: center; gap: 0.35rem; line-height: 1;
  font-size: 0.85rem; color: #67d4f5; opacity: 1; }
.im-copy-text.copied .label { display: none; }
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


def copy_text_button(text, label="Copy markdown"):
    """HTML for a button that copies `text` as is."""
    value = escape(text).replace("\n", "&#10;")   # keep line breaks inside the attribute
    return (COPY_CSS + f'<button class="im-copy im-copy-text" type="button" data-path="{value}" '
            f'title="{escape(label)}">{COPY_ICON}<span class="label">{escape(label)}</span></button>' + COPY_JS)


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
    # Only ?repo=: other parameters belong to their widgets, which may not be cleared.
    st.query_params.pop("repo", None)


# Top bar, fixed at the top (layout.CSS): the name; HOME and the repository on GitHub. The timeline
# is the only view: the Plan and Analysis views it replaced were removed (DECISIONS.md 2026-12-20).
with st.container(key="im_header"):
    brand, links = st.columns([3, 1.3], vertical_alignment="center")
    brand.html(layout.BRAND)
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
with add_col.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", wrap=False):
    # Plain HTML buttons: they move the chart in the browser (timeline_board.js) without a rerun.
    st.html(timeline.NAV, width="content")
    st.button("Add Task", icon=":material/add:", type="primary", key="add_task_button",
              on_click=open_dialog, args=("add_task",))
if not github.parse_url(repo_input):
    st.caption("Local path: run `git fetch` there first so teammates' branches are up to date. "
               "Issues are not shown for a local path.")

available_providers = [p for p, name in KEY_NAMES.items() if os.getenv(name, "").strip()]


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


def plan_poll():
    """live.watch()'s `poll`: GitHub's branches (`git ls-remote`, no API request, so also without a
    token); None for a local path, whose refs watch() reads itself."""
    owner_name = github.parse_url(repo_input)
    if not owner_name:
        return None
    return lambda: github.remote_heads(repo, *owner_name)


ISSUE_TEXT_LIMIT = 4000   # characters of an issue sent to the AI
MAX_ISSUE_CHOICES = 8     # issues listed in Add Task; the search box finds the others


@st.cache_data(ttl=600, show_spinner="Reading branches...")
def load_branches(repo_path, base, heads):
    """Unmerged branches and their commits.

    `heads` (every ref and the commit it points to) is only the cache key: the git history is
    read again when a branch moves, not on every rerun or card click.
    """
    branches = repo_scan.in_flight_branches(repo_path, base)
    return branches, {b.name: repo_scan.branch_commits(repo_path, base, b.name) for b in branches}


# Everyone's in-flight work, read before the form so "#12" can be looked up.
if github.parse_url(repo_input):
    loading("GET /repos/%s/%s/issues?state=open" % github.parse_url(repo_input))
issues, claims, team_warnings = load_team(repo_input, token_id, st.session_state.get(live.FETCH_KEY, 0))
loading(f"git log {base}..refs/remotes/origin/*")
try:
    heads = repo_scan.git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    branches, history = load_branches(repo, base, heads)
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
                 and diagram.owned_by(c, me)), None)


def others_on(number):
    """Other people's cards for issue `number`: their branch, PR, claim or assignment."""
    return [c for c in cards if number and c.issue == number and not diagram.owned_by(c, me)]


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


# My intention (kept in this browser session only, never posted) and what collides with it.
intent = st.session_state.get("intention")
if intent and intent["repo"] != repo_input:
    intent = None
mine, my_files, my_importers, hits, report = None, [], [], {}, None
if intent:
    # The analysis is kept as is; who "me" is applies on every run, so changing it needs no new AI call.
    report = for_user(intent["report"], me) if intent["report"] else None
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
                                          and diagram.owned_by(c, me))]
        title = next((i["title"] for i in issues if i["number"] == intent["issue"]), intent["text"])
        mine = diagram.Card(id="draft", kind="draft", title=title.strip().splitlines()[0] if title.strip() else "you",
                            author=me or "you", files=my_files, issue=intent["issue"])
        cards.append(mine)
    hits = diagram.collisions(cards, mine.id, my_files, my_importers, issue=intent["issue"], me=me)


@st.cache_data(ttl=600, show_spinner=False)
def in_flight_days(repo_path, base, heads):
    """plan.in_flight(), read again when a branch moves: `heads` is only the cache key."""
    return plan.in_flight(repo_path, base)


def my_dates(today, sched):
    """(start, end) of my task: the days I dragged it to, else when its files are free (my_schedule())."""
    if intent.get("dates"):
        return timeline.draft_dates(today, intent["dates"])
    return (sched["start"], sched["end"]) if sched["after"] or any(s.blockers for s in sched["steps"]) \
        else timeline.draft_dates(today)


def my_schedule(today, files=None):
    """When my task (the draft) can start: schedule_text.for_files() for my files.

    `files`: my files as listed now (the Claim dialog's box), else my_files.
    """
    files = my_files if files is None else files
    return schedule_text.for_files(repo, base, plan_tasks, prs, in_flight_days(repo, base, heads), files, today,
                                   lambda o: identity.is_me(o.owner, o.email, me))


def overlap_labels(files, skip_issue):
    """[(label, author, shared files)] for the claim comment: other work touching `files`."""
    found = []
    for c in cards:
        shared = sorted(set(files) & set(c.files))
        if c.kind != "draft" and c.issue != skip_issue and shared:
            found.append((diagram.work_label(c), c.author, shared))
    return found


PREVIEW_FILES = 4      # files listed in the Claim dialog's short comment preview (A5)


def file_checklist(scope, guess, badge="Also edited in", rows=None, note="", caption=""):
    """The files of a task as a checklist (UI_ref A5, A5_1); returns the checked ones.

    Files are grouped by folder, a folder's box checks all of it, and a file another branch also
    edits has a red badge. Below: suggested files to add with one click and a search over the
    repository's files. `scope` prefixes every session key; forget_checklist(scope) starts over
    from `guess`. `rows`: {path: analyze.ImpactRow}; with them each file has a Why popover.
    `note` goes right of the count, `caption` under it.
    """
    list_key = f"{scope}:list"
    if list_key not in st.session_state:
        st.session_state[list_key] = list(dict.fromkeys(guess))
    listed = st.session_state[list_key]

    def check_key(path):
        return f"{scope}:file:{path}"

    for f in listed:
        st.session_state.setdefault(check_key(f), True)
    files = [f for f in listed if st.session_state[check_key(f)]]

    def add(path):
        path = file_tree.clean(path or "")
        if path and path not in listed:
            listed.append(path)
        if path:
            st.session_state[check_key(path)] = True

    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.markdown(("**Files**" if rows is not None else "**Files you'll touch**")
                    + f" :gray[{len(files)} of {len(listed)} selected]", width="content")
        st.space("stretch")
        if note:
            st.caption(note, width="content")
    if caption:
        st.caption(caption)
    by_file = {}
    for label, _, shared in overlap_labels(listed, intent["issue"] if intent else 0):
        for f in shared:
            by_file.setdefault(f, []).append(label.replace("[", "").replace("]", ""))
    # A5: one row per folder (a band) and per file (indented under it), each row ruled off.
    # The rows are keyed im_ckfolder_* / im_ckrow_*, styled in layout.CSS.
    row_id = 0
    folded_key = f"{scope}:folded"
    folded = st.session_state.setdefault(folded_key, [])

    def fold(folder):
        folded.remove(folder) if folder in folded else folded.append(folder)
    with st.container(height=400, gap=None, key="im_checklist_" + re.sub(r"\W", "_", scope)):
        if not listed:
            st.caption("No files yet: add the ones you'll edit below.")
        for folder, entries in file_tree.groups(listed):
            keys = [check_key(p) for p, _ in entries]
            if folder:
                folder_key = f"{scope}:folder:{folder}"
                st.session_state[folder_key] = all(st.session_state[k] for k in keys)

                def toggle(keys=keys):
                    # The box shows "all checked", so a click flips that. Worked out from the files, not
                    # read from the box's own key: a rerun from elsewhere (the live check, a dialog
                    # reopened) can clear that key before this callback runs.
                    value = not all(st.session_state.get(k, True) for k in keys)
                    for k in keys:
                        st.session_state[k] = value
                row_id += 1
                with st.container(horizontal=True, vertical_alignment="center", key=f"im_ckfolder_{row_id}"):
                    st.button("", key=f"{scope}:fold:{folder}", type="tertiary", on_click=fold, args=(folder,),
                              icon=":material/chevron_right:" if folder in folded else ":material/expand_more:",
                              help="Show the files" if folder in folded else "Hide the files")
                    st.checkbox(md_code(folder), key=folder_key, on_change=toggle, width="content")
                    st.space("stretch")
                    st.caption(f"{sum(st.session_state[k] for k in keys)} / {len(keys)}", width="content")
            for (path, name), key in zip(entries, keys):
                if folder in folded:
                    break
                row_id += 1
                kind = "in" if folder else "top"
                with st.container(horizontal=True, vertical_alignment="center", key=f"im_ckrow_{kind}_{row_id}"):
                    st.checkbox(md_code(name), key=key, width="content")
                    st.space("stretch")
                    if path in by_file:
                        st.markdown(f":red-badge[{badge} {', '.join(by_file[path])}]", width="content")
                    if rows is not None and path in rows:
                        with st.popover("Why", type="tertiary"):
                            why_table(rows[path])
    all_files = repo_scan.list_files(repo, base)
    worth = [r.path for r in report.rows if r.kind == "worth checking"] if report else []
    suggested = file_tree.suggestions(listed, worth, importers_of(repo, tuple(listed)), all_files)
    add_key = f"{scope}:add"

    def add_typed():
        add(st.session_state.get(add_key))
        st.session_state[add_key] = None
    # The search lists suggested files first (marked), then every other file of the repository.
    others = [f for f in all_files if f not in listed and f not in suggested]
    with st.container(horizontal=True, vertical_alignment="center", key="im_ck_add"):
        st.selectbox("Add a file", suggested + others, index=None, key=add_key, accept_new_options=True,
                     label_visibility="collapsed",
                     format_func=lambda f: f"{f}   · suggested" if f in suggested else f,
                     placeholder="Add a file, e.g. " + ((suggested or all_files or ["src/app.py"])[0]),
                     help="Type to search the repository's files, or type a new path and press Enter. "
                          "Suggested first: files the AI marked worth checking, files that import yours, "
                          "and files beside them.")
        st.button("Add file", on_click=add_typed, disabled=not st.session_state.get(add_key))
    return files


def forget_checklist(scope):
    """Drop a checklist's state, so it starts again from its guess."""
    for key in [k for k in st.session_state if str(k).startswith(f"{scope}:")]:
        del st.session_state[key]


def why_table(row):
    """Why a file was picked (A5_1): an analyze.ImpactRow as label/value lines. Text from others is literal."""
    how = {"ai": "AI", "mock": "MOCK data", "keyword": "keyword match only", "import graph": "import graph"}
    lines = [
        ("Picked as", {"predicted": "will be modified", "worth checking": "worth checking (AI expects it unchanged)",
                       "imports a predicted file": "imports a predicted file"}.get(row.kind, row.kind)),
        ("Why", md_text(row.reason) or "—"),
        ("Confidence", f"{'High' if row.confidence >= 0.7 else 'Medium' if row.confidence >= 0.4 else 'Low'} "
                       f"({row.confidence:.2f}), {how.get(row.source, row.source)}"),
        ("In-flight branches", ", ".join(f":red[{md_text(b)} ({md_text(a)})]" for b, a in row.branches) or "None"),
        ("Recent editors", ", ".join(f"{md_text(a)} ({n} commit{'s' if n != 1 else ''})" for a, n in row.recent)
                           or "None"),
        ("CODEOWNERS", ", ".join(md_text(o) for o in row.owners) or "None"),
    ]
    for label, value in lines:
        name, text = st.columns([2, 5])
        name.caption(label)
        text.markdown(value)


@st.dialog("Claim issue", width="large", on_dismiss=close_dialog)
def claim_dialog(issue, files_guess, comment_id=0):
    """A5: the files I'll touch (a folder tree to uncheck, a search box to add more) on the left,
    who else edits them and the exact comment on the right; nothing is posted before the button."""
    use_session_token()
    n = issue["number"]
    # A5's header: the dialog's own title ("Claim issue") is made small by layout.CSS, then the issue.
    with st.container(key="im_claim_head"):
        st.html(f'<div class="im-claim-title"><a href="{escape(issue["url"])}" target="_blank">#{n}</a> '
                f'{escape(issue["title"])}</div>')
    if not me:
        st.error("Add a GitHub token on the start page (or set GITHUB_TOKEN in .env) first: "
                 "the claim is posted as the token's account.")
        return
    scope = f"claim:{repo_input}:{n}"
    body_box = st.container(key="im_claim_body")
    left, right = body_box.columns([2.05, 1])
    with left:
        # Every file offered stays in the list; unchecking leaves it out of the claim.
        if report and report.source not in ("ai", "mock") and not intent.get("files"):
            note = ":yellow[:material/info: Guessed by keyword matching, not AI. Uncheck what you won't edit.]"
        else:
            note = f"From {source_label()}. Uncheck what you won't edit."
        files = file_checklist(scope, files_guess, caption=note)

    overlaps = overlap_labels(files, n)
    body = claim_comments.build(me, files, overlaps)
    # The days I dragged my task to on the timeline, and the tasks it comes after, go to PLAN.md with the claim.
    dates = intent.get("dates") if intent and intent["issue"] == n else None
    with right:
        if overlaps:
            shared = sorted({f for _, _, s in overlaps for f in s})
            st.error(f"**{len(shared)} file{'s' if len(shared) > 1 else ''} overlap"
                     f"{'' if len(shared) > 1 else 's'} with a teammate**\n\n"
                     + "\n\n".join(f"{md_code(label)} ({md_text(author)}) also edits "
                                   + ", ".join(md_code(f) for f in s) + "." for label, author, s in overlaps)
                     + " Talk to them before you start.")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown("**Comment preview**", width="content")
            st.space("stretch")
            st.html(copy_text_button(body), unsafe_allow_javascript=True, width="content")
        # A5: the comment in short, as it reads on the issue; Copy markdown copies all of it.
        shown = files[:PREVIEW_FILES]
        st.html('<div class="im-preview"><b>Impact Map: ' + escape(me) + ' is starting work on this issue</b>'
                f'<p>Expected to touch {len(files)} file{"s" if len(files) != 1 else ""}:</p><ul>'
                + "".join(f"<li><code>{escape(f)}</code></li>" for f in shown) + "</ul>"
                + (f'<p class="im-more">…and {len(files) - len(shown)} more</p>' if len(files) > len(shown) else "")
                + "".join(f'<p class="im-overlap">Possible overlap: {escape(label)} ({escape(author)})</p>'
                          for label, author, _ in overlaps) + "</div>")
        sched = my_schedule(date.today(), files)
        unfinished = {t.id: t.title for t in plan_tasks if sched["status"].get(t.id) != "done" and t.id != f"#{n}"}
        after = st.multiselect("After", list(unfinished), default=[a for a in sched["after"] if a in unfinished],
                               format_func=lambda i: f"{i} {unfinished[i]}",
                               help="Tasks that must be merged before you start. Suggested: the tasks every "
                                    "one of your files waits for.")
        # A Claim always commits PLAN.md (the first one creates the plan branch): say so before posting.
        if plan_sync.writing_enabled():
            st.caption(f"Also saves #{n} with " + ", ".join(
                ["your files"] + ([f"{dates[0]:%m/%d} – {dates[1]:%m/%d} as Start and End"] if dates else [])
                + ([f"After {', '.join(after)}"] if after else []))
                + f" in {plan.PLAN_FILE} on `{plan.PLAN_BRANCH}` (created on the first save).")
        assign = comment_id or st.checkbox(f"Assign me ({me}) to #{n}", value=True)

    with st.container(horizontal=True, vertical_alignment="center", key="im_claim_foot"):
        st.caption(f":material/public: The comment is public on #{n}."
                   + (" Saving replaces your claim comment there." if comment_id else ""), width="content")
        st.space("stretch")
        cancel = st.button("Cancel")
        label = f"Update comment on #{n}" if comment_id else f"Post comment & claim #{n}"
        go = st.button(label, type="primary", disabled=not files)
    if cancel:
        close_dialog()
        st.rerun()
    if go:
        try:
            url, warnings = github.save_claim(*github.parse_url(repo_input), n, body,
                                              comment_id=comment_id, login=me if assign else "")
        except github.WriteError as e:
            st.error(str(e))
            return
        # The claim's section (with its files, for the merge notification), the days I dragged to and
        # After reach PLAN.md now, with the rest of the sync, in one commit.
        posted_claim = claim_comments.Claim(me, files, issue=n, updated_at=datetime.now(timezone.utc).isoformat())

        def edit(text):
            changes = []
            if dates:
                text, changed = plan_sync.set_dates(text, n, issue["title"], me, *dates)
                changes += changed
            if after:
                text, changed = plan_sync.set_after(text, n, issue["title"], me, after, date.today())
                changes += changed
            return text, changes
        saved = plan_sync.commit(repo, base, with_sync(edit, claims_now={**claims, n: posted_claim}),
                                 github.parse_url(repo_input), author=me)
        warnings = warnings + saved.warnings
        load_team.clear()
        plan_saved()                 # the claim (and its days) reach PLAN.md on the next run
        forget_checklist(scope)
        close_dialog()
        st.session_state["claim_posted"] = (n, url, warnings)
        st.rerun()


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
    picked = st.session_state.get("ai_provider")          # chosen in Add Task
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
    st.subheader("What to do next")      # a section heading
    st.html(f'<div class="im-next im-next-{level}" title="{escape(source)}">'
            f'<div class="im-next-head"><span class="im-next-icon">{icon}</span>'
            f'<span>{words(summary.headline)}</span></div><ol class="im-steps">{items}</ol></div>')
    for w in summary.warnings:
        st.warning(w)


def bar_info(bar):
    """details.Info for a bar of the timeline (its hover card and details panel), or None for my
    own task: a click on it edits its files."""
    if bar.card_id == "draft":
        return None
    card = next((c for c in cards if c.id == bar.card_id), None)
    task = (timeline.plan_task(card, plan_tasks) if card
            else next((t for t in plan_tasks if f"plan:{t.id}" == bar.card_id), None))
    others = [c for c in cards if c is not mine and c.kind != "draft"] + [
        details.task_card(t) for t in plan_tasks if f"plan:{t.id}" in {b.card_id for b in planned}]
    me_card = card or (details.task_card(task) if task and bar.kind == "plantask" else None)
    found = []
    if me_card and bar.kind not in timeline.PAST_KINDS:
        guess = st.session_state.get("guesses", {}).get((repo_input, me_card.issue))
        if guess is not None and me_card.kind == "unknown" and not me_card.files:
            me_card = diagram.Card(**{**me_card.__dict__, "files": list(guess)})
        hit = hits.get(me_card.id)
        if not hit and mine and me_card.kind == "plantask":       # a planned task: PLAN.md's files
            shared = sorted(set(me_card.files) & set(my_files))
            near = sorted(set(me_card.files) & set(my_importers))
            hit = ("direct", shared) if shared else ("indirect", near) if near else None
        found = details.collisions(me_card, diagram.overlaps(me_card, others), issues_by_number, hit, me)
    return details.info(bar, card, task, issues_by_number, prs_by_number, found,
                        latest_commit.get(card.commits[-1], ()) if card and card.commits else (),
                        st.session_state.get("guesses", {}).get((repo_input, card.issue)) if card else None,
                        repo_url)


def predict_files(card):
    """Files the AI expects someone's assigned issue to touch, when nobody listed them (D3).
    Kept in this session only, shown as a guess; returns an error text or None."""
    issue = issues_by_number.get(card.issue)
    if not issue:
        return "This issue is no longer open."
    provider, _ = default_provider()
    try:
        provider, model = resolve_model(provider)
    except ValueError as e:
        return str(e)
    if not mock.enabled() and not os.getenv(KEY_NAMES[provider], "").strip():
        return f"Missing API key: {KEY_NAMES[provider]}. Set it in the project root .env, then restart Streamlit."
    text = f"{issue['title']}\n\n{issue['body']}"[:ISSUE_TEXT_LIMIT]
    try:
        with st.spinner("Asking the AI which files this issue will touch..."):
            report = analyze(repo, text, me=me, base=base, days=int(days), prs=prs, provider=provider, model=model)
    except (OffTopic, ValueError, RuntimeError) as e:
        return str(e)
    st.session_state.setdefault("guesses", {})[(repo_input, card.issue)] = [
        r.path for r in report.rows if r.kind == "predicted"]
    if report.source != "ai":
        st.session_state.setdefault("guess_source", {})[(repo_input, card.issue)] = report.source
    return None


def close_details():
    st.session_state.pop("details", None)
    close_dialog()


@st.dialog("Details", width="large", on_dismiss=close_details)
def details_panel(card_id):
    """A card's details (UI_ref D1-D3), as a panel on the right: what it is, who, what collides with
    it, its description and its files."""
    use_session_token()
    bar = next((b for b in bars if b.card_id == card_id), None)
    item = bar_info(bar) if bar else None
    if not item:
        st.info("This work is no longer on the timeline.")
        return
    with st.container(key="im_details_head"):
        st.html(details.head_html(item))
    with st.container(key="im_details_body", gap="medium"):
        if box := details.collisions_html(item):
            st.html(box)
        if item.description:
            st.html(f'<div class="imd imd-label">{escape(item.description_label)}</div>')
            with st.container(key="im_details_desc"):
                # Other people's text: markdown without HTML (Streamlit's default), task lists as boxes.
                st.markdown(item.description[:details.PANEL_TEXT])
        elif item.kind == "branch" and not item.number:
            st.html('<div class="imd imd-label">About this work</div>')
            with st.container(key="im_details_about"):
                st.markdown("This branch isn't linked to an issue, so there's no description to show.")
                if item.commit:
                    st.caption(f"Latest commit: “{md_text(item.commit[0])}” · {item.commit[1]}")
        elif item.finished:
            st.caption("Finished work: its files are not read.")
        if not item.files_known:
            st.html('<div class="imd imd-label">Files</div>')
            card = next(c for c in cards if c.id == card_id)
            owner = item.people[0] if item.people else "the assignee"
            with st.container(key="im_details_unknown"):
                st.markdown("**Files unknown.** The issue is assigned, but there's no claim comment and no "
                            "commits yet, so Impact Map can't check it for collisions.")
                with st.container(horizontal=True, gap="small"):
                    if st.button("Predict files", type="primary", key="im_predict"):
                        error = predict_files(card)
                        if error:
                            st.session_state["predict_error"] = error
                        st.rerun(scope="fragment")
                    st.link_button(f"Ask {owner} to claim", item.links[0][1] if item.links else repo_url,
                                   help="Opens the issue on GitHub, where you can ask them to claim it.")
                if error := st.session_state.pop("predict_error", None):
                    st.error(error)
        elif item.files:
            st.html(details.files_html(item))
        elif item.guessed:
            st.html('<div class="imd imd-label">Files</div>')
            st.info("The AI named no file of this repository for this issue.")
        source = st.session_state.get("guess_source", {}).get((repo_input, item.number))
        if item.guessed and source:
            st.warning(f"These files come from the {source} fallback, not the AI.")


def close_edit_files():
    forget_checklist(f"edit:{repo_input}")
    close_dialog()


@st.dialog("Edit file list", width="large", on_dismiss=close_edit_files)
def edit_files_dialog():
    """A5_1: the files my task will change, as a checklist; Why on a row says how it was picked."""
    use_session_token()
    issue = next((i for i in issues if i["number"] == intent["issue"]), None) if intent["issue"] else None
    if issue:
        st.markdown(f"For [#{issue['number']}]({issue['url']}) {md_text(issue['title'])}")
    else:
        st.markdown(f"For {md_text(mine.title)}")
    if report and report.source not in ("ai", "mock"):
        st.warning("These are keyword guesses, not AI predictions. Every match is low confidence, so uncheck "
                   "anything you won't edit and add what's missing.", icon=":material/info:")
    else:
        st.caption(f"From {source_label()}. The timeline compares these with everyone's work.")
    rows = {r.path: r for r in report.rows} if report and not report.empty else {}
    files = file_checklist(f"edit:{repo_input}", my_files, badge="In flight:", rows=rows,
                           note="Open Why on a row to see why it was picked" if rows else "")
    new = [f for f in files if f not in set(repo_scan.list_files(repo, base))]
    if new:
        st.caption("Not in the repository yet (new files): " + ", ".join(md_code(f) for f in new))
    with st.container(horizontal=True, vertical_alignment="center", key="im_edit_foot"):
        reset = bool(report) and st.button("Reset to the original guess", icon=":material/restart_alt:",
                                           type="tertiary")
        st.space("stretch")
        cancel = st.button("Cancel")
        save = st.button(f"Save {len(files)} file{'s' if len(files) != 1 else ''}", type="primary")
    if reset:
        st.session_state["intention"].pop("files", None)
        close_edit_files()
        st.rerun()
    if cancel:
        close_edit_files()
        st.rerun()
    if save:
        st.session_state["intention"]["files"] = files
        close_edit_files()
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
    # Which AI predicts the files, when there is a key for more than one.
    choices = list(KEY_NAMES) if mock.enabled() else available_providers
    if len(choices) > 1:
        picked = st.session_state.get("ai_provider")
        names = {"openai": "OpenAI", "claude": "Claude"}
        chosen = st.segmented_control("AI model", choices, default=picked if picked in choices else provider,
                                      format_func=lambda p: f"{names.get(p, p)} · {resolve_model(p)[1]}",
                                      disabled=mock.enabled(), required=True)
        st.session_state["ai_provider"] = provider = chosen or provider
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


def task_suggestion():
    """A title and description for my new task, suggested once per description (task_text.py)."""
    text = intent.get("text", "")
    saved = intent.get("suggested")
    if saved and saved.get("for") == text:
        return task_text.Suggestion(saved["title"], saved["description"], saved["source"], saved["warnings"])
    provider, _ = default_provider()
    try:
        provider, model = resolve_model(provider)
        ai = not mock.enabled() and bool(os.getenv(KEY_NAMES[provider], "").strip())
    except ValueError:
        model, ai = "", False
    with st.spinner("Writing a title and description from your text..."):
        found = task_text.suggest(text, provider, model, ai=ai)
    if not ai and not mock.enabled():
        found.warnings = [f"No AI key ({KEY_NAMES.get(provider, provider)}): the title is your first "
                          "sentence and the description is your text as typed."]
    intent["suggested"] = {"for": text, "title": found.title, "description": found.description,
                           "source": found.source, "warnings": found.warnings}
    return found


def team_logins():
    """GitHub logins of people on this repository's work: PLAN.md owners, PR authors, assignees and
    claimers. Branch authors without a PR are git names, not logins: left out."""
    names = [t.owner for t in plan_tasks] + [p["login"] for p in prs if p.get("login")]
    names += [a for i in issues for a in i.get("assignees", [])] + [c.user for c in claims.values()]
    seen, out = {(me or "").lower()}, []
    for n in names:
        for login in (x.strip() for x in n.split(",")):
            if login and login.lower() not in seen:
                seen.add(login.lower())
                out.append(login)
    return sorted(out, key=str.lower)


@st.dialog("Save to plan", width="medium", on_dismiss=close_dialog)
def save_plan_dialog():
    """My new feature (no issue) as a task in PLAN.md on the plan branch, so teammates see it too.

    Open pages poll that branch (live.py), so the task appears on everyone's timeline within
    POLL_SECONDS. A claimed issue reaches PLAN.md through Claim instead. The title and description
    are suggested from what I typed (task_text.py) and edited here before saving.
    """
    use_session_token()
    owner_name = github.parse_url(repo_input)
    if owner_name and not me:
        st.error("Add a GitHub token on the start page (or set GITHUB_TOKEN in .env) first: "
                 "the plan is saved on GitHub as the token's account.")
        return
    today = date.today()
    sched = my_schedule(today)
    task_id = plan.next_id(plan_tasks)
    found = task_suggestion()
    # Widget keys per description: a new task starts from its own suggestion, not the last one's edits.
    k = hashlib.sha1(intent.get("text", "").encode()).hexdigest()[:8]
    title = st.text_input("Title", value=found.title, key=f"plan_title_{k}").strip()
    description = st.text_area("Description", value=found.description, key=f"plan_desc_{k}", height=120,
                               help="Saved in PLAN.md under the task; teammates see it in its details.").strip()
    if found.source == "ai":
        st.caption("Title and description suggested by AI from your text: edit them freely.")
    for w in found.warnings:
        st.caption(f":orange[{w}]")
    people = ([me] if me else []) + team_logins()
    owner = (st.selectbox("Author", people, index=0 if me else None, accept_new_options=True,
                          placeholder="Choose or type a GitHub login",
                          key=f"plan_owner_{k}",
                          format_func=lambda p: f"{p} (you)" if me and p == me else p,
                          help="Who does it: you, or a teammate you plan it for. Type another GitHub login "
                               "to add someone else.") or "").strip()
    start, end = my_dates(today, sched)
    picked = st.date_input("Dates", value=(start, end), min_value=min(start, today), key=f"plan_dates_{k}",
                           format="YYYY/MM/DD")
    dates = tuple(picked) if isinstance(picked, (list, tuple)) else (picked,)
    if len(dates) != 2:
        st.caption(":orange[Pick an end day too.]")
    unfinished = {t.id: t.title for t in plan_tasks if sched["status"].get(t.id) != "done"}
    # Tasks that edit one of my files collide with mine for sure: chosen already, with the tasks
    # every one of my files waits for (my_schedule()).
    shared = {t.id: files for t, files in plan.overlaps(plan_tasks, sched["status"], my_files) if t.id in unfinished}
    default = [i for i in unfinished if i in shared or i in sched["after"]]
    after = st.multiselect("After", list(unfinished), default=default, key=f"plan_after_{k}",
                           format_func=lambda i: f"{i} {unfinished[i]}" + (
                               f" · shares {', '.join(PurePosixPath(f).name for f in shared[i][:2])}"
                               + ("…" if len(shared[i]) > 2 else "") if i in shared else ""),
                           help="Tasks that must be merged before this one starts. Chosen already: the tasks "
                                "that edit your files. When one of them is merged, the merge comment on "
                                "GitHub @-mentions you.")
    st.markdown("\n".join(f"- `{f}`" for f in my_files) if my_files else "No files yet: edit the file list first.")
    branch = st.text_input("Branch", value=plan.branch_name(task_id, title or "task"),
                           help="Start your branch with this name: the timeline then sees it start and "
                                "merge, and teammates waiting for it are told.").strip()
    where = (f"`{plan.PLAN_BRANCH}` on GitHub. Everyone with this repository open sees it within "
             f"{live.POLL_SECONDS} seconds." if owner_name else f"the local `{plan.PLAN_BRANCH}` branch.")
    st.caption(f"Adds this task to {plan.PLAN_FILE} on {where}")
    ready = title and owner and my_files and branch and len(dates) == 2
    if st.button("Save to plan", type="primary", disabled=not ready):
        task = plan.Task(task_id, title, owner, dates[0], max(dates), branch=branch, after=after,
                         files=list(my_files), description=description)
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


def when_to_start():
    """Which of my files can start now and which wait for whom, until when (PLAN.md and git, no AI)."""
    if not (mine and mine.kind == "draft" and my_files):
        return
    lines = schedule_text.step_lines(sched["steps"], sched["status"], talk=sched["talk"])
    if lines:
        st.subheader("When you can start")
        st.markdown("\n".join(lines))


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
        # The days I dragged it to, else when its files are free (none waiting: from today, open).
        dates = my_dates(today, sched) if intent.get("dates") or sched["after"] or any(
            s.blockers for s in sched["steps"]) else None
        if dates:
            sub += f" · {dates[0]:%m/%d} → {dates[1]:%m/%d}"
        all_bars = timeline.with_mine(all_bars, timeline.my_bar(title, sub, me or "me", today, dates),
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
    when_to_start()
    for w in intent["warnings"] + (report.warnings if report else []):
        st.warning(w)


def teammates_news(done_items):
    """Card ids to make glow: PLAN.md tasks a teammate just started or merged, each also announced
    with a toast (live.py). A started task glows on its branch or
    claim card; a merged one on its finished bar."""
    live.watch(repo, fetch_every() if github.parse_url(repo_input) else 0, plan_poll())
    if not plan_tasks:
        return set()
    tasks = plan.linked(repo, base, plan_tasks, prs)      # a claimed issue's task gets its issue's branch
    recent = live.changes(tasks, plan_status, (repo, base))
    fresh = {c.id for c in cards if (t := timeline.plan_task(c, tasks)) and t.id in recent}
    merged = {t.branch for t in tasks if recent.get(t.id) == "merged" and t.branch}
    return fresh | {i["id"] for i in done_items if i.get("branch") in merged}


today = date.today()
first_commit = repo_scan.commit_dates(repo, [c.commits[0] for c in cards if c.commits])
# The row order the user dragged the cards into: this browser session only, per repository.
row_order = st.session_state.setdefault("timeline_order", {}).get(repo_input, ())
plan_status = plan.statuses(repo, base, plan_tasks, prs) if plan_tasks else {}
# Tasks in PLAN.md that no card shows yet (saved to the plan, or someone's claim just saved).
planned = timeline.plan_bars(plan_tasks, plan_status, cards, today)
bars = timeline.pack(timeline.bars(cards, today, first_commit, plan_tasks,
                                   {i["number"]: i["title"] for i in issues}) + planned, row_order)
in_progress = len(bars) - len(planned)       # planned tasks have not started
since = today - timedelta(days=timeline.HISTORY_DAYS)
loading(f"git log --merges --since={since.isoformat()} {base}")
done_items, done_warnings = finished_work(repo_input, repo, base, since.isoformat(), token_id, heads)
past = timeline.past_bars(done_items, today, plan_tasks)
roles = None
sched = my_schedule(today) if mine and mine.kind == "draft" else None
if mine:                     # my task takes a row before finished work fills the free space
    bars, roles = roles_and_mine(bars, today)
bars = timeline.with_past(bars, past, today)
fresh = teammates_news(done_items)
repo_slot.html(f'<div class="im-repo" title="{escape(repo_input)}">{escape(repo_name)}'
               f'<span>· {in_progress} items in progress</span></div>')
# The chart's CSS (also the Details panel's) goes on the page with the legend. Only the collision
# colors get a legend; what a card is (Branch, Claimed issue...) is on its hover card.
keys = timeline.role_legend() if roles is not None else ""
legend_slot.html(timeline.STYLE + f'<div style="text-align:right">{keys}</div>')
for w in repo_warnings + team_warnings + done_warnings + synced.warnings:
    st.warning(w)
if mine:
    with st.container(key="im_summary"):
        summary_bar([b for b in bars if b.kind not in timeline.PAST_KINDS], roles)
# What the hover cards and the details panel read (details.info()).
issues_by_number = {i["number"]: i for i in issues}
prs_by_number = {p["number"]: p for p in prs}
repo_url = "https://github.com/%s/%s" % github.parse_url(repo_input) if github.parse_url(repo_input) else ""
latest_commit = {sha: (subject, day[5:].replace("-", "/")) for sha, (subject, day) in repo_scan.commit_subjects(
    repo, [c.commits[-1] for c in cards if c.commits and not c.issue]).items()}
hover = {b.card_id: details.hover_html(item) for b in bars if (item := bar_info(b))}
board = timeline_board(key="timeline", data={"html": timeline.html(bars, today, roles, fresh, hover)},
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
# A click on my own task edits its files; on any other card, shows its details (kept open over
# reruns, as the other dialogs are, until it is closed).
if board.clicked == "draft" and mine and mine.kind == "draft":
    open_dialog("edit_files")
elif board.clicked:
    st.session_state["details"] = board.clicked
    open_dialog("details")
dialog = st.session_state.get("dialog")
claim_issue, comment_id = claimable_issue()
if dialog == "add_task":
    add_task_dialog()
elif dialog == "edit_files" and mine and mine.kind == "draft":
    edit_files_dialog()
elif dialog == "save_plan" and mine and mine.kind == "draft" and not mine.issue:
    save_plan_dialog()
elif dialog == "claim" and claim_issue:
    claim_dialog(claim_issue, my_files, comment_id=comment_id)
elif dialog == "details" and st.session_state.get("details"):
    details_panel(st.session_state["details"])
else:
    close_dialog()          # its task was cleared or claimed meanwhile

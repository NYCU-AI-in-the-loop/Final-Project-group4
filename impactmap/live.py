"""Keeping a page current: notice when teammates start or merge PLAN.md tasks.

Used by both the Timeline and the Plan view. watch() reruns the page when a ref moves in the
local clone; changes() compares each task's status (plan.statuses(), from git) with the last
one this browser session saw, shows a toast for each task that started or was merged, and keeps
it highlighted for HALO_SECONDS. The state lives in the session, shared by both views, so a change
is announced once, on whichever view is open.

A local repository is seen within REFRESH_SECONDS. A GitHub URL is fetched again every
`fetch_every` seconds while the page is open: watch() raises FETCH_KEY, which app.load_repo() uses
as part of its cache key. In between, `poll` asks GitHub every POLL_SECONDS for its branches
(github.remote_heads(), `git ls-remote`, which costs no API request): when a teammate saves the
plan, pushes a branch or merges, the page fetches at once instead of at its next fetch.
"""
import time

import streamlit as st

from impactmap.repo_scan import git

HALO_SECONDS = 12                     # how long a fresh merge or branch stays highlighted
REFRESH_SECONDS = 3
POLL_SECONDS = 5                      # one `git ls-remote` each, not a REST API request
FETCH_KEY = "repo_fetch"              # app.py's load_repo() fetches from GitHub again when this goes up


def _fetch_now():
    st.session_state["plan_fetched_at"] = time.time()
    st.session_state[FETCH_KEY] = st.session_state.get(FETCH_KEY, 0) + 1
    st.rerun()


@st.fragment(run_every=REFRESH_SECONDS)
def watch(repo, fetch_every=0, poll=None):
    """Rerun the page when a branch, merge or PLAN.md commit lands, or when a highlight runs out.

    `fetch_every`: seconds between fetches from GitHub (0 for a local path, which is never fetched).
    `poll`: a function returning GitHub's branches (github.remote_heads()), or None for a local path.
    """
    if fetch_every:
        last = st.session_state.setdefault("plan_fetched_at", time.time())
        if time.time() - last >= fetch_every:
            _fetch_now()
    if poll and time.time() - st.session_state.get("plan_polled_at", 0) >= POLL_SECONDS:
        st.session_state["plan_polled_at"] = time.time()
        try:
            head = poll()
        except Exception:
            head = None                      # tried again in POLL_SECONDS
        if head is not None:
            seen = st.session_state.get("remote_heads")
            st.session_state["remote_heads"] = head
            if seen is not None and seen != head:
                _fetch_now()
    try:
        heads = git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    except RuntimeError:
        return
    seen = st.session_state.get("plan_heads")
    st.session_state["plan_heads"] = heads
    recent = st.session_state.get("plan_recent", {})
    expired = [k for k, (_, until) in recent.items() if until < time.time()]
    for k in expired:
        del recent[k]
    if (seen is not None and seen != heads) or expired:
        st.rerun()


def changes(tasks, status, key):
    """{task id: "merged" | "started"} for tasks that changed since this session last looked (with a toast).

    `key` keeps repositories and bases apart, e.g. (repo, base). Nothing is announced the first
    time a repository is looked at: only changes seen while the app is open.
    """
    seen = st.session_state.setdefault("plan_status_seen", {}).get(key)
    st.session_state["plan_status_seen"][key] = dict(status)
    recent = st.session_state.setdefault("plan_recent", {})
    if seen is not None:
        for t in tasks:
            before, now = seen.get(t.id), status.get(t.id)
            if now == "done" and before != "done":
                recent[t.id] = ("merged", time.time() + HALO_SECONDS)
                st.toast(f"{t.owner} merged {t.id} {t.title}: steps waiting for it can start now.")
            elif now == "in progress" and before not in ("in progress", "done"):
                recent[t.id] = ("started", time.time() + HALO_SECONDS)
                st.toast(f"{t.owner} started {t.id} {t.title}.")
    return {k: kind for k, (kind, _) in recent.items()}

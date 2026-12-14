"""The Plan view: a timeline drawn from PLAN.md, each person's next steps, and a form for new tasks.

The page asks for as little as possible: one sentence for a new task. The AI guesses its files,
and git and PLAN.md decide the rest: which files can be worked on now, which wait for whom and
until when. The steps are recomputed on every view, so they move when a teammate merges.

Nothing here writes to a repository, except "Save to PLAN.md" in the demo repository made by
demo/make_demo_repo.py. Elsewhere new tasks are drafts in this browser session (dashed on the
timeline), published by adding their sections to PLAN.md through a pull request.
"""
import os
import re
from dataclasses import replace
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from impactmap import mock, plan
from impactmap.analyze import analyze
from impactmap.plan import Task
from impactmap.predictor import KEY_NAMES, OffTopic, resolve_model
from impactmap.repo_scan import git

STATUS_COLORS = {"done": "#2e7d32", "in progress": "#1565c0", "waiting": "#ef6c00", "not started": "#9e9e9e",
                 "draft": "#8e24aa"}
DRAFT = "datum.status == 'draft'"
OVERDUE = "indexof(datum.note, 'overdue') == 0"
DEMO_MARKER = "impactmap-demo"      # in .git of a repository made by demo/make_demo_repo.py
REFRESH_SECONDS = 3
EXAMPLE = Task("T1", "Planning page", "octocat", date(2026, 12, 13), date(2026, 12, 15),
               branch="t1-planning-page", files=["src/app.py"])


def _today():
    """Today; tests replace it so dates in PLAN.md fixtures stay meaningful."""
    return date.today()


def _md(text):
    """Text from PLAN.md shown literally inside markdown."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", str(text))


def _code(path):
    return f"`{str(path).replace('`', '')}`"


def timeline(tasks, status, today, notes=None):
    """One bar per task from Start to the end of its End day, grouped by owner, coloured by status."""
    notes = notes or {}
    rows = [{"task": f"{t.id} {t.title}", "owner": t.owner, "start": t.start.isoformat(),
             "end": (pd.Timestamp(t.end) + pd.Timedelta(days=1)).date().isoformat(),
             "dates": f"{t.start:%m/%d} – {t.end:%m/%d}", "status": status[t.id],
             "after": ", ".join(t.after), "note": notes.get(t.id, ""),
             "label": t.owner + (f" · {notes[t.id]}" if t.id in notes else "")} for t in tasks]
    # Plan tasks by owner and start; drafts at the bottom in the order they were added.
    planned = sorted((r for r in rows if r["status"] != "draft"), key=lambda r: (r["owner"], r["start"]))
    order = [r["task"] for r in planned] + [r["task"] for r in rows if r["status"] == "draft"]
    scale = alt.Scale(domain=list(STATUS_COLORS), range=list(STATUS_COLORS.values()))
    # Drafts are dashed outlines with a pale fill; overdue tasks get a red outline.
    bars = alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadius=3, height=18, strokeWidth=2).encode(
        x=alt.X("start:T", title=None, axis=alt.Axis(format="%m/%d", tickCount="day")),
        x2="end:T",
        y=alt.Y("task:N", sort=order, title=None, axis=alt.Axis(labelLimit=260)),
        color=alt.Color("status:N", title=None, legend=alt.Legend(orient="top"), scale=scale),
        stroke=alt.condition(OVERDUE, alt.value("#d32f2f"), alt.Stroke("status:N", scale=scale, legend=None)),
        strokeDash=alt.condition(DRAFT, alt.value([5, 3]), alt.value([1, 0])),
        fillOpacity=alt.condition(DRAFT, alt.value(0.25), alt.value(1.0)),
        tooltip=["task", "owner", "dates", "status", "after", "note"])
    labels = bars.mark_text(align="left", dx=6).encode(
        x="end:T", text="label:N",
        color=alt.condition(OVERDUE, alt.value("#d32f2f"), alt.value("gray")))
    now = alt.Chart(pd.DataFrame([{"today": today.isoformat()}])).mark_rule(
        strokeDash=[4, 4], color="red").encode(x="today:T")
    return (bars + labels + now).properties(height=36 * len(rows) + 40)


def _task_table(tasks, status, notes):
    st.dataframe([{"id": t.id, "task": t.title, "owner": t.owner, "start": t.start, "end": t.end,
                   "status": status[t.id], "note": notes.get(t.id, ""), "after": ", ".join(t.after),
                   "branch": t.branch, "files": ", ".join(t.files)} for t in tasks], hide_index=True)


# --- Steps: what a task can do now, and what waits for whom ---

def _who(t):
    return f"{_md(t.owner)}'s {_md(t.id)}, due {t.end:%m/%d}"


def _step_lines(task_steps, status):
    """The steps as short markdown lines, the first one in words a person can act on at once."""
    if not task_steps:
        return []
    if not any(s.blockers or s.before for s in task_steps):
        return ["**Next:** nobody else plans to change these files. Start any time."]

    def started(blockers):      # a blocker's branch to build on instead of waiting
        return next((t.branch for t in blockers if t.branch and status.get(t.id) == "in progress"), "")

    first = task_steps[0]
    if first.blockers:
        on = started(first.blockers)
        lines = [f"**Next:** wait for {' and '.join(_who(t) for t in first.blockers)}"
                 + (f", or start now on top of {_code(on)}" if on else "") + "."]
    else:
        lines = [f"**Next:** start now with {', '.join(_code(f) for f in first.files)}."]
    for n, s in enumerate(task_steps, 1):
        when = f"**After {', '.join(_md(t.id) for t in s.blockers)}**" if s.blockers else "**Now**"
        why = []
        if s.blockers:
            why.append(" and ".join(_who(t) for t in s.blockers))
            if started(s.blockers):
                why.append(f"or now on {_code(started(s.blockers))}")
        if s.before:
            why.append("before " + ", ".join(f"{_md(t.owner)}'s {_md(t.id)} starts {t.start:%m/%d}"
                                             for t in s.before))
        lines.append(f"{n}. {when} · {', '.join(_code(f) for f in s.files)}"
                     + (f" — {'; '.join(why)}" if why else ""))
    return lines


def _my_steps(tasks, status, me, today):
    """For each of my unfinished tasks: its next step, so opening the page answers "what now?"."""
    mine = [t for t in tasks if me and t.owner.lower() == me.lower() and status[t.id] != "done" and t.files]
    if not mine:
        return
    st.markdown(f"#### Your next steps, {_md(me)}")
    cols = st.columns(min(len(mine), 3))
    for n, t in enumerate(mine[:6]):
        with cols[n % len(cols)].container(border=True):
            st.markdown(f"**{_md(t.id)} {_md(t.title)}** · {status[t.id]}")
            task_steps = plan.steps(t.files, tasks, status, today, skip=t.id, started=status[t.id] == "in progress")
            st.markdown("\n".join(_step_lines(task_steps, status)))


# --- The new-task form ---

def _provider():
    """(provider, model) to ask, preferring AI_PROVIDER when its key is set; None when no key is set."""
    provider, model = resolve_model()
    if mock.enabled() or os.getenv(KEY_NAMES[provider], "").strip():
        return provider, model
    with_key = [p for p, name in KEY_NAMES.items() if os.getenv(name, "").strip()]
    return resolve_model(with_key[0]) if with_key else None


def _predict_files(repo, base, prs, me, title):
    """Ask the AI (the same analysis as the Analysis view) and put its files into the files box."""
    try:
        chosen = _provider()
        if not chosen:
            raise ValueError("Missing API key: set OPENAI_API_KEY or ANTHROPIC_API_KEY in .env, then restart Streamlit.")
        provider, model = chosen
        with st.spinner("Asking the AI which files this task will touch..."):
            report = analyze(repo, title, me=me, base=base, prs=prs, provider=provider, model=model)
    except (OffTopic, ValueError, RuntimeError) as e:
        # Remembered for this title, so it is not asked again on every rerun.
        st.session_state["plan_prediction"] = {"title": title, "error": str(e), "files": ""}
        return
    files = "\n".join(r.path for r in report.rows if r.kind == "predicted")
    st.session_state["plan_files"] = files
    by = report.source + (f", {report.provider} {report.model}" if report.provider else "")
    st.session_state["plan_prediction"] = {"title": title, "by": by, "files": files,
                                           "count": len(files.split()), "warnings": report.warnings}


def _copy_issue_title(titles):
    """Picking an issue puts its title in the task box (still editable)."""
    number = st.session_state["plan_issue"]
    if number:
        st.session_state["plan_title"] = titles[number]


def _examples():
    """Example tasks from IMPACTMAP_EXAMPLES ("first|second"), one click to try the page."""
    return [e.strip() for e in os.getenv("IMPACTMAP_EXAMPLES", "").split("|") if e.strip()]


def _copy_example():
    if st.session_state["plan_example"]:
        st.session_state["plan_title"] = st.session_state["plan_example"]


def _add_draft(task):
    """Keep the task as a draft and empty the form for the next one."""
    st.session_state["plan_drafts"].append(task)
    for key in ("plan_title", "plan_files"):
        st.session_state[key] = ""
    # Reset, not removed: a removed key lets the browser send the old pick again and refill the form.
    st.session_state["plan_example"], st.session_state["plan_issue"] = None, 0
    st.session_state.pop("plan_prediction", None)


def _form(tasks, status, repo, base, prs, me, issues, today):
    """The new-task form; returns the task as typed so far (drawn on the timeline), or None."""
    st.markdown("#### Add a task")
    examples = _examples()
    if examples:
        st.pills("Try an example", examples, key="plan_example", on_change=_copy_example)
    issue = 0
    if issues:
        issue_titles = {i["number"]: i["title"] for i in issues}
        issue = st.selectbox("Issue (optional)", [0, *issue_titles], key="plan_issue",
                             format_func=lambda n: f"#{n} {issue_titles[n]}" if n else "No issue",
                             on_change=_copy_issue_title, args=(issue_titles,))
    title = st.text_input("Task", key="plan_title", placeholder="One sentence, e.g. Sort search results by price")
    title = title.strip()

    # A new sentence goes to the AI at once, unless the person already edited the files by hand.
    predicted = st.session_state.get("plan_prediction")
    untouched = st.session_state.get("plan_files", "") in ("", (predicted or {}).get("files", ""))
    if title and untouched and (not predicted or predicted["title"] != title):
        _predict_files(repo, base, prs, me, title)
    elif title and st.button("Predict files again", help="Runs the same analysis as the Analysis view."):
        _predict_files(repo, base, prs, me, title)
    predicted = st.session_state.get("plan_prediction")
    if predicted and predicted["title"] == title:
        if "error" in predicted:
            st.error(predicted["error"])
        else:
            n = predicted["count"]
            st.caption(f"{n} file{'' if n == 1 else 's'} predicted by {predicted['by']}. Edit them if they are wrong.")
            for w in predicted["warnings"]:
                st.warning(_md(w))
    files_text = st.text_area("Files it will change, one per line", key="plan_files", height=100,
                              placeholder="src/app.py")
    files = [f.strip(" `") for f in re.split(r"[\n,]+", files_text) if f.strip(" `")]

    task_steps = plan.steps(files, tasks, status, today)
    if task_steps:
        st.info("\n".join(_step_lines(task_steps, status)))
    start_default, end_default, after_default = plan.schedule(task_steps, today)
    titles = {t.id: t.title for t in tasks}
    task_id = plan.next_id(tasks)
    # Usually right as suggested, so folded away; the timeline shows the dates.
    with st.expander("Owner, dates and branch"):
        owner = st.text_input("Owner (GitHub login)", value=me)
        start_col, end_col = st.columns(2)
        start = start_col.date_input("Start", value=start_default)
        end = end_col.date_input("End", value=end_default)
        after = st.multiselect("After", list(titles), default=after_default,
                               format_func=lambda i: f"{i} {titles[i]}",
                               help="Only for waiting on a whole task; the steps work without it.")
        # With an issue, the branch starts with its number so the Analysis view links them ("30-add-export").
        branch = st.text_input("Branch", value=plan.branch_name(str(issue) if issue else task_id, title))
    st.caption(f"{_md(owner) or 'No owner'} · {start:%m/%d} – {end:%m/%d}"
               + (f" · after {', '.join(after)}" if after else ""))

    if end < start:
        st.error("End is before Start.")
    task = Task(task_id, title, owner.strip(), start, end, branch=branch.strip(), after=after, files=files,
                issue=issue)
    if not title or not owner.strip():
        st.caption("Fill in the task and its owner (a GitHub login) to add it.")
    st.button("Add to plan as a draft", type="primary", on_click=_add_draft, args=(task,),
              disabled=not title or not owner.strip() or end < start,
              help="Only in this browser session until it is saved or published.")
    return task if title and end >= start else None


# --- Drafts and publishing ---

def _is_demo(repo):
    try:
        return (Path(repo) / git(repo, "rev-parse", "--git-dir").strip() / DEMO_MARKER).exists()
    except RuntimeError:
        return False


def _save(repo, base, drafts, me):
    try:
        plan.append(repo, base, drafts, me or "demo")
    except RuntimeError as e:
        st.session_state["plan_save_error"] = str(e)
        return
    st.session_state["plan_drafts"] = []


def _drafts(drafts, repo, base, me):
    st.markdown("#### Drafts")
    sections = "\n\n".join(plan.entry(t) for t in drafts)
    prompt = (f"Add these sections to the end of {plan.PLAN_FILE} on a new branch and open a pull request:\n\n"
              + sections)
    if _is_demo(repo):
        st.caption(f"Demo repository: saving commits them to {plan.PLAN_FILE} on `{base}`, so every "
                   "window on this repository sees them. In a real project this is a pull request.")
        st.button(f"Save to {plan.PLAN_FILE}", type="primary", on_click=_save, args=(repo, base, list(drafts), me))
        with st.expander("Or copy them for a pull request"):
            st.code(prompt, language="markdown")
    else:
        st.caption(f"Only in this browser session. To publish them, add their sections to {plan.PLAN_FILE} "
                   "through a pull request, or give this to your coding agent:")
        st.code(prompt, language="markdown")
    st.button("Clear drafts", on_click=st.session_state.__setitem__, args=("plan_drafts", []))


# --- Keeping the page current ---

@st.fragment(run_every=REFRESH_SECONDS)
def _watch(repo):
    """Rerun the page when a branch, merge or PLAN.md commit lands, so nobody has to reload."""
    try:
        heads = git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    except RuntimeError:
        return
    seen = st.session_state.get("plan_heads")
    st.session_state["plan_heads"] = heads
    if seen is not None and seen != heads:
        st.rerun()


def _announce(tasks, status, key):
    """A toast for tasks that became done since this page last looked: their followers can move."""
    done = {t.id for t in tasks if status.get(t.id) == "done"}
    seen = st.session_state.setdefault("plan_done_seen", {}).get(key, done)
    st.session_state["plan_done_seen"][key] = done
    titles = {t.id: t.title for t in tasks}
    for task_id in sorted(done - seen):
        st.toast(f"{task_id} {titles[task_id]} is done: steps waiting for it can start now.")


def show(repo, base, prs, me="", issues=()):
    st.subheader("Team plan")
    st.caption(f"Tasks from {plan.PLAN_FILE} on `{base}`. Status comes from git: a branch means in progress, "
               "a merged pull request means done. The page updates itself when git changes.")
    today = _today()
    loaded = plan.read(repo, base)
    if loaded is None:
        st.info(f"`{base}` has no {plan.PLAN_FILE} yet. Add a task below, or start one with a section like:")
        st.code(plan.entry(EXAMPLE), language="markdown")
        tasks, status = [], {}
    else:
        tasks, warnings = loaded
        for w in warnings:
            st.warning(_md(w))
        status = plan.statuses(repo, base, tasks, prs)
    _watch(repo)
    _announce(tasks, status, (repo, base))
    if "plan_save_error" in st.session_state:
        st.error(f"Could not save: {st.session_state.pop('plan_save_error')}")
    # Drafts belong to one repository and base: switching either starts with none.
    if st.session_state.get("plan_drafts_for") != (repo, base):
        st.session_state["plan_drafts_for"], st.session_state["plan_drafts"] = (repo, base), []
    drafts = st.session_state["plan_drafts"]
    tasks = tasks + drafts
    status = {**status, **{t.id: "draft" for t in drafts}}
    notes = plan.notes(tasks, status, today)

    _my_steps(tasks, status, me, today)
    # Timeline and form side by side, so adding a draft or editing its files shows on the chart at once.
    chart_col, form_col = st.columns([3, 2], gap="large")
    with form_col:
        typed = _form(tasks, status, repo, base, prs, me, issues, today)
    with chart_col:
        shown, shown_status = tasks, status
        if typed:     # the task being typed, drawn like a draft until it is added
            shown = tasks + [replace(typed, title=f"{typed.title} (preview)")]
            shown_status = {**status, typed.id: "draft"}
        if shown:
            st.altair_chart(timeline(shown, shown_status, today, notes), width="stretch")
        else:
            st.caption("No tasks yet: the timeline appears with the first one.")
    if tasks:
        _task_table(tasks, status, notes)
    if drafts:
        _drafts(drafts, repo, base, me)

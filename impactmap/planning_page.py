"""The Plan view: a timeline drawn from PLAN.md, and a form that writes the section for a new task.

Nothing here writes to the repository: the form shows the section to add, and the person adds it
(or asks their coding agent to) through a normal pull request.
"""
import os
import re
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from impactmap import mock, plan
from impactmap.analyze import analyze
from impactmap.plan import Task
from impactmap.predictor import KEY_NAMES, OffTopic, resolve_model

STATUS_COLORS = {"done": "#2e7d32", "in progress": "#1565c0", "waiting": "#ef6c00", "not started": "#9e9e9e"}
EXAMPLE = Task("T1", "Planning page", "octocat", date(2026, 12, 13), date(2026, 12, 15),
               branch="t1-planning-page", files=["impactmap/plan.py"])


def _md(text):
    """Text from PLAN.md shown literally inside markdown."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", str(text))


def timeline(tasks, status, today):
    """One bar per task from Start to the end of its End day, grouped by owner, coloured by status."""
    rows = [{"task": f"{t.id} {t.title}", "owner": t.owner, "start": t.start.isoformat(),
             "end": (pd.Timestamp(t.end) + pd.Timedelta(days=1)).date().isoformat(),
             "dates": f"{t.start:%m/%d} – {t.end:%m/%d}", "status": status[t.id],
             "after": ", ".join(t.after)} for t in tasks]
    order = [r["task"] for r in sorted(rows, key=lambda r: (r["owner"], r["start"]))]
    bars = alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadius=3, height=18).encode(
        x=alt.X("start:T", title=None, axis=alt.Axis(format="%m/%d", tickCount="day")),
        x2="end:T",
        y=alt.Y("task:N", sort=order, title=None, axis=alt.Axis(labelLimit=260)),
        color=alt.Color("status:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=list(STATUS_COLORS), range=list(STATUS_COLORS.values()))),
        tooltip=["task", "owner", "dates", "status", "after"])
    owners = bars.mark_text(align="left", dx=6, color="gray").encode(
        x="end:T", text="owner:N", color=alt.value("gray"))
    now = alt.Chart(pd.DataFrame([{"today": today.isoformat()}])).mark_rule(
        strokeDash=[4, 4], color="red").encode(x="today:T")
    return (bars + owners + now).properties(height=36 * len(rows) + 40)


def _task_table(tasks, status):
    st.dataframe([{"id": t.id, "task": t.title, "owner": t.owner, "start": t.start, "end": t.end,
                   "status": status[t.id], "after": ", ".join(t.after), "branch": t.branch,
                   "files": ", ".join(t.files)} for t in tasks], hide_index=True)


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
            st.error("Missing API key: set OPENAI_API_KEY or ANTHROPIC_API_KEY in .env, then restart Streamlit.")
            return
        provider, model = chosen
        with st.spinner("Asking the AI which files this task will touch..."):
            report = analyze(repo, title, me=me, base=base, prs=prs, provider=provider, model=model)
    except (OffTopic, ValueError, RuntimeError) as e:
        st.error(str(e))
        return
    files = [r.path for r in report.rows if r.kind == "predicted"]
    st.session_state["plan_files"] = "\n".join(files)
    by = report.source + (f", {report.provider} {report.model}" if report.provider else "")
    st.session_state["plan_prediction"] = {"title": title, "by": by, "count": len(files),
                                           "warnings": report.warnings}


def _copy_issue_title(titles):
    """Picking an issue puts its title in the task box (still editable)."""
    number = st.session_state["plan_issue"]
    if number:
        st.session_state["plan_title"] = titles[number]


def _add_task(tasks, status, repo, base, prs, me, issues):
    st.subheader("Add a task")
    issue = 0
    if issues:
        issue_titles = {i["number"]: i["title"] for i in issues}
        issue = st.selectbox("Issue (optional)", [0, *issue_titles], key="plan_issue",
                             format_func=lambda n: f"#{n} {issue_titles[n]}" if n else "No issue",
                             on_change=_copy_issue_title, args=(issue_titles,))
    title_col, owner_col = st.columns(2)
    title = title_col.text_input("Task", key="plan_title", placeholder="e.g. Draw dependency arrows on the timeline")
    owner = owner_col.text_input("Owner (GitHub login)", value=me)
    # Set before the files box is drawn in this run, so the box shows the prediction.
    if st.button("Predict files with AI", disabled=not title.strip(),
                 help="Runs the same analysis as the Analysis view on the task text."):
        _predict_files(repo, base, prs, me, title.strip())
    predicted = st.session_state.get("plan_prediction")
    if predicted and predicted["title"] == title.strip():
        n = predicted["count"]
        st.caption(f"{n} file{'' if n == 1 else 's'} predicted by {predicted['by']}. Check and edit them below.")
        for w in predicted["warnings"]:
            st.warning(_md(w))
    files_text = st.text_area("Files it will change, one per line", key="plan_files",
                              placeholder="impactmap/plan.py")
    files = [f.strip(" `") for f in re.split(r"[\n,]+", files_text) if f.strip(" `")]

    # Same files as an unfinished task: start after it. The dates and After list are only defaults.
    found = plan.overlaps(tasks, status, files)
    if found:
        lines = [f"- **{_md(t.id)}** {_md(t.title)} ({_md(t.owner)}, ends {t.end:%m/%d}, {status[t.id]}): "
                 + ", ".join(f"`{f}`" for f in shared) for t, shared in found]
        st.warning("These tasks change the same files, so this one starts after them:\n" + "\n".join(lines))
    start_default, after_default = plan.suggestion(found) or (date.today(), [])
    titles = {t.id: t.title for t in tasks}
    start_col, end_col, after_col = st.columns(3)
    start = start_col.date_input("Start", value=start_default)
    end = end_col.date_input("End", value=start_default)
    after = after_col.multiselect("After", list(titles), default=after_default,
                                  format_func=lambda i: f"{i} {titles[i]}")
    task_id = plan.next_id(tasks)
    # With an issue, the branch starts with its number so the Analysis view links them ("30-add-export").
    branch = st.text_input("Branch", value=plan.branch_name(str(issue) if issue else task_id, title))

    if not title.strip() or not owner.strip():
        st.caption("Fill in the task and its owner to get the section for PLAN.md.")
        return
    if end < start:
        st.error("End is before Start.")
        return
    section = plan.entry(Task(task_id, title.strip(), owner.strip(), start, end, branch=branch.strip(),
                              after=after, files=files, issue=issue))
    st.caption("Nothing is written to the repository. Give this to your coding agent, "
               f"or add the section to {plan.PLAN_FILE} yourself:")
    st.code(f"Add this section to the end of {plan.PLAN_FILE} on a new branch and open a pull request:\n\n"
            + section, language="markdown")


def show(repo, base, prs, me="", issues=()):
    st.subheader("Team plan")
    st.caption(f"Tasks from {plan.PLAN_FILE} on `{base}`. Status comes from git: a branch means in progress, "
               "a merged pull request means done.")
    loaded = plan.read(repo, base)
    if loaded is None:
        st.info(f"`{base}` has no {plan.PLAN_FILE} yet. Add one with a section per task, for example:")
        st.code(plan.entry(EXAMPLE), language="markdown")
        tasks, status = [], {}
    else:
        tasks, warnings = loaded
        for w in warnings:
            st.warning(_md(w))
        status = plan.statuses(repo, base, tasks, prs)
        if tasks:
            st.altair_chart(timeline(tasks, status, date.today()), width="stretch")
            _task_table(tasks, status)
    _add_task(tasks, status, repo, base, prs, me, issues)

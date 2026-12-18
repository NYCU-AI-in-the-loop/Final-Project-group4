"""The Plan view: the team's branches as a git graph that runs into the future, and a form for new tasks.

The page asks for as little as possible: one sentence for a new task. The AI guesses its files,
and git and PLAN.md decide the rest: which files can be worked on now, which wait for whom and
until when. What happened (commits, merges) is drawn from git at its real dates; what is planned
is dashed, from PLAN.md. The page reruns when git changes, so a merge shows up by itself; for a
GitHub URL it also fetches again every minute or few while it is open.

Nothing here writes to a repository, except "Save to PLAN.md" in the demo repository made by
demo/make_demo_repo.py. Elsewhere new tasks are drafts in this browser session (dashed on the
graph), published by adding their sections to PLAN.md through a pull request.
"""
import os
import re
import time
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from impactmap import identity, mock, plan, repo_scan
from impactmap.analyze import analyze
from impactmap.plan import Task
from impactmap.predictor import KEY_NAMES, OffTopic, resolve_model
from impactmap.repo_scan import git

# Chart colors (dataviz reference palette, dark surface). Emphasis rather than identity: your tasks
# in blue, tasks that change the same files in the "serious" status color (always with an icon and
# words), everyone else gray. Text keeps the text inks.
SURFACE, INK, INK2, GRID, AXIS = "#191919", "#efefef", "#9c9c9c", "#262626", "#474747"
ROLES = {"you": "#338ced", "shares": "#f18a59", "other": "#6b6b6b", "main": "#9c9c9c"}
ROW_HEIGHT = 46
SLANT, BEND = pd.Timedelta(hours=12), 0.45  # a branch turns on a curve this wide, this far above its row
CURVE_POINTS = 8
DAYS_BEFORE, DAYS_AFTER = 7, 10      # the window shown around today
HALO_SECONDS = 12                     # how long a fresh merge or branch stays highlighted
DEMO_MARKER = "impactmap-demo"        # in .git of a repository made by demo/make_demo_repo.py
REFRESH_SECONDS = 3
FETCH_KEY = "repo_fetch"              # app.py's load_repo() fetches from GitHub again when this goes up
UNPLANNED = "not in the plan"         # status of a branch no unfinished task names
MAX_CHECK_FIRST = 2                   # branches named in "Check with ... first"; the rest are counted
MAX_UNPLANNED = 8                     # branches not in PLAN.md drawn at most; colliding ones come first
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


def _short(title, n=40):
    return title if len(title) <= n else title[:n - 1] + "…"


def _name(path):
    return str(path).rsplit("/", 1)[-1]


# --- The graph ---

def graph(rows, status, tracks, today, roles, shared=(), waits=(), recent=None, notes=None):
    """main and one row per task: solid for what git shows happened, dashed for what PLAN.md plans.

    `rows`: tasks in drawing order. `roles`: {task id: "you" | "shares" | "other"}.
    `shared`: [(task, files)] that change the same files as yours, flagged at their row end.
    `tracks`: {task id: plan.Track}. `waits`: [(blocking task, waiting task, files)], drawn as a
    dotted line from the blocker's planned merge down to the waiting row. `recent`: {task id: "merged" |
    "started"}, drawn with a halo. `notes`: {task id: text} for the tooltip and the row label.
    """
    recent, notes = recent or {}, notes or {}
    ys = {t.id: -n for n, t in enumerate(rows, 1)}
    lines, curves, dots, labels, halos = [], [], [], [], []
    start = today - timedelta(days=DAYS_BEFORE)
    end = today + timedelta(days=DAYS_AFTER)

    def at(day):
        return pd.Timestamp(day).isoformat()

    lines.append(dict(x=at(min([start] + [t.start for t in rows]) - timedelta(days=30)),
                      x2=at(max([end] + [t.end for t in rows]) + timedelta(days=30)),
                      y=0, y2=0, role="main", dash=False, tip="main"))
    labels.append(dict(x=at(start), y=0, text="main", who="", strong=False))
    for t in rows:
        y, s, role, track = ys[t.id], status[t.id], roles[t.id], tracks.get(t.id)
        planned_merge = t.end + timedelta(days=1)          # End is the last working day
        first = min(track.commits) if track and track.commits else t.start
        about = (f"{t.title} · {t.owner}" if s == UNPLANNED else
                 f"{t.id} {t.title} · {t.owner} · plan {t.start:%m/%d}–{t.end:%m/%d} · {s}")
        tip = (about + (f" · {notes[t.id]}" if t.id in notes else "")
               + (" · " + ", ".join(_name(f) for f in t.all_files) if t.all_files else ""))

        def line(a, b, ya, yb, dash):
            lines.append(dict(x=at(a), x2=at(b), y=ya, y2=yb, role=role, dash=dash, tip=tip))

        def curve(start, corner, end, dash):   # a quadratic Bezier, sampled into a short polyline
            seg = len(curves)
            for n in range(CURVE_POINTS + 1):
                u = n / CURVE_POINTS
                xs = [pd.Timestamp(p[0]).value for p in (start, corner, end)]
                ys_ = [p[1] for p in (start, corner, end)]
                bx = (1 - u) ** 2 * xs[0] + 2 * (1 - u) * u * xs[1] + u ** 2 * xs[2]
                by = (1 - u) ** 2 * ys_[0] + 2 * (1 - u) * u * ys_[1] + u ** 2 * ys_[2]
                curves.append(dict(x=at(pd.Timestamp(int(bx))), y=by, seg=seg, n=n, role=role, dash=dash, tip=tip))

        def fork(day, dash):          # straight down from main, curving into the row just above it
            line(day - SLANT, day - SLANT, 0, y + BEND, dash)
            curve((day - SLANT, y + BEND), (day - SLANT, y), (day, y), dash)

        def join(day, dash):          # curving up out of the row, then straight up into main
            curve((day - SLANT, y), (day, y), (day, y + BEND), dash)
            line(day, day, y + BEND, 0, dash)

        first = pd.Timestamp(first)
        if s == "done" and track and track.merged:
            merged = pd.Timestamp(track.merged)
            fork(first, False)
            line(first, max(first, merged - SLANT), y, y, False)
            join(merged, False)
            dots.append(dict(x=at(merged), y=0, role=role, kind="merge", tip=tip))
        elif s == UNPLANNED:                               # what git shows; nobody planned its merge
            fork(first, False)
            line(first, today, y, y, False)
        elif s == "in progress":
            fork(first, False)
            line(first, today, y, y, False)
            if planned_merge > today:
                line(today, planned_merge, y, y, True)
            dots.append(dict(x=at(planned_merge), y=y, role=role, kind="planned", tip=tip))
        else:                                              # not started, waiting, draft, being typed
            fork(pd.Timestamp(t.start), True)
            line(t.start, planned_merge, y, y, True)
            dots.append(dict(x=at(planned_merge), y=y, role=role, kind="planned", tip=tip))
        for day in (track.commits if track else []):
            dots.append(dict(x=at(day), y=y, role=role, kind="commit", tip=tip))
        if t.id in recent:
            halo_x = track.merged if recent[t.id] == "merged" and track and track.merged else first
            halos.append(dict(x=at(halo_x), y=0 if recent[t.id] == "merged" else y, role=role))
        who = {"you": "you"}.get(role, t.owner) + {"draft": " · draft"}.get(s, "")
        if t.id in notes:
            who += f" · {notes[t.id]}"
        labels.append(dict(x=at(max(first, pd.Timestamp(start))), y=y, who=who,
                           text=_short(t.title) if s == UNPLANNED else f"{t.id}  {t.title}",
                           strong=role != "other"))
    after = {}
    for blocker, waiting, files in waits:
        x = at(blocker.end + timedelta(days=1))
        lines.append(dict(x=x, x2=x, y=ys[blocker.id], y2=ys[waiting.id], role="wait", dash=True,
                          tip=f"{waiting.id} waits for {blocker.id} on " + ", ".join(_name(f) for f in files)))
        after.setdefault(waiting.id, (waiting, []))[1].append(
            f"after {blocker.id}: " + ", ".join(_name(f) for f in files))
    marks = [dict(x=at(t.end + timedelta(days=1)), y=ys[t.id], text=" · ".join(parts)) for t, parts in after.values()]
    def row_end(t):     # a branch that is not in the plan ends today, under its own name: start after the name
        if status[t.id] == UNPLANNED:
            return pd.Timestamp(t.end) + pd.Timedelta(days=0.5 + 0.12 * len(_short(t.title)))
        return t.end + timedelta(days=1)

    shares = [dict(x=at(row_end(t)), y=ys[t.id], text=f"changes {', '.join(_name(f) for f in files)} too")
              for t, files in shared]

    scale = alt.Scale(domain=[*ROLES, "wait"], range=[*ROLES.values(), INK2])
    color = alt.Color("role:N", scale=scale, legend=None)
    tip = alt.Tooltip("tip:N", title=None)
    x = alt.X("x:T", title=None, scale=alt.Scale(domain=[at(start), at(end)]),
              axis=alt.Axis(format="%m/%d", tickCount="day", labelColor=INK2, domainColor=AXIS,
                            tickColor=AXIS, grid=True, gridColor=GRID, gridWidth=1, labelFontSize=11))
    y = alt.Y("y:Q", axis=None, scale=alt.Scale(domain=[-len(rows) - 0.7, 0.8]))
    layers = [
        alt.Chart(pd.DataFrame(lines)).mark_rule(strokeCap="round", clip=True).encode(
            x=x, x2="x2:T", y=y, y2="y2:Q", color=color, tooltip=tip,
            strokeWidth=alt.condition("datum.role == 'main'", alt.value(4), alt.value(3)),
            strokeDash=alt.condition("datum.dash", alt.value([5, 4]), alt.value([1, 0]))),
        alt.Chart(pd.DataFrame(curves or [dict(x=at(start), y=0, seg=-1, n=0, role="main", dash=False, tip="")])).mark_line(
            strokeWidth=3, strokeCap="round", strokeJoin="round", clip=True).encode(
            x="x:T", y="y:Q", detail="seg:N", order="n:Q", color=color, tooltip=tip,
            strokeDash=alt.condition("datum.dash", alt.value([5, 4]), alt.value([1, 0]))),
        alt.Chart(pd.DataFrame(dots + [dict(x=at(start), y=0, role="main", kind="none", tip="")])).transform_filter(
            "datum.kind == 'commit'").mark_circle(
            size=90, stroke=SURFACE, strokeWidth=2, opacity=1, clip=True).encode(
            x="x:T", y="y:Q", color=color, tooltip=tip),
        alt.Chart(pd.DataFrame(dots + [dict(x=at(start), y=0, role="main", kind="none", tip="")])).transform_filter(
            "datum.kind == 'merge'").mark_circle(
            size=150, stroke=SURFACE, strokeWidth=2.5, opacity=1, clip=True).encode(
            x="x:T", y="y:Q", color=color, tooltip=tip),
        alt.Chart(pd.DataFrame(dots + [dict(x=at(start), y=0, role="main", kind="none", tip="")])).transform_filter(
            "datum.kind == 'planned'").mark_point(
            size=110, strokeWidth=3, fill=SURFACE, filled=True, opacity=1, clip=True).encode(
            x="x:T", y="y:Q", stroke=alt.Stroke("role:N", scale=scale, legend=None), tooltip=tip),
        *_text(labels, "text", dy=-11, size=12, weight=600, color=INK, where="datum.strong"),
        *_text(labels, "text", dy=-11, size=12, color=INK2, where="!datum.strong"),
        *_text(labels, "who", dy=12, size=11, color=INK2),
        alt.Chart(pd.DataFrame([{"x": at(today)}])).mark_rule(color=INK, opacity=0.45, strokeWidth=1).encode(x="x:T"),
        alt.Chart(pd.DataFrame([{"x": at(today), "y": 0.62, "t": "today"}])).mark_text(
            color=INK2, fontSize=11).encode(x="x:T", y="y:Q", text="t:N"),
    ]
    if shares:
        layers += [alt.Chart(pd.DataFrame(shares)).mark_text(
                       align="left", dx=12, fontSize=11, color=ROLES["shares"], text="▲", clip=True).encode(x="x:T", y="y:Q"),
                   *_text(shares, "text", dx=26, size=12, color=INK)]
    if marks:
        layers += _text(marks, "text", dx=12, size=12, color=INK)
    if halos:
        # Last: drawn first, this layer made Vega fail on the whole chart in the browser.
        layers.append(alt.Chart(pd.DataFrame(halos)).mark_circle(size=700, opacity=0.25, color=INK, clip=True).encode(
            x="x:T", y="y:Q"))
    return alt.layer(*layers).properties(height=ROW_HEIGHT * (len(rows) + 1) + 40).configure(
        background=SURFACE, padding=12, font="system-ui, -apple-system, Segoe UI, sans-serif").configure_view(stroke=None)


def _text(rows, field, dx=4, dy=0, size=12, weight=400, color=INK, where="true"):
    """A text layer over a surface-colored outline of itself, so lines crossing the text stay behind it."""
    base = alt.Chart(pd.DataFrame(rows)).transform_filter(where)
    kw = dict(align="left", baseline="middle", dx=dx, dy=dy, fontSize=size, fontWeight=weight, clip=True)
    enc = dict(x="x:T", y="y:Q", text=f"{field}:N")
    return [base.mark_text(**kw, color=SURFACE, stroke=SURFACE, strokeWidth=5, strokeJoin="round").encode(**enc),
            base.mark_text(**kw, color=color).encode(**enc)]


LEGEND = ('<div style="font-size:13px;color:#666;display:flex;flex-wrap:wrap;gap:16px;margin:0 0 6px">'
          '<span><span style="color:#338ced">●</span> yours</span>'
          '<span><span style="color:#f18a59">▲</span> changes the same files as yours</span>'
          '<span><span style="color:#6b6b6b">●</span> others</span>'
          '<span>── happened (git)</span><span>- - - planned (PLAN.md)</span>'
          '<span>○ planned merge</span><span>⋮ waits for</span></div>')


def _task_table(tasks, others, status, notes):
    with st.expander("Table"):
        st.dataframe([{"id": t.id, "task": t.title, "owner": t.owner, "start": t.start, "end": t.end,
                       "status": status[t.id], "note": notes.get(t.id, ""), "after": ", ".join(t.after),
                       "branch": t.branch, "files": ", ".join(t.files),
                       "changed, not in plan": ", ".join(t.off_plan)} for t in tasks]
                     + [{"id": "", "task": o.title, "owner": o.owner, "start": o.days[0] if o.days else None,
                         "end": None, "status": UNPLANNED, "note": "", "after": "", "branch": o.branch,
                         "files": "", "changed, not in plan": ", ".join(o.files)} for o in others],
                     hide_index=True)


# --- Steps: what a task can do now, and what waits for whom ---

def _who(t):
    return f"{_md(t.owner)}'s {_md(t.id)}, due {t.end:%m/%d}"


def _off_plan(step):
    """Why a step waits for a task whose PLAN.md section does not list the file: its branch changes it."""
    found = [(t, [f for f in step.files if f in t.off_plan]) for t in step.blockers]
    return "; ".join(f"{', '.join(_code(f) for f in files)} {'is' if len(files) == 1 else 'are'} already changed "
                     f"on {_md(t.id)}'s branch, not in its plan" for t, files in found if files)


def _colliding(others, files):
    """[(Unplanned, files it shares with `files`)]"""
    found = [(o, [f for f in files if f in o.files]) for o in others]
    return [(o, shared) for o, shared in found if shared]


def _check_first(talk):
    """"Check with zoe first: ..." for work that is not in the plan, so it has no date to wait for."""
    more = len(talk) - MAX_CHECK_FIRST
    rest = [f"{more} more branch{'' if more == 1 else 'es'} outside the plan also change{'s' if more == 1 else ''} "
            "these files (see the graph)."] if more > 0 else []
    return " ".join([f"Check with {_md(o.owner)} first: {', '.join(_code(f) for f in files)} "
                    f"{'is' if len(files) == 1 else 'are'} already changed on {_code(o.branch)}, "
                    f"which is not in {plan.PLAN_FILE}." for o, files in talk[:MAX_CHECK_FIRST]] + rest)


def _merge_order(task_steps):
    """"Agree with alice who merges first: ..." for files that both branches already changed."""
    found = {}
    for t, f in (pair for s in task_steps for pair in s.both):
        found.setdefault(t.id, (t, []))[1].append(f)
    return " ".join(f"Agree with {_md(t.owner)} who merges first: {', '.join(_code(f) for f in files)} "
                    f"{'is' if len(files) == 1 else 'are'} already changed on your branch and on {_md(t.id)}'s."
                    for t, files in found.values())


def _step_lines(task_steps, status, started=False, talk=()):
    """The steps as short markdown lines, the first one in words a person can act on at once.

    `talk`: _colliding() work that is not in the plan. Nothing waits for it, but its files are never
    called free.
    """
    if not task_steps:
        return []
    contested = {f for _, files in talk for f in files} | {f for s in task_steps for _, f in s.both}
    agree = _merge_order(task_steps)
    planned = any(s.blockers or s.before for s in task_steps)
    if not planned and not talk and not agree:
        return ["**Next:** nobody else plans to change these files. "
                + ("Carry on." if started else "Start any time.")]

    started_already = started

    def started(blockers):      # a blocker's branch to build on instead of waiting
        return next((t.branch for t in blockers if t.branch and status.get(t.id) == "in progress"), "")

    first = task_steps[0]
    if first.blockers:
        on = started(first.blockers)
        lines = [f"**Next:** wait for {' and '.join(_who(t) for t in first.blockers)}"
                 + (f", or start now on top of {_code(on)}" if on else "")
                 + (f" ({_off_plan(first)})" if _off_plan(first) else "") + "."]
    else:
        free = [f for f in first.files if f not in contested]
        go = "carry on" if started_already else "start now"
        lines = [f"**Next:** {go} with {', '.join(_code(f) for f in free)}." if free else "**Next:**"]
    if agree:
        lines[0] += " " + agree
    if talk:
        lines[0] += " " + _check_first(talk)
    if not planned:
        return lines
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
        if n > 1 and _off_plan(s):
            why.append(_off_plan(s))
        asks = [(o, [f for f in files if f in s.files]) for o, files in talk]
        why += [f"check with {_md(o.owner)} first about {', '.join(_code(f) for f in files)}" for o, files in asks if files]
        lines.append(f"{n}. {when} · {', '.join(_code(f) for f in s.files)}"
                     + (f" — {'; '.join(why)}" if why else ""))
    return lines


def _task_steps(t, tasks, status, today):
    return plan.steps(t.all_files, tasks, status, today, skip=t.id, started=status.get(t.id) == "in progress")


def _mine(tasks, status, me):
    """My unfinished tasks with files, the one in progress first."""
    mine = [t for t in tasks if me and t.owner.lower() == me.lower() and status[t.id] != "done" and t.all_files]
    return sorted(mine, key=lambda t: (status[t.id] != "in progress", t.start))


def _headline(tasks, status, me, today, others):
    """One sentence at the top: what to do next on my current task."""
    mine = _mine(tasks, status, me)
    if not mine:
        return
    t = mine[0]
    first = _step_lines(_task_steps(t, tasks, status, today), status, status[t.id] == "in progress",
                        _colliding(others, t.all_files))[0]
    more = f" · and {len(mine) - 1} more of yours on the graph" if len(mine) > 1 else ""
    st.info(f"**{_md(t.id)} {_md(t.title)}** ({status[t.id]}) — {first.removeprefix('**Next:** ')}{more}")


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
        # The files box is emptied too: files left from the last task would look edited by hand.
        st.session_state["plan_prediction"] = {"title": title, "error": str(e), "files": ""}
        st.session_state["plan_files"] = ""
        return
    files = "\n".join(r.path for r in report.rows if r.kind == "predicted")
    st.session_state["plan_files"] = files
    by = report.source + (f", {report.provider} {report.model}" if report.provider else "")
    st.session_state["plan_prediction"] = {"title": title, "by": by, "files": files,
                                           "count": len(files.split()), "warnings": report.warnings}


def prefill(title, files, issue=0, source=""):
    """Start the new-task form with a task analyzed elsewhere (the Analysis view).

    The files count as this title's prediction, so the form does not ask the AI again. `source`
    finishes the caption "N files ...", e.g. "predicted on the Analysis view by ai".
    Call it from a button's on_click, before the form's widgets are drawn.
    """
    title, files_text = title.strip(), "\n".join(files)
    st.session_state.update(plan_title=title, plan_files=files_text, plan_issue=issue, plan_example=None)
    st.session_state["plan_prediction"] = {"title": title, "source": source, "files": files_text,
                                           "count": len(files), "warnings": []}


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


def _form(tasks, status, repo, base, prs, me, issues, today, others):
    """The new-task form; returns the task as typed so far (drawn on the graph), or None.

    Left: only the sentence at first, then the files the AI found. Right: what that means, when to
    start, and the button. Dates and owner are folded away because the suggestion is usually right.
    """
    st.markdown("#### Add a task")
    ask, answer = st.columns(2, gap="large")
    with ask:
        typed = _inputs(repo, base, prs, me, issues)
    if typed is None:
        return None
    with answer:
        return _schedule(*typed, tasks, status, me, today, others)


def _inputs(repo, base, prs, me, issues):
    """(title, files, issue number) as typed, or None before there is a sentence."""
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
    if not title:
        st.caption("The AI finds the files it will change; the graph shows when you can start.")
        return None

    # A new sentence goes to the AI at once, unless the person already edited the files by hand.
    predicted = st.session_state.get("plan_prediction")
    untouched = st.session_state.get("plan_files", "") in ("", (predicted or {}).get("files", ""))
    if untouched and (not predicted or predicted["title"] != title):
        _predict_files(repo, base, prs, me, title)
    elif st.button("Predict files again", help="Runs the same analysis as the Analysis view."):
        _predict_files(repo, base, prs, me, title)
    predicted = st.session_state.get("plan_prediction")
    if predicted and predicted["title"] == title:
        if "error" in predicted:
            st.error(predicted["error"])
        else:
            n = predicted["count"]
            source = predicted.get("source") or f"predicted by {predicted['by']}"
            st.caption(f"{n} file{'' if n == 1 else 's'} {source}. Edit them if they are wrong.")
            for w in predicted["warnings"]:
                st.warning(_md(w))
    files_text = st.text_area("Files it will change, one per line", key="plan_files", height=100,
                              placeholder="src/app.py")
    return title, [f.strip(" `") for f in re.split(r"[\n,]+", files_text) if f.strip(" `")], issue


def _schedule(title, files, issue, tasks, status, me, today, others):
    """The steps for the typed task, its suggested dates (editable) and the add button."""
    task_steps = plan.steps(files, tasks, status, today)
    if task_steps:
        st.info("\n".join(_step_lines(task_steps, status, talk=_colliding(others, files))))
    start_default, end_default, after_default = plan.schedule(task_steps, today)
    titles = {t.id: t.title for t in tasks}
    task_id = plan.next_id(tasks)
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
    if not owner.strip():
        st.caption("Fill in the owner (a GitHub login) to add it.")
    st.button("Add to plan as a draft", type="primary", on_click=_add_draft, args=(task,),
              disabled=not owner.strip() or end < start,
              help="Only in this browser session until it is saved or published.")
    return task if end >= start else None


# --- Drafts and publishing ---

def _is_demo(repo):
    try:
        return (Path(repo) / git(repo, "rev-parse", "--git-dir").strip() / DEMO_MARKER).exists()
    except RuntimeError:
        return False


def _save(repo, base, drafts, me):
    try:
        saved = plan.append(repo, base, drafts, me or "demo")
    except RuntimeError as e:
        st.session_state["plan_save_error"] = str(e)
        return
    st.session_state["plan_drafts"] = []
    moved = [f"{d.id} as {t.id}" for d, t in zip(drafts, saved) if d.id != t.id]
    if moved:      # someone saved the same id first
        st.toast(f"Saved {', '.join(moved)}: someone else saved a task with the same id first.")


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
def _watch(repo, fetch_every=0):
    """Rerun the page when a branch, merge or PLAN.md commit lands, or when a highlight runs out.

    `fetch_every`: seconds between fetches from GitHub (0 for a local path, which is never fetched).
    """
    if fetch_every:
        last = st.session_state.setdefault("plan_fetched_at", time.time())
        if time.time() - last >= fetch_every:
            st.session_state["plan_fetched_at"] = time.time()
            st.session_state[FETCH_KEY] = st.session_state.get(FETCH_KEY, 0) + 1
            st.rerun()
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


def _changes(tasks, status, key):
    """{task id: "merged" | "started"} for tasks that changed since this page last looked (with a toast)."""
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


def _roles(rows, status, me, focus, mine_ids=()):
    """({task id: role}, [(task, files)] for other people's tasks that change the focus tasks' files)."""
    focus_ids = {t.id for t in focus}
    files = {f for t in focus for f in t.all_files}
    roles, shared = {}, []
    for t in rows:
        mine = t.id in focus_ids or t.id in mine_ids or (me and t.owner.lower() == me.lower())
        common = [f for f in t.all_files if f in files] if status[t.id] != "done" else []
        roles[t.id] = "you" if mine else ("shares" if common else "other")
        if common and not mine:
            shared.append((t, common))
    return roles, shared


# --- Work that is not in PLAN.md ---

@st.cache_data(ttl=600, show_spinner="Reading branches...")
def _in_flight(repo, base, heads):
    """[(Branch, days of its commits)] for unmerged branches; `heads` is only the cache key."""
    return [(b, [date.fromisoformat(d) for d in git(repo, "log", "--format=%cs", f"{base}..{b.name}").split()])
            for b in repo_scan.in_flight_branches(repo, base)]


def _unplanned_rows(others, files, today):
    """The branches to draw, as rows for the graph: those changing `files` first, then the latest."""
    ranked = sorted(others, key=lambda o: (bool(set(o.files) & set(files)), o.days[-1] if o.days else date.min),
                    reverse=True)[:MAX_UNPLANNED]
    return [Task(o.id, o.title, o.owner, o.days[0] if o.days else today, today, branch=o.branch, changed=o.files)
            for o in ranked]


def _every(seconds):
    return "minute" if seconds <= 60 else f"{round(seconds / 60)} minutes"


def show(repo, base, prs, me="", issues=(), also_me=(), also_me_picker=None, fetch_every=0):
    """`also_me`: commit emails the user picked as theirs; `also_me_picker(branches)` draws that list.
    `fetch_every`: seconds between fetches from GitHub, 0 for a local path."""
    st.subheader("Team plan")
    where = (f"It fetches from GitHub every {_every(fetch_every)} while it is open" if fetch_every else
             "For a local path it does not fetch: run `git fetch` there to see teammates' new pushes")
    st.caption(f"Branches from git and tasks from {plan.PLAN_FILE} on `{base}`. "
               f"A branch that is not in {plan.PLAN_FILE} is drawn too. "
               f"The page updates itself when someone starts or merges a branch. {where}.")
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
    tracks = plan.history(repo, base, tasks, prs) if tasks else {}
    try:
        in_flight = _in_flight(repo, base, git(repo, "for-each-ref", "--format=%(refname) %(objectname)"))
    except RuntimeError as e:
        in_flight = []
        st.warning(f"Could not read the branches, so only planned files are compared: {_md(e)}")
    tasks, unplanned = plan.match_branches(tasks, status, in_flight, prs)
    others = [o for o in unplanned if not identity.is_me(o.owner, o.email, me, also_me)]
    _watch(repo, fetch_every)
    recent = _changes(tasks, status, (repo, base))
    if "plan_save_error" in st.session_state:
        st.error(f"Could not save: {st.session_state.pop('plan_save_error')}")
    # Drafts belong to one repository and base: switching either starts with none.
    if st.session_state.get("plan_drafts_for") != (repo, base):
        st.session_state["plan_drafts_for"], st.session_state["plan_drafts"] = (repo, base), []
    # Someone else may have saved a task with a draft's id since it was added.
    drafts = st.session_state["plan_drafts"] = plan.renumber(st.session_state["plan_drafts"], tasks)
    tasks = tasks + drafts
    status = {**status, **{t.id: "draft" for t in drafts}}
    notes = plan.notes(tasks, status, today)

    _headline(tasks, status, me, today, others)
    # The graph is drawn above the form but after it runs, so the task being typed is on it.
    graph_slot = st.container()
    typed = _form(tasks, status, repo, base, prs, me, issues, today, others)
    with graph_slot:
        rows = sorted(tasks, key=lambda t: (status[t.id] == "draft", min(tracks[t.id].commits, default=t.start)
                                            if t.id in tracks else t.start))
        rows_status = dict(status)
        if typed:      # the task being typed, drawn like a draft until it is added
            rows, rows_status = rows + [typed], {**status, typed.id: "draft"}
        focus = [typed] if typed else _mine(tasks, status, me)
        waits = [(b, t, s.files) for t in focus for s in plan.steps(t.all_files, rows, rows_status, today, skip=t.id,
                                                                     started=rows_status.get(t.id) == "in progress")
                 for b in s.blockers]
        mine_ids = {o.id for o in unplanned} - {o.id for o in others}
        extra = _unplanned_rows(unplanned, [f for t in focus for f in t.all_files], today)
        rows_status.update({r.id: UNPLANNED for r in extra})
        tracks = {**tracks, **{o.id: plan.Track(o.days) for o in unplanned}}
        row_notes = {**notes, **{r.id: UNPLANNED for r in extra}}
        rows = rows + extra
        if rows:
            st.markdown(LEGEND, unsafe_allow_html=True)
            roles, shared = _roles(rows, rows_status, me, focus, mine_ids)
            chart = graph(rows, rows_status, tracks, today, roles, shared, waits, recent, row_notes)
            st.altair_chart(chart, width="stretch")
            if len(unplanned) > len(extra):
                st.caption(f"{len(unplanned) - len(extra)} more branches not in {plan.PLAN_FILE} are only in the table.")
        else:
            st.caption("No tasks yet: the graph appears with the first one.")
    if tasks or unplanned:
        _task_table(tasks, unplanned, status, notes)
    if also_me_picker:
        with st.expander("Also me: which commits are yours"):
            also_me_picker([b for b, _ in in_flight])
    if drafts:
        _drafts(drafts, repo, base, me)

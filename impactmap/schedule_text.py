"""When my task can start, in words: the steps plan.steps() found, as markdown lines.

"**Next:** wait for alice's T2, due 12/19, or start now on top of `feat/2-coupon-codes`." Then one
numbered line per step: which files, what they wait for, which task should wait for them, and who
to talk to first. Rules only, from PLAN.md and git: nothing here is asked of the AI.
"""
import re
from datetime import timedelta

from impactmap import plan

MAX_CHECK_FIRST = 2      # branches named in "Check with ... first"; the rest are counted


def _md(text):
    """Text from PLAN.md shown literally inside markdown."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", str(text))


def _code(path):
    return f"`{str(path).replace('`', '')}`"


def _who(t):
    return f"{_md(t.owner)}'s {_md(t.id)}, due {t.end:%m/%d}"


def _off_plan(step):
    """Why a step waits for a task whose PLAN.md section does not list the file: its branch changes it."""
    found = [(t, [f for f in step.files if f in t.off_plan]) for t in step.blockers]
    return "; ".join(f"{', '.join(_code(f) for f in files)} {'is' if len(files) == 1 else 'are'} already changed "
                     f"on {_md(t.id)}'s branch, not in its plan" for t, files in found if files)


def check_first(talk):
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


def step_lines(task_steps, status, started=False, talk=()):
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
        lines[0] += " " + check_first(talk)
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


def for_files(repo, base, tasks, prs, in_flight, files, today, is_mine=lambda branch: False):
    """When work on `files` can start, from PLAN.md `tasks` and git. A dict:

    "steps" (plan.steps()), "start", "end", "after" (plan.schedule()'s suggestion; the end is at
    least OPEN_DAYS after the start), "status" (each task's), "tasks" (with their branches'
    changes) and "talk": [(Unplanned, files)] for branches outside the plan that change `files`,
    except mine (`is_mine(Unplanned)`). `in_flight`: plan.in_flight().
    """
    tasks = plan.linked(repo, base, tasks, prs)
    status = plan.statuses(repo, base, tasks, prs)
    tasks, unplanned = plan.match_branches(tasks, status, in_flight, prs)
    task_steps = plan.steps(files, tasks, status, today)
    start, end, after = plan.schedule(task_steps, today)
    talk = [(o, shared) for o in unplanned if not is_mine(o) and (shared := [f for f in files if f in o.files])]
    return {"steps": task_steps, "start": start, "end": max(end, start + timedelta(days=plan.OPEN_DAYS - 1)),
            "after": after, "status": status, "tasks": tasks, "talk": talk}


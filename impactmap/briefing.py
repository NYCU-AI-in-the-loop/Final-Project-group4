"""The summary above the Analysis view's results: whose work collides with mine and when I can start.

Every sentence comes from git and PLAN.md (the collisions, the tasks and their due dates), never
from the model, so a name or a date in it is never a guess.
"""
from impactmap import diagram, plan, timeline


def _codes(files):
    return ", ".join(f"`{f}`" for f in files)


def _label(card):
    label = diagram.work_label(card)
    return label if label.startswith("#") else f"`{label}`"


def _who(task):
    return f"{task.owner}'s {task.id} (due {task.end:%m/%d})"


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def lines(my_files, collisions, tasks, status, today, issue=0):
    """Markdown lines: one headline, then when each of my files can be changed.

    `collisions`: [(card, level, shared files)] as the Analysis view lists them, `level` "direct"
    (same files) or "imports"; a card on my `issue` collides whatever it shares. `tasks` and
    `status`: PLAN.md and plan.statuses(), empty without a PLAN.md.
    """
    if not my_files:
        return []
    names = [f"{card.author} ({_label(card)})" for card, _, _ in collisions]
    if names:
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        head = (f"Your change touches {_plural(len(my_files), 'file')} and collides with "
                f"{_plural(len(collisions), 'piece')} of other work: {listed}.")
    else:
        head = (f"Your change touches {_plural(len(my_files), 'file')}. Nobody else is working on them "
                "or on files that import them.")
    out = [head]

    # Files someone else edits too: free only when their PLAN.md task says when it is done.
    contested = {}
    for card, level, shared in collisions:
        if level == "direct" or (issue and card.issue == issue):
            for f in shared:
                contested.setdefault(f, []).append(card)
    when, waited = [], set()
    for step in plan.steps(my_files, tasks, status, today):
        if step.blockers:
            waited |= {(t.id, f) for t in step.blockers for f in step.files}
            on = next((t.branch for t in step.blockers if t.branch and status.get(t.id) == "in progress"), "")
            line = (f"**After** {' and '.join(_who(t) for t in step.blockers)} is merged: {_codes(step.files)}."
                    + (f" Or start now on top of `{on}`." if on else ""))
        else:
            free = [f for f in step.files if f not in contested]
            if not free:
                continue
            line = f"**Now:** {_codes(free)}."
        if step.before:
            line += " Finish them before " + " and ".join(
                f"{t.owner}'s {t.id} starts on {t.start:%m/%d}" for t in step.before) + "."
        when.append(line)
    # Work that edits my files but has no date for them in PLAN.md: nothing to wait for, so ask.
    for f, cards in contested.items():
        for card in cards:
            task = timeline.plan_task(card, tasks)
            if task and (task.id, f) in waited:
                continue
            when.append(f"**No date** for `{f}`: {card.author}'s {_label(card)} changes it, and "
                        f"{plan.PLAN_FILE} does not say when that is done. Ask {card.author} when it will merge.")
    if when:
        out.append("**When you can start**")
        out += [f"- {line}" for line in when]
    if not tasks and collisions:
        out.append(f"No {plan.PLAN_FILE} on the base branch, so there are no due dates to wait for.")
    return out

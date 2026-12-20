"""The team timeline: every piece of in-flight work as a bar across the days around today.

A plain Gantt chart, no git graph: one bar per open PR, branch, claimed or assigned issue
(diagram.cards()). Dates come from git and GitHub, never from the AI:

- start: the first commit of the branch (author date), or the day the issue was claimed;
- end: the day its issue was closed, when its PLAN.md task says so (the branch is still open);
  else the task's End in PLAN.md (on the plan branch) when it is still ahead; otherwise the work
  has no known end, so the bar is OPEN_DAYS long, and runs at least to today (it is not merged yet,
  so it must not look finished). An End that has passed is said in the subtitle.

Tasks in PLAN.md that no branch, PR or issue card shows yet (saved with Save to plan, or a claim
another person just saved) are drawn too (plan_bars()), so everyone sees a new task.

bars() decides the dates and rows; html() draws them (timeline_board shows them, so a card can be
clicked). Every text is escaped: titles, names and branch names come from other people.

Finished work (past_bars()) is drawn too: merged or closed PRs, closed issues and, for a local
repository, merge commits, from the last HISTORY_DAYS days. The chart then starts before the
first of them; timeline_board shows the last few days and the rest is reached by scrolling sideways.
Finished work never takes part in collisions: it is greyed out whether or not a task is drawn.

After Add Task, the user's own task is drawn too (my_bar()), and html() gets `roles`: the cards that
collide with it are red (edit the same files, or work on the same issue) or yellow (import its
files), and every other card is dimmed. Its two ends have handles (timeline_board.js) that move
its start and end by whole days.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import md5
from html import escape

from impactmap.github import issue_in_branch_name
from impactmap.plan import OPEN_DAYS

DAYS_BEFORE, DAYS_AFTER = 7, 4     # the window shown at first: a week back, a few days ahead
HISTORY_DAYS = 60                  # finished work this far back can be scrolled to
MIN_COLUMNS = 2                    # a bar narrower than this has no room for its title
CARD_H, ROW_H = 62, 78             # px

KINDS = {   # card kind: (legend label, stripe color)
    "pr": ("Open PR", "#67d4f5"),
    "branch": ("Branch", "#a78bfa"),
    "planned": ("Claimed issue", "#34d399"),
    "unknown": ("Assigned issue", "#6b7280"),
    "plantask": ("Planned task", "#f0abfc"),
    "merged": ("Merged", "#818cf8"),
    "closed": ("Closed", "#94a3b8"),
}
PAST_KINDS = ("merged", "closed")
ROLES = {   # collision role: (legend label, stripe color); "dim" is every card without a role
    "same": ("Edits the same files", "#f87171"),
    "imports": ("Imports your files", "#facc15"),
    "mine": ("Your task", "#67d4f5"),
    "dim": ("Unrelated", "#4b5563"),
}
AVATAR_COLORS = ["#f9a8d4", "#93c5fd", "#86efac", "#fcd34d", "#c4b5fd", "#fdba74"]


@dataclass
class Bar:
    card_id: str
    kind: str
    title: str
    subtitle: str
    people: list
    start: date
    end: date            # last day drawn
    ongoing: bool        # no planned end: `end` is only OPEN_DAYS after the start, or today
    url: str = ""
    row: int = 0
    resizable: bool = False   # my own task: its ends can be dragged


def _day(text):
    try:
        return date.fromisoformat(text[:10])
    except (TypeError, ValueError):
        return None


def plan_task(card, tasks):
    """The PLAN.md task for a card: the one naming its branch, else its issue. A branch whose issue
    is closed is not linked to it by the card (only open issues are), so its name is read here."""
    by_branch = next((t for t in tasks if t.branch and t.branch == card.branch), None)
    issue = card.issue or (issue_in_branch_name(card.branch) if card.branch else None)
    return by_branch or next((t for t in tasks if issue and t.issue == issue), None)


def bars(cards, today, first_commit=None, plan_tasks=(), issue_titles=None, order=()):
    """Bars for the cards, one row each.

    `order`: card ids in the order the user dragged them into (see pack()).
    `first_commit`: {sha: "YYYY-MM-DD"} (repo_scan.commit_dates) for each card's first commit;
    `plan_tasks`: plan.Task list from PLAN.md; `issue_titles`: {number: title} of open issues.
    The user's own draft is not drawn here.
    """
    first_commit, issue_titles = first_commit or {}, issue_titles or {}
    result = []
    for c in cards:
        if c.kind not in KINDS:
            continue
        if c.kind in ("pr", "branch"):
            start = _day(first_commit.get(c.commits[0], "")) if c.commits else None
        elif c.kind == "planned":
            start = _day(c.since)
        else:
            start = None             # assigned only: nothing has happened yet
        start = min(start or today, today)

        task = plan_task(c, plan_tasks)
        late = ""
        if task and task.closed and c.kind in ("pr", "branch"):
            # The issue is done, the branch is not merged yet: the bar ends where the issue did.
            end, ongoing = max(task.closed, start), False
            late = f"issue closed {task.closed:%m/%d}"
        elif task and task.end_set and task.end >= today:
            end, ongoing = task.end, False
        else:
            end, ongoing = max(start + timedelta(days=OPEN_DAYS - 1), today), True
            if task and task.end_set:
                late = f"target {task.end:%m/%d} passed"

        title = issue_titles.get(c.issue) or c.title
        if c.issue:
            title = f"#{c.issue} {title}"
        elif task:
            title = f"{task.id} {task.title}"       # a branch named in PLAN.md: its task says what it is
        elif c.kind == "branch":
            title = "No linked issue"
        sub = {
            "pr": f"PR #{c.pr} · {c.branch}",
            "branch": c.branch,
            "planned": f"claimed {start:%m/%d}",
            "unknown": "assigned · files unknown",
        }[c.kind]
        people = [p.strip() for p in c.author.split(",") if p.strip()]
        result.append(Bar(c.id, c.kind, title, " · ".join(x for x in (sub, late) if x), people,
                          start, end, ongoing, c.url))
    return pack(result, order)


def plan_bars(tasks, status, cards, today):
    """Bars for PLAN.md tasks that no card shows: not started, not done and their issue not closed.

    `status`: plan.statuses(). A task that has a branch, PR, claim or assignment is drawn as that card.
    """
    shown = {t.id for c in cards if (t := plan_task(c, tasks))}
    result = []
    for t in tasks:
        if t.id in shown or t.closed or status.get(t.id) not in ("not started", "waiting"):
            continue
        end, ongoing = (t.end, False) if t.end_set else (max(t.end, today), True)
        title = f"{t.id} {t.title}"
        sub = "planned · " + (f"after {', '.join(t.after)}" if status.get(t.id) == "waiting" else "not started")
        if t.end_set and t.end < today:
            sub += f" · target {t.end:%m/%d} passed"
            end, ongoing = today, True
        result.append(Bar(f"plan:{t.id}", "plantask", title, sub,
                          [p.strip() for p in t.owner.split(",") if p.strip()], t.start, end, ongoing))
    return result


def draft_dates(today, dates=None):
    """(start, end) of my own task: `dates` as I dragged them, kept within the rules (it starts
    today at the earliest, and ends on or after its start), else from today for OPEN_DAYS."""
    if not dates:
        return today, today + timedelta(days=OPEN_DAYS - 1)
    start = max(dates[0], today)
    return start, max(dates[1], start)


def my_bar(title, subtitle, person, today, dates=None):
    """The user's own task, not started yet: from today for OPEN_DAYS, or the days it was dragged
    to (`dates`, see draft_dates()); drawn below everyone else."""
    start, end = draft_dates(today, dates)
    return Bar("draft", "mine", title, subtitle, [person], start, end, not dates, resizable=True)


def move(all_bars, dragged, index):
    """The draggable card ids from top to bottom, with `dragged` taken out and put back at `index`
    (the cards in between shift by one): the order for pack() after the user drops a card there.
    An unknown id changes nothing."""
    ids = [b.card_id for b in sorted(all_bars, key=lambda b: b.row) if movable(b)]
    if dragged in ids and isinstance(index, int):
        ids.remove(dragged)
        ids.insert(max(0, min(index, len(ids))), dragged)
    return ids


def movable(bar):
    """In-flight work and the user's own task own a row and can be dragged to another; finished
    bars only fill free space (with_past())."""
    return bar.kind not in PAST_KINDS and (bar.kind in KINDS or bar.kind == "mine")


def with_mine(all_bars, mine, order=()):
    """`all_bars` (packed in-flight work) and `mine`: on a row of its own at the bottom, or where the
    user dragged it (its id in `order`, see move())."""
    if mine.card_id in order:
        return pack([*all_bars, mine], order)
    mine.row = max((b.row for b in all_bars), default=-1) + 1
    return [*all_bars, mine]


def past_bars(items, today, plan_tasks=()):
    """Bars for finished work, from github.closed_work() or repo_scan.merged_work().

    Each item: {"id", "kind" ("merged" or "closed"), "title", "subtitle", "people", "start", "end"
    ("YYYY-MM-DD"), "url", "branch"}. A branch named in PLAN.md takes its task's title. Work that
    ended before the HISTORY_DAYS window is left out. Rows are given by with_past().
    """
    oldest = today - timedelta(days=HISTORY_DAYS)
    result = []
    for item in items:
        end = _day(item.get("end", ""))
        if item.get("kind") not in PAST_KINDS or not end or end < oldest:
            continue
        end = min(end, today)
        start = min(_day(item.get("start", "")) or end, end)
        title = item.get("title") or ""
        task = next((t for t in plan_tasks if t.branch and t.branch == item.get("branch")), None)
        if task:
            title = f"{task.id} {task.title}"
        result.append(Bar(item["id"], item["kind"], title, item.get("subtitle", ""),
                          list(item.get("people") or []), start, end, False, item.get("url", "")))
    return sorted(result, key=lambda b: (-b.end.toordinal(), b.card_id))


def first_day(all_bars, today):
    """The chart's first day: DAYS_BEFORE back, or earlier to the first bar, but at most HISTORY_DAYS."""
    earliest = min([b.start for b in all_bars] + [today - timedelta(days=DAYS_BEFORE)])
    return max(earliest, today - timedelta(days=HISTORY_DAYS))


def _span(bar, start_day):
    """(first, last) day a bar takes on the chart, MIN_COLUMNS wide at least."""
    first = max(bar.start, start_day)
    return first, max(bar.end, first + timedelta(days=MIN_COLUMNS - 1))


def with_past(in_flight, past, today):
    """`in_flight` (packed) and `past` in the free part of its rows, or in new rows below.

    In-flight bars keep their rows. Each finished bar, newest first, goes in the first row where it
    overlaps nothing, with a free day between bars, so a row reads as one person's lane only by chance.
    """
    start_day = first_day([*in_flight, *past], today)
    rows = {}
    for b in in_flight:
        rows.setdefault(b.row, []).append(_span(b, start_day))
    for b in past:
        first, last = _span(b, start_day)
        row = next((r for r in sorted(rows) if all(last + timedelta(days=1) < a or first > z + timedelta(days=1)
                                                   for a, z in rows[r])), max(rows, default=-1) + 1)
        rows.setdefault(row, []).append((first, last))
        b.row = row
    return [*in_flight, *past]


def last_day(all_bars, today):
    """The chart's last day: DAYS_AFTER after today, or later to the end of planned work, and
    DAYS_AFTER past my own task's end so that it can be dragged further; at most HISTORY_DAYS ahead."""
    ends = [today + timedelta(days=DAYS_AFTER)]
    ends += [b.end + timedelta(days=DAYS_AFTER if b.resizable else 0) for b in all_bars
             if b.kind not in PAST_KINDS and not b.ongoing]
    return min(max(ends), today + timedelta(days=HISTORY_DAYS))


def columns(bar, today, start_day=None, end_day=None):
    """(first, last) column of a bar on the chart, both inclusive; column 0 is `start_day`.

    `start_day` defaults to DAYS_BEFORE before today, `end_day` (the chart's last day) to DAYS_AFTER
    after it. Every bar is at least MIN_COLUMNS wide so its title fits, even when that runs a little
    past its end.
    """
    first_day = start_day or today - timedelta(days=DAYS_BEFORE)
    last_col = ((end_day or today + timedelta(days=DAYS_AFTER)) - first_day).days
    first = max((bar.start - first_day).days, 0)
    last = (bar.end - first_day).days
    last = max(last, first + MIN_COLUMNS - 1)
    return first, min(last, last_col)


def pack(all_bars, order=()):
    """One row per bar: the ones in `order` (card ids, as the user dragged them) first and in that
    order, then the rest, earliest start first.

    Bars do not share a row: almost every bar is work in flight, so it starts today or earlier and
    runs to today or later, and all of them cross today. A planned task can lie ahead, but keeps a
    row of its own all the same, so that it can be found and dragged.
    """
    rank = {card_id: i for i, card_id in enumerate(order)}
    ordered = sorted(all_bars, key=lambda b: (b.card_id not in rank, rank.get(b.card_id, 0), b.start, b.card_id))
    for row, bar in enumerate(ordered):
        bar.row = row
    return ordered


def initials(name):
    """Two letters for an avatar: "Hans Liao" -> "HL", "hansliao2015" -> "HA", "vv-chang" -> "VC"."""
    words = [w for w in re.split(r"[\s._-]+", name) if w]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    letters = re.sub(r"[^A-Za-z]", "", name) or name or "?"
    return letters[:2].upper()


def _avatar(name):
    color = AVATAR_COLORS[int(md5(name.lower().encode()).hexdigest(), 16) % len(AVATAR_COLORS)]
    return f'<span class="imt-av" style="background:{color}" title="{escape(name)}">{escape(initials(name))}</span>'


def legend(kinds):
    """Legend items for the kinds that are on the chart, in KINDS order."""
    return "".join(f'<span class="imt-key"><i style="background:{color}"></i>{label}</span>'
                   for kind, (label, color) in KINDS.items() if kind in kinds)


def role_legend():
    """Legend while the user's task is drawn: what red, yellow, dashed and dimmed mean."""
    return "".join(f'<span class="imt-key"><i class="imt-key-{role}" style="background:{color}"></i>{label}</span>'
                   for role, (label, color) in ROLES.items())


def html(all_bars, today, roles=None, fresh=()):
    """The chart's markup (its CSS is CSS, a separate string).

    `roles`: {card id: (role, badge)} with role "same", "imports" or "mine" (ROLES); when given,
    every other in-flight card is dimmed. Finished work is always greyed out. `fresh`: card ids
    that just started or were merged (live.changes()), drawn with a glow. Each card carries
    data-id, and data-url when it has a GitHub page; my own task also data-from and data-to, its
    days. The chart is one column per day from first_day() (data-first-day) to last_day();
    data-today is today's column, which timeline_board scrolls to.
    """
    start_day = first_day(all_bars, today)
    end_day = last_day(all_bars, today)
    n = (end_day - start_day).days + 1
    days = "".join(
        f'<div class="imt-day{" imt-today" if d == today else ""}"><span>{d:%a},</span> <b>{d.day}</b></div>'
        for d in (start_day + timedelta(days=i) for i in range(n)))
    rows = max((b.row for b in all_bars), default=-1) + 1
    body = []
    for b in all_bars:
        first, last = columns(b, today, start_day, end_day)
        span = last - first + 1
        style = f"left:{100 * first / n:.4f}%;width:{100 * span / n:.4f}%;top:{b.row * ROW_H + 16}px"
        classes = ["imt-bar", f"imt-{b.kind}"]
        past = b.kind in PAST_KINDS
        role, badge = ("", "") if past else (roles or {}).get(b.card_id, ("dim" if roles is not None else "", ""))
        if past:
            classes.append("imt-past")
        if role:
            classes.append(f"imt-{role}")
        stripe = ROLES[role][1] if role else KINDS.get(b.kind, ("", ROLES["mine"][1]))[1]
        if b.card_id in fresh:
            classes.append("imt-fresh")
        if b.start < start_day:
            classes.append("imt-clip-left")
        tip = f"{b.title}\n{b.subtitle}\n{', '.join(b.people)}"
        if past:
            tip += f"\n{b.start:%m/%d} → {b.end:%m/%d}"
        else:
            tip += "\nStill open: no planned end" if b.ongoing else f"\nPlanned end {b.end:%m/%d}"
        if b.url:
            tip += "\nDouble-click to open on GitHub"
        url = f' data-url="{escape(b.url)}"' if b.url.startswith("https://github.com/") else ""
        # My own task: a handle on each end moves its start or end by whole days (timeline_board.js).
        handles, dates = "", ""
        if b.resizable:
            tip += "\nDrag either end to change its days"
            dates = f' data-from="{b.start.isoformat()}" data-to="{b.end.isoformat()}"'
            handles = ('<span class="imt-handle imt-handle-start" data-edge="start" title="Drag to change the start"></span>'
                       '<span class="imt-handle imt-handle-end" data-edge="end" title="Drag to change the end"></span>')
        body.append(
            f'<div class="{" ".join(classes)}" data-id="{escape(b.card_id)}"{url}'
            + (f' data-row="{b.row}"' if movable(b) else "") + f'{dates} style="{style}" '
            f'title="{escape(tip)}">{handles}'
            f'<span class="imt-stripe" style="background:{stripe}"></span>'
            f'<span class="imt-avs">{"".join(_avatar(p) for p in b.people[:3])}</span>'
            f'<span class="imt-text"><span class="imt-title">{escape(b.title)}</span>'
            f'<span class="imt-sub">{escape(b.subtitle)}</span></span>'
            + (f'<span class="imt-badge">{escape(badge)}</span>' if badge else "") + '</div>')
    if not all_bars:
        body.append('<div class="imt-empty">Nobody has an open PR, a branch or a claimed issue yet.</div>')
    height = max(rows, 2) * ROW_H + 32
    today_col = (today - start_day).days
    today_left = 100 * (today_col + 0.5) / n
    # The days are a header of their own, outside the scrolling box, so that they can stick to the top
    # of the page (a sticky element inside a box with overflow sticks to that box, not the page);
    # timeline_board moves them sideways with the chart.
    return (f'<div class="imt-head"><div class="imt-days-clip">'
            f'<div class="imt imt-days" style="--n:{n}">{days}</div></div></div>'
            f'<div class="imt-scroll"><div class="imt" style="--n:{n}" data-today="{today_col}" '
            f'data-first-day="{start_day.isoformat()}" '
            f'data-row-h="{ROW_H}">'
            f'<div class="imt-body" style="height:{height}px">'
            f'<div class="imt-now" style="left:{today_left:.4f}%"></div>{"".join(body)}</div></div></div>')


# The buttons that move the chart, next to Add Task (app.py draws them with st.html, styled by
# layout.CSS); timeline_board.js listens for their clicks.
NAV = ('<div class="im-nav">'
       '<button type="button" data-imt-go="-7" title="A week back">chevron_left</button>'
       '<button type="button" class="im-nav-today" data-imt-go="today">Today</button>'
       '<button type="button" data-imt-go="7" title="A week ahead">chevron_right</button></div>')


# Plain CSS: timeline_board puts it in the component; STYLE wraps it for st.html (the legend).
CSS = """
/* Stays under the page's fixed top bar (layout.CSS, 64px) while the chart is scrolled past. */
.imt-head { position: sticky; top: 64px; z-index: 5; background: #0e121a; padding-top: 6px; }
.imt-days-clip { overflow: hidden; cursor: grab; }
/* One column per day; timeline_board sets --col so about DAYS_BEFORE + DAYS_AFTER + 1 days fit. */
.imt-scroll { overflow-x: auto; overflow-y: hidden; cursor: grab; scrollbar-width: thin;
  scrollbar-color: #262d3a transparent; }
.imt-dragging .imt-scroll, .imt-dragging .imt-days-clip { cursor: grabbing; }
.imt { width: calc(var(--n) * var(--col, 100px)); --line: #1c2230; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  color: #e6edf3; user-select: none; }
.imt.imt-days { display: grid; grid-template-columns: repeat(var(--n), 1fr); align-items: center;
  border-bottom: 1px solid var(--line); padding: 10px 0 14px; }
.imt-day { justify-self: center; padding: 6px 14px; border-radius: 999px; color: #9aa4b2;
  font-size: 15px; white-space: nowrap; }
.imt-day b { color: #e6edf3; font-size: 18px; font-weight: 600; }
.imt-today { background: #67d4f5; color: #0b1220; }
.imt-today b { color: #0b1220; }
.imt-body { position: relative; overflow: hidden;
  background-image: linear-gradient(to right, var(--line) 1px, transparent 1px);
  background-size: calc(100% / var(--n)) 100%; }
.imt-now { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: #67d4f5;
  opacity: 0.8; z-index: 1; }
.imt-bar { position: absolute; z-index: 2; box-sizing: border-box; height: """ + str(CARD_H) + """px;
  display: flex; align-items: center; gap: 12px; padding: 0 14px; overflow: hidden;
  background: #161b24; border: 1px solid #262d3a; border-radius: 8px; color: inherit;
  text-decoration: none; }
.imt-bar[data-id] { cursor: pointer; }
/* Dragging a card up or down (timeline_board.js): it follows the pointer and the others slide
   out of its way to show where it will land. */
.imt-bar[data-row] { transition: top 0.2s ease; }
.imt-bar.imt-lifted { z-index: 6; transition: none; cursor: grabbing; opacity: 1;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.55); }

.imt-bar:hover { border-color: #3b4558; background: #1a202b; }
.imt-same { background: #2a1519; border-color: #7f2d34; }
.imt-same:hover { background: #321a1f; border-color: #a33a43; }
.imt-imports { background: #29230f; border-color: #6b5a14; }
.imt-imports:hover { background: #312a12; border-color: #8a7419; }
.imt-mine { background: #0f1f29; border: 1.5px dashed #67d4f5; }
.imt-mine:hover { background: #12262f; border-color: #67d4f5; }
.imt-dim { opacity: 0.35; }
.imt-fresh, .imt-fresh.imt-past { opacity: 1; animation: imt-glow 1.6s ease-in-out 4; }
@keyframes imt-glow { 0%, 100% { box-shadow: 0 0 0 0 rgba(103, 212, 245, 0); }
  50% { box-shadow: 0 0 0 4px rgba(103, 212, 245, 0.55), 0 0 18px rgba(103, 212, 245, 0.45); } }
.imt-past { opacity: 0.55; }
.imt-past:hover { opacity: 0.85; }
.imt-dim:hover { opacity: 0.7; }
.imt-badge { flex: none; margin-left: auto; padding: 3px 10px; border-radius: 6px; font-size: 13px;
  font-weight: 600; white-space: nowrap; }
.imt-same .imt-badge { background: #4a1d22; color: #fca5a5; }
.imt-imports .imt-badge { background: #4a3d0c; color: #fde047; }
.imt-mine .imt-badge { background: #164353; color: #67d4f5; }

.imt-clip-left { border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: 0; }
.imt-stripe { flex: none; width: 4px; height: 34px; border-radius: 2px; }
.imt-avs { flex: none; display: flex; }
.imt-av { width: 28px; height: 28px; border-radius: 50%; margin-left: -6px; border: 2px solid #161b24;
  display: inline-flex; align-items: center; justify-content: center; color: #1f2430;
  font-size: 11px; font-weight: 700; }
.imt-av:first-child { margin-left: 0; }
.imt-text { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.imt-title { font-size: 15px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.imt-sub { font: 13px ui-monospace, SFMono-Regular, Menlo, monospace; color: #9aa4b2;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.imt-empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  color: #9aa4b2; }
.imt-key { display: inline-flex; align-items: center; gap: 6px; margin-left: 16px; color: #c3cad5;
  font-size: 14px; white-space: nowrap; }
.imt-key i { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
/* My task's ends (timeline_board.js): wide enough to grab, a resize cursor, a bright line on hover. */
.imt-handle { position: absolute; top: 0; bottom: 0; width: 10px; z-index: 3; cursor: ew-resize; }
.imt-handle-start { left: 0; }
.imt-handle-end { right: 0; }
.imt-handle::after { content: ""; position: absolute; top: 14px; bottom: 14px; left: 4px; width: 2px;
  border-radius: 1px; background: #67d4f5; opacity: 0; transition: opacity 0.15s; }
.imt-bar:hover .imt-handle::after, .imt-resizing .imt-handle::after { opacity: 0.9; }
.imt-bar.imt-resizing { z-index: 6; transition: none; box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45); }
.imt-key i.imt-key-mine { background: transparent !important; border: 1.5px dashed #67d4f5; box-sizing: border-box; }
"""
STYLE = "<style>" + CSS + "</style>"

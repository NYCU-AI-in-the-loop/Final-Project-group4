"""What a timeline card is: its hover card (UI_ref H1, H2) and its details panel (D1-D3).

info() gathers it from facts the page already has: the card or PLAN.md task behind a bar, open
issues and PRs, other people's work on the same files, and my task's collision with it. Nothing
here comes from the AI, except files that a "Predict files" click guessed for an issue whose files
are unknown (`guess`): those are marked as a guess and never written anywhere.

hover_html() draws the hover card; app.py draws the panel from the same Info with head_html(),
collisions_html() and files_html(). Every text is escaped: titles, descriptions, names and branch
names come from other people.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from hashlib import md5
from html import escape

from . import file_tree
from .diagram import Card

BADGES = {   # bar kind: (badge, CSS tone)
    "pr": ("Open PR", "pr"),
    "branch": ("Branch", "branch"),
    "planned": ("Claimed issue", "planned"),
    "unknown": ("Assigned issue", "planned"),
    "plantask": ("Planned task", "plantask"),
    "merged": ("Merged", "past"),
    "closed": ("Closed", "past"),
    "mine": ("Your task", "pr"),
}
FINISHED = ("merged", "closed")
HOVER_TEXT = 220          # characters of the description on the hover card
PANEL_TEXT = 6000         # characters of the description in the panel
FOLDER_FILES = 12         # files shown per folder in the panel before "+ N more"
AVATAR_COLORS = ["#f9a8d4", "#93c5fd", "#86efac", "#fcd34d", "#c4b5fd", "#fdba74"]


@dataclass
class Collision:
    label: str             # "#27 Fix items pagination", a branch name, "T3 ...", or "Your task"
    author: str
    files: list            # shared files; empty: the same issue
    mono: bool = False     # the label is a branch name
    level: str = "direct"  # "indirect": it edits files that import the other's


@dataclass
class Info:
    card_id: str
    kind: str
    badges: list           # [(text, tone)]
    number: int            # issue number shown before the title, or 0
    title: str
    mono_title: bool       # the title is a branch name (a branch with no issue)
    people: list
    status: str            # "In progress", "PR #47 open", "Claimed 12/19"...
    branch: str
    when: str              # "Since 12/19, no planned end", "12/19 → 12/23"
    links: list            # [(label, url)]: GitHub pages only
    description: str = ""
    description_label: str = ""      # "Issue description", "PR description"
    commit: tuple = ()               # (subject, "MM/DD"): latest commit of a branch with no issue
    collisions: list = field(default_factory=list)
    files: list = field(default_factory=list)
    files_known: bool = True         # False: assigned, nobody listed files (no claim, no commits)
    guessed: bool = False            # files from "Predict files": the AI's guess, not the owner's
    finished: bool = False           # merged or closed: its files are not read

    @property
    def hot(self):
        """Files that collide with someone's work, drawn red."""
        return {f for c in self.collisions for f in c.files}


def _day(d):
    return f"{d:%m/%d}" if isinstance(d, date) else ""


def task_card(task):
    """A PLAN.md task that no branch, PR or issue shows yet, as a card: its files are the ones
    PLAN.md lists, so other work can collide with it."""
    return Card(id=f"plan:{task.id}", kind="plantask", title=f"{task.id} {task.title}", author=task.owner,
                files=list(task.files), issue=task.issue)


def label_of(card, issues):
    """How other work is named in a collision: "#27 Fix pagination", a task, or its branch name."""
    if card.issue:
        title = (issues.get(card.issue) or {}).get("title") or card.title
        return f"#{card.issue} {title}", False
    if card.kind == "plantask":
        return card.title, False
    return card.branch or card.id.split(":", 1)[-1], True


def collisions(card, overlaps, issues, hit=None, me=""):
    """[Collision]: my task first (`hit`: (level, files) from diagram.collisions()), then other
    people's work (`overlaps`: diagram.overlaps())."""
    found = []
    if hit:
        found.append(Collision("Your task", me or "you", list(hit[1]), level=hit[0]))
    for other, shared in overlaps:
        label, mono = label_of(other, issues)
        found.append(Collision(label, other.author, list(shared), mono))
    return found


def info(bar, card=None, task=None, issues=None, prs=None, found=(), commit=(), guess=None,
         repo_url=""):
    """Info for one bar of the timeline.

    `card`: the diagram.Card behind it (None for a PLAN.md task or finished work); `task`: its PLAN.md
    task; `issues`/`prs`: {number: GitHub dict} of open ones; `found`: collisions(); `commit`:
    (subject, "MM/DD") of the branch's latest commit; `guess`: files the AI predicted for an issue
    whose files are unknown; `repo_url`: "https://github.com/owner/name", or "" for a local repository.
    """
    issues, prs = issues or {}, prs or {}
    kind = bar.kind
    number = (card.issue if card else 0) or (task.issue if task else 0)
    title = bar.title
    if number and title.startswith(f"#{number} "):
        title = title[len(f"#{number} "):]
    badges = [BADGES.get(kind, (kind, "past"))]
    mono = False
    branch = card.branch if card else (task.branch if task else "")
    if kind == "branch" and not number and not task:
        title, mono = branch or title, True
        badges.append(("No linked issue", "muted"))

    status = {
        "pr": f"PR #{card.pr} open" if card and card.pr else "PR open",
        "branch": "In progress",
        "planned": "Claimed",
        "unknown": "Assigned",
        "plantask": "Planned",
        "merged": "Merged",
        "closed": "Closed",
        "mine": "Not started",
    }.get(kind, "")
    if kind in FINISHED or not bar.ongoing:
        when = f"{_day(bar.start)} → {_day(bar.end)}"
    elif kind == "unknown":
        when = "no planned end"
    else:
        when = f"Since {_day(bar.start)}, no planned end"
    if kind == "planned":
        status = f"Claimed {_day(bar.start)}"
        when = "no planned end" if bar.ongoing else f"until {_day(bar.end)}"

    links = []
    issue = issues.get(number)
    if issue and str(issue.get("url", "")).startswith("https://github.com/"):
        links.append((f"Open issue #{number}", issue["url"]))
    pr = prs.get(card.pr) if card and card.pr else None
    if pr and str(pr.get("url", "")).startswith("https://github.com/"):
        links.append(("Open PR", pr["url"]))
    elif kind == "branch" and branch and repo_url.startswith("https://github.com/"):
        links.append(("Open branch on GitHub", f"{repo_url}/tree/{branch}"))
    if not links and bar.url.startswith("https://github.com/"):
        links.append(("Open on GitHub", bar.url))

    description, label = "", ""
    if issue and (issue.get("body") or "").strip():
        description, label = issue["body"].strip(), "Issue description"
    elif pr and (pr.get("body") or "").strip():
        description, label = pr["body"].strip(), "PR description"
    elif task and task.description:
        description, label = task.description, "Task description"

    files = list(card.files) if card else list(task.files) if task else []
    known = not (card and card.kind == "unknown" and not card.files)
    guessed = not known and guess is not None
    if guessed:
        files, known = list(guess), True
    if not known:
        badges.append(("Files unknown", "info"))
    return Info(bar.card_id, kind, badges, number, title, mono, list(bar.people), status, branch, when,
                links, description, label, tuple(commit), list(found), files, known, guessed,
                kind in FINISHED)


# --- Drawing --------------------------------------------------------------------------------------

def initials(name):
    """Two letters for an avatar: "vv-chang" -> "VC" (as timeline.initials())."""
    words = [w for w in re.split(r"[\s._-]+", name) if w]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return (re.sub(r"[^A-Za-z]", "", name) or name or "?")[:2].upper()


def avatar(name):
    color = AVATAR_COLORS[int(md5(name.lower().encode()).hexdigest(), 16) % len(AVATAR_COLORS)]
    return f'<span class="imd-av" style="background:{color}">{escape(initials(name))}</span>'


def plain(text, limit):
    """Markdown as one line of plain text, cut at `limit` characters: for the hover card."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(?:#+|[-*+]\s+\[[ xX]\]|[-*+>]|\d+\.)\s*", "", text, flags=re.M)
    text = re.sub(r"[`*_~]", "", text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def folders_text(files):
    """"in impactmap/, tests/ and the root": where the files are."""
    names = [folder or "the root" for folder, _ in file_tree.groups(files)]
    names = sorted(names, key=lambda n: n == "the root")
    if len(names) > 3:
        names = names[:2] + [f"{len(names) - 2} more folders"]
    return "in " + (names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1])


def _badges(item):
    return "".join(f'<span class="imd-pill imd-{tone}">{escape(text)}</span>' for text, tone in item.badges)


def _title(item, cls):
    if item.mono_title:
        return f'<div class="{cls} imd-mono">{escape(item.title)}</div>'
    number = f'<span class="imd-num">#{item.number}</span> ' if item.number else ""
    return f'<div class="{cls}">{number}{escape(item.title)}</div>'


def _people(item):
    people = item.people or ["nobody"]
    return f'{avatar(people[0])}<span>{escape(", ".join(people))}</span>'


def _chips(files, hot, limit=None):
    """Files as chips, red when in `hot`. `files`: paths, or (path, name shown) pairs."""
    pairs = [f if isinstance(f, tuple) else (f, f) for f in files]
    shown = pairs if limit is None else pairs[:limit]
    more = len(pairs) - len(shown)
    return ("".join(f'<code class="imd-chip{" imd-hot" if path in hot else ""}" title="{escape(path)}">'
                    f'{escape(name)}</code>' for path, name in shown)
            + (f'<span class="imd-more">+{more} more</span>' if more > 0 else ""))


def hover_html(item):
    """The hover card (H1, H2): what it is, who, when, a short description, its first collision or
    why none can be checked, and where its files are."""
    level = "same" if any(c.level == "direct" for c in item.collisions) else "near"
    parts = [f'<div class="imd-badges">{_badges(item)}'
             + (f'<span class="imd-status">{escape(item.status)}</span>' if item.kind in ("branch", "pr") else "")
             + '</div>', _title(item, "imd-hc-title")]
    meta = [escape(item.status)] if item.kind not in ("branch", "pr") else []
    if item.kind == "pr" and item.branch:
        meta.append(f'<span class="imd-mono">{escape(item.branch)}</span>')
    parts.append(f'<div class="imd-meta">{_people(item)}'
                 + "".join(f"<span>·</span><span>{m}</span>" for m in meta) + "</div>")
    parts.append(f'<div class="imd-when">{escape(item.when)}</div>')
    if item.description:
        parts.append(f'<div class="imd-hc-desc">{escape(plain(item.description, HOVER_TEXT))}</div>')
    elif item.commit:
        parts.append(f'<div class="imd-hc-desc">Latest commit: “{escape(item.commit[0])}” · {escape(item.commit[1])}</div>')
    if item.collisions:
        first = item.collisions[0]
        who = f"{first.label} ({first.author})" if first.label != "Your task" else "your task"
        what = "Imports the files of" if first.level == "indirect" else "Collides with"
        more = len(item.collisions) - 1
        parts.append(f'<div class="imd-box imd-{level}"><div class="imd-box-head">{what} {escape(who)}</div>'
                     + (f'<div class="imd-chips">{_chips(first.files, set(first.files), 4)}</div>' if first.files
                        else '<div class="imd-note">Works on the same issue</div>')
                     + (f'<div class="imd-note">and {more} more</div>' if more else "") + "</div>")
    elif not item.files_known:
        parts.append('<div class="imd-box imd-info">No claim comment or commits yet, so we can\'t check '
                     'this one for collisions.</div>')
    if item.files and item.files_known:
        n = len(item.files)
        parts.append(f'<div class="imd-hc-files"><b>{n} file{"s" if n != 1 else ""}</b> '
                     f'{escape(folders_text(item.files))}'
                     + (" · AI guess" if item.guessed else "") + "</div>")
    foot = "Click for details" + (" · Double-click to open on GitHub" if item.links else "")
    parts.append(f'<div class="imd-hc-foot">{foot}</div>')
    return '<div class="imd imd-hc">' + "".join(parts) + "</div>"


def head_html(item):
    """The panel's header (D1-D3): badges, title, who and when, links to GitHub."""
    meta = [escape(item.status)]
    if item.kind == "pr" and item.branch:
        meta.append(f'<span class="imd-mono">{escape(item.branch)}</span>')
    meta.append(escape(item.when[0].upper() + item.when[1:]) if item.when else "")
    links = "".join(f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(label)} ↗</a>'
                    for label, url in item.links)
    return (f'<div class="imd imd-head"><div class="imd-badges">{_badges(item)}</div>'
            + _title(item, "imd-title")
            + f'<div class="imd-meta">{_people(item)}'
            + "".join(f"<span>·</span><span>{m}</span>" for m in meta if m) + "</div>"
            + (f'<div class="imd-links">{links}</div>' if links else "") + "</div>")


def collisions_html(item):
    """Red box (D1): the work that collides with this card, each with its shared files; green (D2):
    nothing does. None for finished work or unknown files: there is nothing to check."""
    if item.finished or not item.files_known:
        return ""
    if not item.collisions:
        return ('<div class="imd imd-box imd-ok">✓ No collisions. Nobody else is editing these files.</div>')
    kinds = {"branch" if c.mono else "work" for c in item.collisions}
    n = len(item.collisions)
    noun = ("branch" if n == 1 else "branches") if kinds == {"branch"} else ("piece of work" if n == 1 else "pieces of work")
    level = "same" if any(c.level == "direct" for c in item.collisions) else "near"
    rows = "".join(
        f'<div class="imd-hit"><div><span class="{"imd-mono" if c.mono else "imd-hit-name"}">{escape(c.label)}</span>'
        f' · {escape(c.author)}'
        + (' <span class="imd-note">imports these files</span>' if c.level == "indirect" else "") + "</div>"
        + (f'<div class="imd-chips">{_chips(c.files, set(c.files))}</div>' if c.files
           else '<div class="imd-note">Works on the same issue</div>') + "</div>"
        for c in item.collisions)
    return (f'<div class="imd imd-box imd-{level}"><div class="imd-box-head">⚠ Collides with {n} {noun}</div>'
            f'{rows}</div>')


def files_html(item):
    """FILES · N (D1, D2): one ruled row per folder, its files as chips, red where they collide."""
    # Chips show the path below the folder, as the checklist does; the full path is on hover.
    rows = "".join(
        f'<div class="imd-frow"><div class="imd-folder">{escape(folder or "(root)")}</div>'
        f'<div class="imd-chips">{_chips(shown, item.hot, FOLDER_FILES)}</div></div>'
        for folder, shown in file_tree.groups(item.files))
    guess = ' <span class="imd-note">· AI guess, not confirmed by its owner</span>' if item.guessed else ""
    return (f'<div class="imd"><div class="imd-label">Files · {len(item.files)}{guess}</div>'
            f'<div class="imd-files">{rows}</div></div>')


# Plain CSS for the hover card and the panel: in the timeline component (timeline.CSS) and on the
# page (layout.CSS). Nothing that looks like a tag may appear in it (see layout.CSS).
CSS = """
.imd { font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; color: #e6edf3;
  font-size: 15px; line-height: 1.5; }
.imd-mono, .imd code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.imd-badges { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.imd-pill { padding: 2px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600; }
.imd-pr { background: #12394a; color: #67d4f5; }
.imd-branch { background: #2e2550; color: #c4b5fd; }
.imd-planned { background: #10392b; color: #6ee7b7; }
.imd-plantask { background: #3d1d45; color: #f0abfc; }
.imd-past { background: #262d3a; color: #c3cad5; }
.imd-muted { background: #1f2532; color: #c3cad5; }
.imd-info { background: #13263f; color: #93c5fd; }
.imd-status { font-size: 13px; font-weight: 600; color: #c3cad5; }
.imd-num { color: #8b95a5; }
.imd-av { width: 26px; height: 26px; flex: none; border-radius: 50%; display: inline-flex; align-items: center;
  justify-content: center; color: #1f2430; font-size: 10.5px; font-weight: 700; }
.imd-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; color: #c3cad5; font-size: 14.5px; }
.imd-when { color: #c3cad5; font-size: 14px; margin-top: 4px; }
.imd-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.imd-chip { padding: 2px 8px; border-radius: 4px; background: #1c2230; color: #e6edf3; font-size: 12.5px; }
.imd-chip.imd-hot { background: #4a1d22; color: #fca5a5; }
.imd-more, .imd-note { color: #9aa4b2; font-size: 13px; }
.imd-box { border-radius: 10px; padding: 12px 16px; font-size: 14.5px; }
.imd-box.imd-same { background: #2a1519; border: 1px solid #7f2d34; }
.imd-box.imd-near { background: #29230f; border: 1px solid #6b5a14; }
.imd-box.imd-info { background: #0f1b2b; border: 1px solid #1e3a5f; color: #cfe3ff; }
.imd-box.imd-ok { background: #0f2a20; border: 1px solid #1f6b4a; color: #6ee7b7; }
.imd-box-head { font-weight: 600; margin-bottom: 8px; }
.imd-same .imd-box-head { color: #fca5a5; }
.imd-near .imd-box-head { color: #fde047; }
/* The hover card (H1, H2): one floating card for the whole chart, filled and placed by timeline_board.js. */
.imd-float { position: fixed; z-index: 1000; width: 420px; max-width: calc(100vw - 16px);
  pointer-events: none; opacity: 0; transition: opacity 0.12s; }
.imd-float.imd-shown { opacity: 1; }
.imd-hc { background: #161b24; border: 1px solid #2c3444; border-radius: 12px; padding: 16px 20px 12px;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.55); display: flex; flex-direction: column; gap: 10px; }
.imd-hc-title { font-size: 18px; font-weight: 700; line-height: 1.35; }
.imd-hc .imd-when { margin-top: -6px; }
.imd-hc-desc { color: #e6edf3; font-size: 14.5px; }
.imd-hc-files { color: #c3cad5; font-size: 14px; }
.imd-hc-files b { color: #e6edf3; }
.imd-hc-foot { border-top: 1px solid #262d3a; padding-top: 10px; color: #9aa4b2; font-size: 13px; }
.imd-hc .imd-box-head { margin-bottom: 6px; }
/* The details panel (D1-D3). */
.imd-head { display: flex; flex-direction: column; gap: 12px; }
.imd-title { font-size: 23px; font-weight: 700; line-height: 1.3; }
.imd-title.imd-mono { font-size: 21px; }
.imd-links { display: flex; gap: 22px; }
.imd-links a { color: #67d4f5; text-decoration: none; font-weight: 500; }
.imd-hit { border-top: 1px solid #5a2a30; padding: 10px 0 2px; display: flex; flex-direction: column; gap: 8px; }
.imd-near .imd-hit { border-top-color: #5a4c14; }
.imd-label { font-size: 13px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
  color: #9aa4b2; margin-bottom: 10px; }
.imd-files { border-top: 1px solid #262d3a; }
.imd-frow { display: grid; grid-template-columns: 160px 1fr; gap: 12px; padding: 10px 0;
  border-bottom: 1px solid #262d3a; }
.imd-folder { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13.5px; color: #c3cad5;
  overflow-wrap: anywhere; }
"""

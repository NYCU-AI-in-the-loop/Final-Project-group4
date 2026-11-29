"""The team diagram's content: who is working on what, as cards on a git graph.

cards() gathers the facts (git branches, open PRs, issues, claim comments) into Card objects;
elements() turns cards into Cytoscape elements with fixed positions, so the git graph always
looks the same for the same repository state.

A card on the diagram shows only its branch name and issue number; everything else (title,
author, files, overlaps) is in its hover tip, and in the details panel when clicked.
"""
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import PurePosixPath

from . import repo_scan
from .github import link_issues

MAIN_COMMITS = 5      # commits of the base branch shown
MAX_DOTS = 3          # commits shown per branch; older ones collapse into "+N"
STEP = 60             # px between commits
LANE = 60             # px between rows
NODE_H = 32
MAX_TIP_FILES = 8
MIN_HEIGHT, MAX_HEIGHT = 320, 620   # px the rows need, at least; the board itself is larger
MAX_LABEL = 30        # characters on a card; the full name is in its hover tip

STATUS = {
    "pr": "PR open",
    "branch": "in progress",
    "planned": "planned",
    "unknown": "assigned, files unknown",
    "draft": "draft (only you)",
}
LANE_ORDER = ["draft", "pr", "branch", "planned", "unknown"]


@dataclass
class Card:
    id: str
    kind: str                 # a key of STATUS
    title: str
    author: str
    files: list
    issue: int = 0
    branch: str = ""          # branch name as people know it (a PR's head branch)
    pr: int = 0
    url: str = ""             # PR, else issue, on GitHub
    fork: str = ""            # base commit the branch started from ("" = not started)
    commits: list = field(default_factory=list)
    since: str = ""           # when the claim comment was last updated (ISO time)
    overlaps: dict = field(default_factory=dict)   # other card id -> shared files


def cards(repo, base, prs, issues, claims, branches):
    """One card per piece of in-flight work.

    `branches`: repo_scan.in_flight_branches(); `claims`: {issue number: Claim}.
    A branch linked to an issue represents that issue (its real diff wins over the claim);
    a claimed issue without a branch is "planned"; an assigned issue without either is "unknown".
    """
    pr_by_ref = {f"pr/{p['number']}": p for p in prs}
    pr_heads = {p["branch"] for p in prs}
    issue_url = {i["number"]: i["url"] for i in issues}
    links = link_issues([b.name for b in branches], prs, list(issue_url))
    result = []
    for b in branches:
        # A PR from this repository is also fetched as origin/<head>; keep only the PR.
        if b.name.startswith("origin/") and b.name.split("/", 1)[1] in pr_heads:
            continue
        pr = pr_by_ref.get(b.name)
        issue = links.get(b.name, 0)
        fork, commits = repo_scan.branch_commits(repo, base, b.name)
        result.append(Card(id=f"branch:{b.name}", kind="pr" if pr else "branch",
                           title=pr["title"] if pr else b.name, author=b.author, files=b.files,
                           issue=issue, branch=pr["branch"] if pr else b.name.removeprefix("origin/"),
                           pr=pr["number"] if pr else 0,
                           url=pr.get("url", "") if pr else issue_url.get(issue, ""),
                           fork=fork, commits=commits))

    started = {c.issue for c in result if c.issue}
    for issue in issues:
        n = issue["number"]
        if n in started:
            continue
        claim = claims.get(n)
        if claim:
            result.append(Card(id=f"issue:{n}", kind="planned", title=issue["title"], author=claim.user,
                               files=claim.files, issue=n, url=issue["url"], since=claim.updated_at))
        elif issue["assignees"]:
            result.append(Card(id=f"issue:{n}", kind="unknown", title=issue["title"],
                               author=", ".join(issue["assignees"]), files=[], issue=n, url=issue["url"]))
    find_overlaps(result)
    return result


def find_overlaps(all_cards):
    for a, b in combinations(all_cards, 2):
        shared = sorted(set(a.files) & set(b.files))
        if shared:
            a.overlaps[b.id] = shared
            b.overlaps[a.id] = shared


def work_label(card):
    """Short name of a piece of work: "#24" for an issue, else its branch name, or "your draft"."""
    if card.kind == "draft":
        return "your draft"
    return f"#{card.issue}" if card.issue else (card.branch or card.id.split(":", 1)[1])


def node_label(card):
    """What the diagram shows: the branch name and the issue number, nothing more."""
    if card.kind == "draft":
        return "your draft"
    if not card.branch:
        return f"#{card.issue}"
    issue = f"  #{card.issue}" if card.issue else ""
    room = MAX_LABEL - len(issue)
    branch = card.branch if len(card.branch) <= room else card.branch[:room - 1] + "…"
    return branch + issue


def card_tip(card, by_id):
    """Hover tip lines as (style, text); the browser renders them as plain text."""
    ref = " · ".join(x for x in (f"PR #{card.pr}" if card.pr else "", f"issue #{card.issue}" if card.issue else "",
                                 f"claimed {card.since[:10]}" if card.since else "") if x)
    lines = [("title", card.title), ("muted", f"{card.author} · {STATUS[card.kind]}")]
    if card.branch:
        lines.append(("file", card.branch))
    if ref:
        lines.append(("muted", ref))
    if card.files:
        lines.append(("head", f"Files ({len(card.files)})"))
        lines += [("file", f) for f in card.files[:MAX_TIP_FILES]]
        if len(card.files) > MAX_TIP_FILES:
            lines.append(("muted", f"+{len(card.files) - MAX_TIP_FILES} more"))
    elif card.kind == "unknown":
        lines.append(("muted", "Nobody has listed the files yet"))
    for other_id, shared in card.overlaps.items():
        other = by_id[other_id]
        lines.append(("warn", f"⚠ {work_label(other)} ({other.author}) also edits "
                      + ", ".join(PurePosixPath(f).name for f in shared)))
    hint = "Click for details" + (" · double-click to open on GitHub" if card.url else "")
    lines.append(("hint", hint))
    return lines


def commit_tip(info):
    if not info:
        return []
    return [("title", info["subject"]), ("muted", f"{info['short']} · {info['author']} · {info['when']}")]


def elements(main_commits, all_cards, commits=None):
    """Cytoscape elements (with positions) and the pixel height of the canvas.

    `commits`: repo_scan.commit_info() for the commits shown, used for their hover tips.
    """
    commits = commits or {}
    els = [{"data": {"id": "ref:base", "label": "main"}, "position": {"x": -40, "y": 0}, "classes": "ref"}]
    x_of = {}
    for i, sha in enumerate(main_commits):
        x_of[sha] = i * STEP
        els.append({"data": {"id": f"c:{sha}", "tip": commit_tip(commits.get(sha))},
                    "position": {"x": i * STEP, "y": 0}, "classes": "commit main"})
        if i:
            els.append({"data": {"source": f"c:{main_commits[i - 1]}", "target": f"c:{sha}"}, "classes": "main"})
    head_x = x_of[main_commits[-1]] if main_commits else 0
    card_left = head_x + STEP * (MAX_DOTS + 2)   # cards' left edges line up here

    ordered = sorted(all_cards, key=lambda c: (LANE_ORDER.index(c.kind), x_of.get(c.fork, -1), c.id))
    by_id = {c.id: c for c in all_cards}
    row_of = {c.id: row for row, c in enumerate(ordered, start=1)}
    labels = {c.id: node_label(c) for c in ordered}
    # One width for every card: right edges line up, so overlap arcs nest without crossing cards.
    w = 7.5 * max((len(t) for t in labels.values()), default=10) + 40
    for row, card in enumerate(ordered, start=1):
        y = row * LANE
        text = labels[card.id]
        els.append({"data": {"id": card.id, "label": text, "w": w, "tip": card_tip(card, by_id),
                             "url": card.url, "overlaps": list(card.overlaps)},
                    "position": {"x": card_left + w / 2, "y": y},
                    "classes": f"card {card.kind}" + (" conflict" if card.overlaps else "")})
        # The branch drops from the base commit it started from, then runs right along its row.
        if not card.commits:          # not started yet: a dashed branch from the newest base commit
            fork_sha = main_commits[-1] if main_commits else None
        elif card.fork in x_of:
            fork_sha = card.fork
        else:                         # forked before the shown commits: hang it under the oldest one
            fork_sha = main_commits[0] if main_commits else None
        fork_id = f"c:{fork_sha}" if fork_sha else "ref:base"
        fork_x = x_of.get(fork_sha, 0)
        future = "" if card.commits else " future"

        dots = [(f"{card.id}:{sha}", sha) for sha in card.commits[-MAX_DOTS:]]
        hidden = len(card.commits) - len(dots)
        if hidden:
            dots.insert(0, (f"{card.id}:more", None))
        previous = fork_id
        for k, (dot, sha) in enumerate(dots):
            more = sha is None
            data = {"id": dot, "label": f"+{hidden}"} if more else {"id": dot, "tip": commit_tip(commits.get(sha))}
            els.append({"data": data, "position": {"x": fork_x + STEP * (k + 1), "y": y},
                        "classes": "more" if more else "commit"})
            els.append({"data": {"source": previous, "target": dot}, "classes": "" if k else "fork"})
            previous = dot
        els.append({"data": {"source": previous, "target": card.id},
                    "classes": "fork future" if not dots else "attach"})

    # Overlaps: a red arc on the right of the cards; hover it to see the shared files.
    # Arcs between rows further apart bow out further, so they nest instead of crossing.
    for a, b in combinations(ordered, 2):
        if b.id in a.overlaps:
            gap = abs(row_of[b.id] - row_of[a.id])
            shared = a.overlaps[b.id]
            tip = [("title", f"{work_label(a)} and {work_label(b)} both edit")] + [("file", f) for f in shared]
            els.append({"data": {"id": f"overlap:{a.id}|{b.id}", "source": a.id, "target": b.id,
                                 "bend": -2 * (24 + 14 * gap), "tip": tip},
                        "classes": "overlap"})
    height = (len(ordered) + 1) * LANE + 40
    return els, max(MIN_HEIGHT, min(height, MAX_HEIGHT))

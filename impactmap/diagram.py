"""The team diagram's content: who is working on what, as cards on a git graph.

cards() gathers the facts (git branches, open PRs, issues, claim comments) into Card objects;
elements() turns cards into Cytoscape elements with fixed positions, so the git graph always
looks the same for the same repository state.

A card on the diagram shows only its branch name and issue number; everything else (title,
author, files) is in its hover tip, and in the details panel when clicked.

Collisions are only computed against one intention ("I want to build X", "I'm working on #12"):
with no intention the board is neutral; with one, it marks the cards that collide with it.
"""
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from . import identity, repo_scan
from .github import link_issues

MAIN_COMMITS = 5      # commits of the base branch shown
MAX_DOTS = 3          # commits shown per branch; older ones collapse into "+N"
STEP = 60             # px between commits
LANE = 60             # px between rows
NODE_H = 32
MAX_TIP_FILES = 8
MIN_HEIGHT, MAX_HEIGHT = 320, 620   # px of the board: what the rows need, within these limits
MAX_LABEL = 30        # characters on a card; the full name is in its hover tip

STATUS = {
    "pr": "PR open",
    "branch": "in progress",
    "planned": "planned",
    "unknown": "assigned, files unknown",
    "draft": "your intention (only you)",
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
    email: str = ""           # a branch without a PR: email of its last commit's author


def cards(repo, base, prs, issues, claims, branches, history=None):
    """One card per piece of in-flight work.

    `branches`: repo_scan.in_flight_branches(); `claims`: {issue number: Claim};
    `history`: {branch name: repo_scan.branch_commits()}, read from git when missing.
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
        fork, commits = (history or {}).get(b.name) or repo_scan.branch_commits(repo, base, b.name)
        result.append(Card(id=f"branch:{b.name}", kind="pr" if pr else "branch",
                           title=pr["title"] if pr else b.name,
                           author=pr.get("login") or b.author if pr else b.author, files=b.files,
                           issue=issue, branch=pr["branch"] if pr else b.name.removeprefix("origin/"),
                           pr=pr["number"] if pr else 0,
                           url=pr.get("url", "") if pr else issue_url.get(issue, ""),
                           fork=fork, commits=commits, email="" if pr else b.email))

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
    return result


def owned_by(card, login, emails=()):
    """Whether `login` is the card's author or one of its assignees (case-insensitive).

    A branch without a PR carries the git author name and email instead: it is mine only when
    identity.is_me() says so (name equal to the login, my noreply email, or an email I picked).
    """
    if login and login.lower() in {a.strip().lower() for a in card.author.split(",")}:
        return True
    return bool(card.email) and identity.is_me(card.author, card.email, login, emails)


def collisions(all_cards, mine_id, files, importers, issue=0, me="", emails=()):
    """{card id: (level, files)} for cards that collide with my intention.

    "direct": the card edits a file I will edit, or is other work on my `issue` (then the files
    may be empty: someone is assigned but listed none). "indirect": it edits a file that imports
    one of mine, so my change can break it without a merge conflict. My own other work (`me`,
    `emails`: see owned_by) is left out.
    """
    mine, near = set(files), set(importers) - set(files)
    hits = {}
    for card in all_cards:
        if card.id == mine_id or owned_by(card, me, emails):
            continue
        if issue and card.issue == issue:
            hits[card.id] = ("direct", sorted(mine & set(card.files)))
        elif shared := sorted(mine & set(card.files)):
            hits[card.id] = ("direct", shared)
        elif shared := sorted(near & set(card.files)):
            hits[card.id] = ("indirect", shared)
    return hits


def overlaps(card, all_cards):
    """[(other card, shared files)]: other people's work that collides with `card`.

    Another card collides when it edits one of the card's files, or works on the same issue (then
    the shared files may be empty). Cards that share an author with `card` are left out: one person
    does not need to agree with themselves. Same-issue work comes after shared files, both in list order.
    """
    authors = {a.strip().lower() for a in card.author.split(",") if a.strip()}
    found, same_issue = [], []
    for other in all_cards:
        if other.id == card.id or authors & {a.strip().lower() for a in other.author.split(",")}:
            continue
        if shared := sorted(set(card.files) & set(other.files)):
            found.append((other, shared))
        elif card.issue and other.issue == card.issue:
            same_issue.append((other, []))
    return found + same_issue


def work_label(card):
    """Short name of a piece of work: "#24" for an issue, else its branch name, or "you"."""
    if card.kind == "draft":
        return f"you (#{card.issue})" if card.issue else "you"
    return f"#{card.issue}" if card.issue else (card.branch or card.id.split(":", 1)[1])


def node_label(card):
    """What the diagram shows: the branch name and the issue number, nothing more."""
    if card.kind == "draft":
        return f"you · #{card.issue}" if card.issue else "you"
    if not card.branch:
        return f"#{card.issue}"
    issue = f"  #{card.issue}" if card.issue else ""
    room = MAX_LABEL - len(issue)
    branch = card.branch if len(card.branch) <= room else card.branch[:room - 1] + "…"
    return branch + issue


def card_tip(card, hit=None):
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
    if hit:
        lines.append(("warn", "⚠ " + hit_text(*hit, short=True)))
    hint = "Click for details" + (" · double-click to open on GitHub" if card.url else "")
    lines.append(("hint", hint))
    return lines


def hit_text(level, shared, short=False):
    """What a collision means, e.g. "edits the same files as you: a.py, b.py"."""
    if not shared:
        return "already works on the same issue as you"
    what = "edits the same files as you" if level == "direct" else "edits files that import yours"
    return f"{what}: " + ", ".join(PurePosixPath(f).name if short else f"`{f}`" for f in shared)


def commit_tip(info):
    if not info:
        return []
    return [("title", info["subject"]), ("muted", f"{info['short']} · {info['author']} · {info['when']}")]


def elements(main_commits, all_cards, commits=None, mine=None, hits=None):
    """Cytoscape elements (with positions) and the pixel height of the canvas.

    `commits`: repo_scan.commit_info() for the commits shown, used for their hover tips.
    `mine`: id of the card that is my intention; `hits`: collisions() against it. Without them
    the board is neutral: no conflict colours, no arcs.
    """
    commits, hits = commits or {}, hits or {}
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

    # My intention on the top row, then the usual order.
    ordered = sorted(all_cards, key=lambda c: (c.id != mine, LANE_ORDER.index(c.kind), x_of.get(c.fork, -1), c.id))
    row_of = {c.id: row for row, c in enumerate(ordered, start=1)}
    labels = {c.id: node_label(c) for c in ordered}
    # One width for every card: right edges line up, so overlap arcs nest without crossing cards.
    w = 7.5 * max((len(t) for t in labels.values()), default=10) + 40
    for row, card in enumerate(ordered, start=1):
        y = row * LANE
        text = labels[card.id]
        if card.id == mine:
            focus = " mine"
        elif card.id in hits:
            focus = f" hit {hits[card.id][0]}"
        else:
            focus = " dim" if mine else ""
        els.append({"data": {"id": card.id, "label": text, "w": w, "tip": card_tip(card, hits.get(card.id)),
                             "url": card.url},
                    "position": {"x": card_left + w / 2, "y": y},
                    "classes": f"card {card.kind}{focus}"})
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

    # Collisions: an arc on the right from my card to each card it collides with; hover it to see
    # the files. Arcs to rows further away bow out further, so they nest instead of crossing.
    for other_id, (level, shared) in hits.items():
        if mine not in row_of or other_id not in row_of:
            continue
        gap = abs(row_of[other_id] - row_of[mine])
        what = "Imports your files" if level != "direct" else "Same files" if shared else "Same issue"
        tip = [("title", what)] + [("file", f) for f in shared]
        els.append({"data": {"id": f"overlap:{other_id}", "source": mine, "target": other_id,
                             "bend": -2 * (24 + 14 * gap), "tip": tip},
                    "classes": f"overlap {level}"})
    height = (len(ordered) + 1) * LANE + 40
    return els, max(MIN_HEIGHT, min(height, MAX_HEIGHT))

"""The team diagram's content: who is working on what, as cards on a git graph.

cards() gathers the facts (git branches, open PRs, issues, claim comments) into Card objects;
elements() turns cards into Cytoscape elements with fixed positions, so the git graph always
looks the same for the same repository state.
"""
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import PurePosixPath

from . import repo_scan
from .github import link_issues

MAIN_COMMITS = 5      # commits of the base branch shown
MAX_DOTS = 3          # commits shown per branch; older ones collapse into "+N"
STEP = 60             # px between commits
LANE = 90             # px between rows
CARD_W = 230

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
    links = link_issues([b.name for b in branches], prs, [i["number"] for i in issues])
    result = []
    for b in branches:
        # A PR from this repository is also fetched as origin/<head>; keep only the PR.
        if b.name.startswith("origin/") and b.name.split("/", 1)[1] in pr_heads:
            continue
        pr = pr_by_ref.get(b.name)
        fork, commits = repo_scan.branch_commits(repo, base, b.name)
        result.append(Card(id=f"branch:{b.name}", kind="pr" if pr else "branch",
                           title=pr["title"] if pr else b.name, author=b.author, files=b.files,
                           issue=links.get(b.name, 0), fork=fork, commits=commits))

    started = {c.issue for c in result if c.issue}
    for issue in issues:
        n = issue["number"]
        if n in started:
            continue
        claim = claims.get(n)
        if claim:
            result.append(Card(id=f"issue:{n}", kind="planned", title=issue["title"], author=claim.user,
                               files=claim.files, issue=n, since=claim.updated_at))
        elif issue["assignees"]:
            result.append(Card(id=f"issue:{n}", kind="unknown", title=issue["title"],
                               author=", ".join(issue["assignees"]), files=[], issue=n))
    find_overlaps(result)
    return result


def find_overlaps(all_cards):
    for a, b in combinations(all_cards, 2):
        shared = sorted(set(a.files) & set(b.files))
        if shared:
            a.overlaps[b.id] = shared
            b.overlaps[a.id] = shared


def work_label(card):
    """Short name of a piece of work: "#24" for an issue, else the branch ("pr/2370"), or "your draft"."""
    if card.kind == "draft":
        return "your draft"
    return f"#{card.issue}" if card.issue else card.id.split(":", 1)[1]


def short_files(files, n=1):
    names = [PurePosixPath(f).name for f in files]
    return ", ".join(names[:n]) + (f" +{len(names) - n}" if len(names) > n else "")


def label(card, by_id):
    head = (f"#{card.issue} " if card.issue else "") + f"{card.author} · {STATUS[card.kind]}"
    title = _cut(card.title)
    names = [PurePosixPath(f).name for f in card.files]
    if not names:
        files = "files unknown" if card.kind == "unknown" else "no files listed"
    else:
        files = ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "")
    # Name who it overlaps with, not just how many: that is who to talk to. One per line.
    others = [_cut(f"⚠ {work_label(by_id[i])} · {by_id[i].author}") for i in card.overlaps]
    if len(others) > 2:
        others = others[:2] + [f"+{len(others) - 2} more"]
    return "\n".join(x for x in (head, title, files, *others) if x)


def _cut(text, n=36):
    return text if len(text) <= n else text[:n - 1] + "…"


def elements(main_commits, all_cards):
    """Cytoscape elements (with positions) and the pixel height the diagram needs."""
    els = [{"data": {"id": "ref:base", "label": "main", "w": 40}, "position": {"x": -45, "y": 0},
            "classes": "ref"}]
    x_of = {}
    for i, sha in enumerate(main_commits):
        x_of[sha] = i * STEP
        els.append({"data": {"id": f"c:{sha}"}, "position": {"x": i * STEP, "y": 0}, "classes": "commit main"})
        if i:
            els.append({"data": {"source": f"c:{main_commits[i - 1]}", "target": f"c:{sha}"}, "classes": "main"})
    head_x = x_of[main_commits[-1]] if main_commits else 0
    card_x = head_x + STEP * (MAX_DOTS + 2) + CARD_W / 2

    ordered = sorted(all_cards, key=lambda c: (LANE_ORDER.index(c.kind), x_of.get(c.fork, -1), c.id))
    by_id = {c.id: c for c in all_cards}
    row_of = {c.id: row for row, c in enumerate(ordered, start=1)}
    y, bottom = 0, 0
    for row, card in enumerate(ordered, start=1):
        text = label(card, by_id)
        h = 15 * (text.count("\n") + 1) + 18
        y = max(row * LANE, bottom + h / 2 + 16)   # taller cards push the next rows down
        bottom = y + h / 2
        els.append({"data": {"id": card.id, "label": text, "w": CARD_W, "h": h,
                             "overlaps": list(card.overlaps)},
                    "position": {"x": card_x, "y": y},
                    "classes": f"card {card.kind}" + (" conflict" if card.overlaps else "")})
        # A corner below the base commit the branch starts from; the branch runs right from it.
        if not card.commits:          # not started yet: a dashed branch from the newest base commit
            fork_sha = main_commits[-1] if main_commits else None
        elif card.fork in x_of:
            fork_sha = card.fork
        else:                         # forked before the shown commits: hang it under the oldest one
            fork_sha = main_commits[0] if main_commits else None
        fork_id = f"c:{fork_sha}" if fork_sha else "ref:base"
        fork_x = x_of.get(fork_sha, 0)
        elbow = f"{card.id}:elbow"
        future = "" if card.commits else " future"
        els.append({"data": {"id": elbow}, "position": {"x": fork_x, "y": y}, "classes": "elbow"})
        els.append({"data": {"source": fork_id, "target": elbow}, "classes": "fork" + future})

        dots = [f"{card.id}:{sha}" for sha in card.commits[-MAX_DOTS:]]
        hidden = len(card.commits) - len(dots)
        if hidden:
            dots.insert(0, f"{card.id}:more")
        previous = elbow
        for k, dot in enumerate(dots):
            more = dot.endswith(":more")
            els.append({"data": {"id": dot, **({"label": f"+{hidden}"} if more else {})},
                        "position": {"x": fork_x + STEP * (k + 1), "y": y},
                        "classes": "more" if more else "commit"})
            els.append({"data": {"source": previous, "target": dot}})
            previous = dot
        els.append({"data": {"source": previous, "target": card.id},
                    "classes": "attach" if card.commits else "fork future"})
    # Overlaps: a red arc on the right of the card column, labelled with the shared files.
    # Arcs between rows further apart bow out further, so they nest instead of crossing.
    for a, b in combinations(ordered, 2):
        if b.id in a.overlaps:
            gap = abs(row_of[b.id] - row_of[a.id])
            els.append({"data": {"id": f"overlap:{a.id}|{b.id}", "source": a.id, "target": b.id,
                                 # A bezier bows out half its control distance.
                                 "label": short_files(a.overlaps[b.id]), "bend": -2 * (35 + 22 * gap)},
                        "classes": "overlap"})
    return els, max(220, int(bottom) + 60)

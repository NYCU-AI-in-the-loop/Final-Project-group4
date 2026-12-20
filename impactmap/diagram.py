"""Who is working on what, as cards: the facts the Timeline draws.

cards() gathers the facts (git branches, open PRs, issues, claim comments) into Card objects.

Collisions are only computed against one intention ("I want to build X", "I'm working on #12"):
with no intention nothing collides; with one, collisions() names the cards that collide with it.
"""
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from . import identity, repo_scan
from .github import link_issues

STATUS = {
    "pr": "PR open",
    "branch": "in progress",
    "planned": "planned",
    "unknown": "assigned, files unknown",
    "draft": "your intention (only you)",
}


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


def hit_text(level, shared, short=False):
    """What a collision means, e.g. "edits the same files as you: a.py, b.py"."""
    if not shared:
        return "already works on the same issue as you"
    what = "edits the same files as you" if level == "direct" else "edits files that import yours"
    return f"{what}: " + ", ".join(PurePosixPath(f).name if short else f"`{f}`" for f in shared)

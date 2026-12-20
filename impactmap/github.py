"""Turn a GitHub URL into a local clone whose open PRs are visible as refs/remotes/pr/<n>.

Teammates' in-flight work on GitHub mostly lives in PRs (often from forks), not in
branches of the repo itself, so we fetch each open PR's head as a remote ref.
"""
import base64
import contextvars
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import claims as claims_mod
from .repo_scan import git

URL_RE = re.compile(r"^(?:https?://)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
CACHE_DIR = Path(__file__).resolve().parent.parent / "repos"


def parse_url(text):
    m = URL_RE.match(text.strip())
    return (m.group(1), m.group(2)) if m else None


API = "https://api.github.com"

# A token typed in the page belongs to one browser session, never to the whole server: Streamlit
# serves every session from one process, so it is kept per thread of execution, not in os.environ.
_session_token = contextvars.ContextVar("github_token", default=None)


def use_token(value):
    """Use `value` for GitHub calls from now on in this run; empty means GITHUB_TOKEN from .env.

    The page calls this at the start of every run, so a run never sees another session's token.
    """
    _session_token.set((value or "").strip() or None)


def shared_server():
    """IMPACTMAP_GITHUB_ONLY=1: the app runs for many people (e.g. Streamlit Cloud)."""
    return os.getenv("IMPACTMAP_GITHUB_ONLY", "").strip().lower() in {"1", "true", "yes", "on"}


def token():
    """The token typed in this session, else GITHUB_TOKEN from .env, else "".

    On a shared server GITHUB_TOKEN is never used: every visitor would act as its owner (read their
    private repositories, post claims in their name). Visitors bring their own token there.
    """
    if _session_token.get():
        return _session_token.get()
    return "" if shared_server() else os.getenv("GITHUB_TOKEN", "").strip()


def git_auth_env():
    """Environment that makes git send the token to github.com, or None without a token.

    Passed as environment, not as `-c` arguments: git() puts its arguments in error messages,
    which the page shows. The setting lasts for one command and is never written to .git/config.
    """
    if not token():
        return None
    basic = base64.b64encode(f"x-access-token:{token()}".encode()).decode()
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}"}


def api(path, method="GET", body=None):
    """Call a GitHub REST API path and return the decoded JSON; sends the token when there is one."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Accept": "application/vnd.github+json"})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token():
        req.add_header("Authorization", f"Bearer {token()}")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def open_prs(owner, name):
    """`branch` is the PR's head branch name and `body` its description: both link it to an issue."""
    return [{"number": p["number"], "title": p["title"], "login": p["user"]["login"],
             "branch": p["head"]["ref"], "body": p["body"] or "", "url": p["html_url"]}
            for p in api(f"/repos/{owner}/{name}/pulls?state=open&per_page=100")]


def open_issues(owner, name):
    """Open issues (not PRs: the issues API lists both) with their assignees' logins.

    `due`: the due date ("YYYY-MM-DD") of the issue's milestone, "" without one."""
    return [{"number": i["number"], "title": i["title"], "login": i["user"]["login"],
             "assignees": [a["login"] for a in i["assignees"]], "comments": i["comments"],
             "url": i["html_url"], "body": i["body"] or "",
             "labels": [l["name"] for l in i.get("labels") or [] if isinstance(l, dict)],
             "created_at": i.get("created_at") or "",
             "due": ((i.get("milestone") or {}).get("due_on") or "")[:10]}
            for i in api(f"/repos/{owner}/{name}/issues?state=open&per_page=100")
            if "pull_request" not in i]


def prepare(url, cache_dir=CACHE_DIR):
    """Clone or update the repo and fetch open PR heads. Returns (path, prs, warnings)."""
    owner, name = parse_url(url)
    path = Path(cache_dir) / f"{owner}__{name}"
    auth = git_auth_env()      # a private repository needs it; a public one works without
    if path.exists():
        git(path, "fetch", "--quiet", "origin", env=auth)
        git(path, "merge", "--quiet", "--ff-only", "@{upstream}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        git(path.parent, "clone", "--quiet", f"https://github.com/{owner}/{name}.git", path.name, env=auth)

    # Drop PR refs from a previous run: those PRs may be closed now.
    for ref in git(path, "for-each-ref", "--format=%(refname)", "refs/remotes/pr").split():
        git(path, "update-ref", "-d", ref)

    warnings = []
    try:
        prs = open_prs(owner, name)
    except Exception as e:
        prs = []
        warnings.append(f"Could not list open PRs from GitHub ({e}); only branches are checked. "
                        "A GitHub token avoids rate limits.")
    if prs:
        git(path, "fetch", "--quiet", "origin",
            *[f"+refs/pull/{p['number']}/head:refs/remotes/pr/{p['number']}" for p in prs], env=auth)
    return path, prs, warnings


def issue_claims(owner, name, issues):
    """{issue number: Claim} from Impact Map comments, plus warnings for unreadable ones.

    Only issues with comments are fetched (one request each). If a bot or person left
    several claim comments, the most recently updated one wins.
    """
    found, warnings = {}, []
    for issue in issues:
        if not issue["comments"]:
            continue
        for c in api(f"/repos/{owner}/{name}/issues/{issue['number']}/comments?per_page=100"):
            try:
                claim = claims_mod.parse(c["body"])
            except claims_mod.BadClaim as e:
                warnings.append(f"Issue #{issue['number']}: skipped an Impact Map comment ({e}).")
                continue
            if claim is None:
                continue
            claim.issue, claim.comment_id, claim.updated_at = issue["number"], c["id"], c["updated_at"]
            old = found.get(issue["number"])
            if old is None or claim.updated_at >= old.updated_at:
                found[issue["number"]] = claim
    return found, warnings


def current_login():
    """GitHub login that the token belongs to, or "" without a usable token.

    Git's user.name often differs from the GitHub login that PRs and assignees use.
    """
    if not token():
        return ""
    try:
        return api("/user")["login"]
    except Exception:
        return ""


# GitHub's closing keywords: "Closes #12", "fixes: #12", "Resolved #12" ...
CLOSES_RE = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)\b", re.I)
# Last part of a branch name: "issue-30", "issue_30-x", "30-add-export", "30_fix".
BRANCH_ISSUE_RE = re.compile(r"^(?:issue[-_]?(\d+)(?!\d)|(\d+)[-_])", re.I)


def issue_in_branch_name(branch):
    m = BRANCH_ISSUE_RE.match(branch.rsplit("/", 1)[-1])
    return int(m.group(1) or m.group(2)) if m else None


def link_issues(branch_names, prs, issue_numbers):
    """{branch name: issue number} for branches that belong to an open issue.

    A PR ref (pr/<n>) is linked by its description's closing keyword first, then by its head
    branch name; other branches by their own name. Numbers that are not open issues are ignored.
    A name like "release/2-rc" still links to #2 if #2 is open: branch names are only a hint.
    """
    by_ref = {f"pr/{p['number']}": p for p in prs}
    open_numbers = set(issue_numbers)
    links = {}
    for name in branch_names:
        pr = by_ref.get(name)
        candidates = [int(n) for n in CLOSES_RE.findall(pr["body"])] if pr else []
        candidates.append(issue_in_branch_name(pr["branch"] if pr else name))
        found = next((n for n in candidates if n in open_numbers), None)
        if found is not None:
            links[name] = found
    return links



def _mmdd(text):
    return f"{text[5:7]}/{text[8:10]}"


def closed_work(owner, name, since):
    """PRs and issues closed since `since` ("YYYY-MM-DD"), in timeline.past_bars() form.

    A PR runs from when it was opened to when it was merged or closed. An issue that a merged PR in
    the list closes (closing keyword or branch name) is drawn only as that PR, titled with the issue.
    Other closed issues run from when they were opened. One page of each (100) is read.
    """
    prs = [p for p in api(f"/repos/{owner}/{name}/pulls?state=closed&sort=updated&direction=desc&per_page=100")
           if (p.get("closed_at") or "")[:10] >= since]
    issues = {i["number"]: i for i in api(f"/repos/{owner}/{name}/issues?state=closed&since={since}T00:00:00Z"
                                          f"&per_page=100")
              if "pull_request" not in i and (i.get("closed_at") or "")[:10] >= since}
    items, done_by_pr = [], set()
    for p in prs:
        merged = bool(p.get("merged_at"))
        branch = p["head"]["ref"]
        linked = [int(n) for n in CLOSES_RE.findall(p.get("body") or "")] + [issue_in_branch_name(branch)]
        issue = next((n for n in linked if n in issues), None)
        if merged and issue:
            done_by_pr.add(issue)
        end = (p.get("merged_at") or p["closed_at"])[:10]
        items.append({"id": f"done:pr/{p['number']}", "kind": "merged" if merged else "closed",
                      "title": f"#{issue} {issues[issue]['title']}" if issue else p["title"],
                      "subtitle": f"PR #{p['number']} · " + (f"merged {_mmdd(end)}" if merged
                                                              else f"closed {_mmdd(end)} without merging"),
                      "people": [p["user"]["login"]], "start": p["created_at"][:10], "end": end,
                      "url": p["html_url"], "branch": branch})
    for number, i in issues.items():
        if number in done_by_pr:
            continue
        end = i["closed_at"][:10]
        items.append({"id": f"done:issue/{number}", "kind": "closed", "title": f"#{number} {i['title']}",
                      "subtitle": f"issue closed {_mmdd(end)}",
                      "people": [a["login"] for a in i.get("assignees") or []] or [i["user"]["login"]],
                      "start": i["created_at"][:10], "end": end, "url": i["html_url"], "branch": ""})
    return items


class WriteError(RuntimeError):
    """A GitHub write failed; the message says what to fix."""


def save_claim(owner, name, number, body, comment_id=0, login=""):
    """Post the claim comment on an issue (or edit our existing one) and assign `login`.

    One claim comment per issue: pass the existing comment's id to update it instead of adding
    another. Returns (comment URL, warnings). This is a public write: callers must have the
    user confirm first.
    """
    if not token():
        raise WriteError("Add a GitHub token (with permission to write issues) to post claims: "
                         "on the start page, or GITHUB_TOKEN in .env.")
    repo = f"/repos/{owner}/{name}"
    try:
        if comment_id:
            comment = api(f"{repo}/issues/comments/{comment_id}", "PATCH", {"body": body})
        else:
            comment = api(f"{repo}/issues/{number}/comments", "POST", {"body": body})
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            raise WriteError(f"GitHub refused the comment on #{number} (HTTP {e.code}). Check that "
                             "the GitHub token can write issues in this repository.") from e
        raise WriteError(f"Could not post the comment on #{number} (HTTP {e.code}).") from e

    warnings = []
    if login:
        try:
            issue = api(f"{repo}/issues/{number}/assignees", "POST", {"assignees": [login]})
            # GitHub answers 201 but silently skips people who cannot be assigned.
            if login not in [a["login"] for a in issue.get("assignees", [])]:
                warnings.append(f"{login} could not be assigned to #{number} (not a collaborator?).")
        except urllib.error.HTTPError as e:
            warnings.append(f"Comment posted, but assigning {login} failed (HTTP {e.code}).")
    return comment["html_url"], warnings


class Conflict(WriteError):
    """Someone else changed the file or branch since it was read: read it again and retry."""


def issue_closed(owner, name, number):
    """The day issue `number` was closed ("YYYY-MM-DD"), or "" while it is open."""
    return (api(f"/repos/{owner}/{name}/issues/{number}").get("closed_at") or "")[:10]


def read_file(owner, name, path, branch):
    """(text, blob sha) of `path` on `branch`, or None when the branch or the file does not exist."""
    try:
        found = api(f"/repos/{owner}/{name}/contents/{urllib.parse.quote(path)}"
                    f"?ref={urllib.parse.quote(branch, safe='')}")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return base64.b64decode(found["content"]).decode("utf-8"), found["sha"]


def _write_error(e, what):
    if e.code in (409, 422):
        return Conflict(f"{what}: someone else changed it first.")
    if e.code in (401, 403, 404):
        return WriteError(f"GitHub refused {what} (HTTP {e.code}). The GitHub token needs "
                          "\"Contents: Read and write\" on this repository, and the branch must not be protected.")
    return WriteError(f"Could not save {what} (HTTP {e.code}).")


def write_file(owner, name, path, branch, text, sha, message):
    """Commit `text` as `path` on `branch` over the version `sha` (from read_file()); returns the new
    blob sha. Raises Conflict when the file changed since `sha` was read."""
    if not token():
        raise WriteError("No GitHub token: nothing is saved to GitHub.")
    try:
        done = api(f"/repos/{owner}/{name}/contents/{urllib.parse.quote(path)}", "PUT",
                   {"message": message, "branch": branch, "sha": sha,
                    "content": base64.b64encode(text.encode("utf-8")).decode()})
    except urllib.error.HTTPError as e:
        raise _write_error(e, f"{path} on {branch}") from e
    return done["content"]["sha"]


def create_branch(owner, name, branch, path, text, message):
    """Make `branch` with one commit holding only `path` (no history shared with the code).
    Raises Conflict when the branch already exists."""
    if not token():
        raise WriteError("No GitHub token: nothing is saved to GitHub.")
    repo = f"/repos/{owner}/{name}"
    try:
        tree = api(f"{repo}/git/trees", "POST",
                   {"tree": [{"path": path, "mode": "100644", "type": "blob", "content": text}]})
        commit = api(f"{repo}/git/commits", "POST", {"message": message, "tree": tree["sha"], "parents": []})
        api(f"{repo}/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": commit["sha"]})
    except urllib.error.HTTPError as e:
        raise _write_error(e, f"the {branch} branch") from e
    return commit["sha"]


LS_REMOTE_SECONDS = 10


def remote_heads(repo, owner, name):
    """Every branch on GitHub and the commit it points to, as one text: `git ls-remote --heads`.

    Not a REST API call, so it does not count against the 5,000 (or 60) requests an hour, and a
    public repository needs no token. It changes whenever someone saves the plan (the plan branch),
    pushes or deletes a branch, or merges (the base branch). `repo`: any local directory, e.g. the
    clone; git runs there. Raises RuntimeError when GitHub cannot be reached or refuses.
    """
    env = {**(git_auth_env() or {}), "GIT_TERMINAL_PROMPT": "0"}     # never wait for a password
    # No credential helper either: GIT_TERMINAL_PROMPT does not stop Git Credential Manager, which
    # would open a "Connect to GitHub" window every POLL_SECONDS when GitHub refuses. The token, if
    # any, goes in a header (git_auth_env()), which needs no helper.
    return git(repo, "-c", "credential.helper=", "ls-remote", "--heads", f"https://github.com/{owner}/{name}.git",
               env=env, timeout=LS_REMOTE_SECONDS)

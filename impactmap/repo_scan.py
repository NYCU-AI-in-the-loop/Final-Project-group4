"""Read-only facts about a git repository: files, owners, in-flight branches, imports.

Everything here is plain git; no AI and no GitHub API.
"""
import os
import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import PurePosixPath


# Always UTF-8 from git, with real paths instead of "\347\231..." escapes, whatever the user's git config says.
GIT_UTF8 = ("-c", "core.quotePath=false", "-c", "i18n.logOutputEncoding=UTF-8")


def git(repo, *args, env=None, input=None, timeout=None):
    """Run git and return its output. `env`: extra environment variables for this command only;
    `input`: text sent to its standard input; `timeout`: seconds before giving up (network commands)."""
    # Bytes both ways, decoded here as UTF-8. Not text=True: that decodes with the OS locale (cp950
    # on many Windows setups) and crashes. Not encoding=: text mode on Windows turns "\n" sent to
    # git into "\r\n", so `mktree` would name a file "PLAN.md\r" and blobs would get CRLF.
    try:
        r = subprocess.run(["git", "-C", str(repo), *GIT_UTF8, *args], capture_output=True,
                           input=input.encode("utf-8") if isinstance(input, str) else input,
                           env={**os.environ, **env} if env else None, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"git {' '.join(args)} took longer than {timeout} seconds") from None
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout.decode("utf-8", "replace")


def list_files(repo, commit="HEAD"):
    return git(repo, "ls-tree", "-r", "--name-only", commit).splitlines()


def default_base(repo):
    for ref in ("origin/main", "main", "origin/master", "master"):
        if subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", ref],
                          capture_output=True).returncode == 0:
            return ref
    return "HEAD"


def current_user(repo):
    try:
        return git(repo, "config", "user.name").strip()
    except RuntimeError:
        return ""


def recent_authors(repo, days=90, commit="HEAD"):
    """{path: Counter((name, email) -> number of commits touching it in the last `days`)}

    People are told apart by email (lowercased), since two people can share a name; an email
    keeps the newest name it was used with.
    """
    out = git(repo, "log", commit, f"--since={days}.days", "--name-only", "--format=@@%an%x00%ae")
    authors, names = defaultdict(Counter), {}
    current = None
    for line in out.splitlines():
        if line.startswith("@@"):
            name, email = line[2:].split("\0", 1)
            current = (names.setdefault(email.lower(), name), email.lower())
        elif line.strip() and current:
            authors[line.strip()][current] += 1
    return authors


# ---------- CODEOWNERS ----------

def read_codeowners(repo, commit="HEAD"):
    """List of (pattern, [owners]); later rules win, as on GitHub."""
    for loc in ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS"):
        try:
            text = git(repo, "show", f"{commit}:{loc}")
        except RuntimeError:
            continue
        rules = []
        for line in text.splitlines():
            parts = line.split("#", 1)[0].split()
            if len(parts) >= 2:
                rules.append((parts[0], parts[1:]))
        return rules
    return []


def _pattern_matches(pattern, path):
    anchored = pattern.startswith("/")
    p = pattern.strip("/")
    if pattern.endswith("/"):  # directory
        return path.startswith(p + "/") if anchored else (f"/{p}/" in f"/{path}")
    if fnmatch(path, p) or path.startswith(p + "/"):
        return True
    return not anchored and "/" not in p and fnmatch(PurePosixPath(path).name, p)


def owners_for(rules, path):
    owners = []
    for pattern, who in rules:
        if _pattern_matches(pattern, path):
            owners = who
    return owners


# ---------- in-flight branches ----------

@dataclass
class Branch:
    name: str
    author: str          # name of the tip commit's author (analyze() swaps in the GitHub login for pr/<number>)
    files: list
    email: str = ""      # email of the tip commit's author, lowercased


def in_flight_branches(repo, base):
    """Branches not yet merged into `base`, with the files each one changes."""
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes").split()
    base_key = base.split("/", 1)[1] if base.startswith("origin/") else base
    seen, branches = set(), []
    for ref in refs:
        if ref.endswith("/HEAD"):
            continue
        short = ref.removeprefix("refs/heads/").removeprefix("refs/remotes/")
        key = short.split("/", 1)[1] if ref.startswith("refs/remotes/") else short
        if key == base_key or key in seen:
            continue
        seen.add(key)
        merged = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", short, base],
                                capture_output=True).returncode == 0
        # A branch with its own history (e.g. gh-pages) has nothing to compare with and never merges here.
        if merged or subprocess.run(["git", "-C", str(repo), "merge-base", base, short],
                                    capture_output=True).returncode == 1:
            continue
        # --no-renames: a renamed file counts under both names, since others still edit the old one.
        files = git(repo, "diff", "--name-only", "--no-renames", f"{base}...{short}").splitlines()
        if files:
            author, email = git(repo, "log", "-1", "--format=%an%x00%ae", short).strip().split("\0", 1)
            branches.append(Branch(short, author, files, email.lower()))
    return branches


def recent_commits(repo, ref, n):
    """Last `n` first-parent commits of `ref`, oldest first."""
    return git(repo, "rev-list", "--first-parent", f"-n{n}", ref).split()[::-1]


def branch_commits(repo, base, branch):
    """(commit on `base` where `branch` forked, the branch's own commits oldest first)."""
    fork = git(repo, "merge-base", base, branch).strip()
    return fork, git(repo, "rev-list", "--first-parent", f"{base}..{branch}").split()[::-1]


def commit_dates(repo, shas):
    """{sha: "YYYY-MM-DD"} for the given commits, in one git call.

    The author date: when the work was done. A rebase changes the committer date, not this one.
    """
    if not shas:
        return {}
    out = git(repo, "show", "-s", "--format=%H %as", *shas)
    return dict(line.split(" ", 1) for line in out.splitlines() if " " in line)


MERGE_PR_RE = re.compile(r"^Merge pull request #(\d+) from [^/\s]+/(\S+)")
MERGE_BRANCH_RE = re.compile(r"^Merge (?:remote-tracking )?branch '([^']+)'")
MAX_MERGES = 50


def merged_work(repo, base, since):
    """Branches merged into `base` since the date `since` ("YYYY-MM-DD"), newest first.

    One item per merge commit on `base`'s first-parent line, in timeline.past_bars() form: it starts
    on the branch's first commit (author date), ends on the merge day, and names the authors of the
    branch's commits. Squash and rebase merges leave no merge commit, so they are not found here.
    """
    out = git(repo, "log", "--first-parent", "--merges", f"--since={since}T00:00:00",
              f"-n{MAX_MERGES}", "--format=%H%x00%P%x00%cs%x00%s", base)
    items = []
    for line in out.splitlines():
        sha, parents, day, subject = line.split("\0", 3)
        parents = parents.split()
        if len(parents) < 2:
            continue
        log = git(repo, "log", "--format=%as%x00%an", f"{parents[0]}..{parents[1]}").splitlines()
        rows = [l.split("\0", 1) for l in log if "\0" in l]
        people = list(dict.fromkeys(name for _, name in reversed(rows)))
        pr = MERGE_PR_RE.match(subject)
        named = MERGE_BRANCH_RE.match(subject)
        branch = pr.group(2) if pr else named.group(1) if named else ""
        items.append({"id": f"done:merge/{sha[:12]}", "kind": "merged", "title": branch or subject,
                      "subtitle": (f"PR #{pr.group(1)} · " if pr else "") + f"merged {day[5:7]}/{day[8:10]}",
                      "people": people, "start": min((d for d, _ in rows), default=day), "end": day,
                      "url": "", "branch": branch})
    return items


def commit_info(repo, shas):
    """{sha: {"short", "subject", "author", "when"}} for the given commits, in one git call."""
    if not shas:
        return {}
    out = git(repo, "show", "-s", "--format=%H%x1f%h%x1f%s%x1f%an%x1f%ar", *shas)
    info = {}
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 5:
            info[parts[0]] = dict(zip(("short", "subject", "author", "when"), parts[1:]))
    return info


# ---------- import graph (Python + JS/TS) ----------

PY_IMPORT = re.compile(r"^\s*(?:from\s+(\.*[\w.]*)\s+import\s+([\w, ]+)|import\s+([\w.]+))", re.M)
JS_IMPORT = re.compile(r"""(?:from\s+|require\(\s*|import\s*\(?\s*)['"](\.{1,2}/[^'"]+)['"]""")
JS_EXTS = ("", ".ts", ".tsx", ".js", ".jsx", ".mjs", "/index.ts", "/index.tsx", "/index.js", "/index.jsx")
SOURCE_EXTS = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs")


def read_blobs(repo, commit, paths):
    """Read many files at `commit` in one git process."""
    data = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"],
                          input="".join(f"{commit}:{p}\n" for p in paths).encode(),
                          capture_output=True, check=True).stdout
    out, i = {}, 0
    for p in paths:
        nl = data.index(b"\n", i)
        header = data[i:nl].split()
        if header[-1] == b"missing":
            i = nl + 1
            continue
        size = int(header[2])
        out[p] = data[nl + 1:nl + 1 + size].decode("utf-8", "replace")
        i = nl + 1 + size + 1
    return out


def _py_module_index(files):
    """Map every dotted suffix of a module path to its files, so `teamboard.tasks`
    finds `lab11/src/teamboard/teamboard/tasks.py` (package root need not be the repo root)."""
    index = defaultdict(list)
    for f in files:
        if f.endswith(".py"):
            parts = f[:-3].removesuffix("/__init__").split("/")
            for i in range(len(parts)):
                index[".".join(parts[i:])].append(f)
    return index


def _closest(candidates, importer):
    """Pick the candidate sharing the longest directory prefix with the importer."""
    def shared(c):
        n = 0
        for a, b in zip(PurePosixPath(c).parts, PurePosixPath(importer).parts):
            if a != b:
                break
            n += 1
        return n
    return max(candidates, key=shared)


def _resolve_py(mod, names, importer, index):
    if mod.startswith("."):
        dots = len(mod) - len(mod.lstrip("."))
        pkg = PurePosixPath(importer).parent.parts
        pkg = pkg[:len(pkg) - (dots - 1)] if dots > 1 else pkg
        mod = ".".join([*pkg, mod.lstrip(".")]).strip(".")
    hits = [_closest(index[f"{mod}.{n}"], importer) for n in names if f"{mod}.{n}" in index]
    if hits:  # `from pkg import module`
        return hits
    while mod:
        if mod in index:
            return [_closest(index[mod], importer)]
        mod = mod.rpartition(".")[0]
    return []


def import_graph(repo, files, commit="HEAD", max_files=5000):
    """{file: set(files it imports)} for Python and JS/TS sources in the repo."""
    sources = [f for f in files if f.endswith(SOURCE_EXTS)][:max_files]
    contents = read_blobs(repo, commit, sources)
    file_set, py_index = set(files), _py_module_index(files)
    graph = defaultdict(set)
    for path, text in contents.items():
        if path.endswith(".py"):
            for m_from, names, m_import in PY_IMPORT.findall(text):
                name_list = [n.strip() for n in names.split(",") if n.strip()]
                graph[path].update(_resolve_py(m_from or m_import, name_list, path, py_index))
        else:
            base = PurePosixPath(path).parent
            for rel in JS_IMPORT.findall(text):
                target = PurePosixPath(*_normalize((base / rel).parts))
                for ext in JS_EXTS:
                    if f"{target}{ext}" in file_set:
                        graph[path].add(f"{target}{ext}")
                        break
        graph[path].discard(path)
    return graph


def _normalize(parts):
    out = []
    for p in parts:
        if p == "..":
            if out:
                out.pop()
        elif p != ".":
            out.append(p)
    return out


def importers(repo, files, limit=20):
    """Files that import any of `files` (one hop), excluding `files` themselves."""
    targets = set(files)
    graph = import_graph(repo, list_files(repo))
    return sorted(f for f, imported in graph.items() if imported & targets and f not in targets)[:limit]

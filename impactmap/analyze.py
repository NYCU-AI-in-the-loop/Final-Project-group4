"""Combine the AI prediction with git facts into a ranked impact report."""
from dataclasses import dataclass, field

from . import context, identity, repo_scan, safety
from .predictor import predict

RISK_ORDER = {"high": 0, "medium": 1, "low": 2}
MAX_DEPENDENTS = 20


@dataclass
class ImpactRow:
    path: str
    kind: str            # "predicted", "worth checking" (AI read its code: probably unchanged),
                         # or "imports a predicted file"
    reason: str
    confidence: float
    source: str          # "ai", "mock", "keyword", or "import graph"
    owners: list         # from CODEOWNERS
    recent: list         # [(author, commits)] other people, last N days
    branches: list       # [(branch, author)] other people's unmerged branches touching this file
    risk: str = "low"


@dataclass
class Report:
    rows: list
    branches: list       # all in-flight Branch objects (other people)
    import_edges: list   # [(importer, imported)] among shown files
    source: str
    warnings: list = field(default_factory=list)
    context_files: list = field(default_factory=list)    # repo docs sent to the AI
    provider: str = ""
    model: str = ""
    context_skipped: list = field(default_factory=list)  # repo docs left out (size limit)
    code_files: list = field(default_factory=list)       # files whose code the AI read (code check)

    @property
    def empty(self):
        """No file was predicted: an unfinished analysis, not a map showing "no impact"."""
        return not self.rows


def next_steps(report):
    """What the user can do when the analysis found no files (shown by the UI and the CLI)."""
    if report.source == "keyword":
        steps = ["Keyword matching (not AI) only finds files whose path contains a word from the "
                 "description, e.g. \"auth\" or \"login\". Reword the change with words used in file "
                 "or folder names.",
                 "Add an API key (OPENAI_API_KEY or ANTHROPIC_API_KEY in .env) so the AI can pick "
                 "files from the docs and code instead of path names."]
    else:
        steps = ["Describe the change in more detail: which feature, page or endpoint it touches."]
    steps.append("Check that the repository is the one this change belongs to, or try the default "
                 "demo repository.")
    return steps


def analyze(repo, description, me="", base=None, days=90, predictor=predict, prs=(), provider=None, model=None,
            exclude_emails=()):
    """`prs`: open PRs from github.prepare(); their refs are named pr/<number>.

    `me` (a GitHub login) and `exclude_emails` say which commits and branches are the user's own
    (identity.is_me); those are left out.
    """
    base = base or repo_scan.default_base(repo)
    files = repo_scan.list_files(repo)
    docs = context.build(repo, files)

    code_files, code_warnings = [], []

    def read_code(path):
        """Code of a predicted file for the AI's second look; secrets files and key-like strings stay out."""
        text, warnings = safety.read_for_llm(repo, path)
        code_warnings.extend(warnings)
        if text:
            code_files.append(path)
        return text

    options = {"provider": provider, "model": model} if provider is not None or model is not None else {}
    result = predictor(description, files, readme=docs.text, read_code=read_code, **options)
    graph = repo_scan.import_graph(repo, files)
    authors = repo_scan.recent_authors(repo, days)
    rules = repo_scan.read_codeowners(repo)
    pr_login = {f"pr/{p['number']}": p["login"] for p in prs}
    branches = repo_scan.in_flight_branches(repo, base)
    for b in branches:
        if b.name in pr_login:       # a PR belongs to its GitHub author, whoever made the last commit
            b.author, b.email = pr_login[b.name], ""
    branches = [b for b in branches if not identity.is_me(b.author, b.email, me, exclude_emails)]

    touching = {}
    for b in branches:
        for f in b.files:
            touching.setdefault(f, []).append((b.name, b.author))

    rows = {p.path: ImpactRow(p.path, "predicted" if p.role == "edit" else "worth checking",
                              p.reason, p.confidence, p.source, [], [], [])
            for p in result.files}
    # Files that import a file the change modifies may break even though they are different files.
    predicted = {path for path, row in rows.items() if row.kind == "predicted"}
    for importer, imported in sorted(graph.items()):
        for target in sorted(imported & predicted):
            if importer not in rows and sum(r.kind != "predicted" for r in rows.values()) < MAX_DEPENDENTS:
                parent = rows[target]
                rows[importer] = ImpactRow(importer, "imports a predicted file", f"imports {target}",
                                           round(parent.confidence * 0.5, 2), "import graph", [], [], [])

    for row in rows.values():
        row.owners = repo_scan.owners_for(rules, row.path)
        row.recent = [(name, n) for (name, email), n in authors[row.path].most_common()
                      if not identity.is_me(name, email, me, exclude_emails)][:3]
        row.branches = touching.get(row.path, [])
        if row.branches:
            row.risk = "high" if row.kind == "predicted" else "medium"
        elif row.recent or row.owners:
            row.risk = "medium" if row.kind == "predicted" else "low"

    ordered = sorted(rows.values(), key=lambda r: (RISK_ORDER[r.risk], -r.confidence, r.path))
    edges = [(a, b) for a in rows for b in graph.get(a, ()) if b in rows]
    return Report(ordered, branches, edges, result.source, docs.warnings + code_warnings + result.warnings,
                  context_files=docs.used, context_skipped=docs.skipped,
                  provider=result.provider, model=result.model, code_files=code_files)

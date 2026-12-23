"""Conflict replay: would Impact Map have warned a task about work already in flight?

    python -m evals.conflict_replay pairs     # needs gh, clones in repos/ and the result files below
    python -m evals.conflict_replay summary   # the tables in evals/README.md, from the pairs file

For each replay case B (a merged PR), the in-flight work is every PR A that was still open when B
was opened. Only active PRs count: opened at most 90 days before B and later merged.
- real overlap: A changed a file B changed (B's answer files)
- warning: a file the tool predicted as `edit` for B is one A changed
- real merge conflict: `git merge-tree` on A's and B's head commits reports a conflict
Predictions are read from prompt-suite result files (no model calls here): Haiku with the code
check, two runs. Cases: evals/cases_v2 (results v2-<repo>-haiku-codecheck-run<n>.json) and
evals/cases_conflict (results conflict-<repo>-haiku-codecheck-run<n>.json, made with
`select_cases --overlap 7` and `run_prompt_suite --cases cases_conflict/...`).

`pairs` writes one row per (B, A) to evals/results/conflict-replay-pairs.json; `summary` reads it.
A set whose result files are missing keeps its rows from the existing pairs file (the conflict-*
.json files were lost; their .md copies are in evals/results).
"""
import argparse
import json
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
PAIRS = EVALS / "results" / "conflict-replay-pairs.json"
SETUP = "haiku-codecheck"
WINDOW = timedelta(days=90)
SETS = {  # case file -> (short name, result file prefix)
    "cases_v2/benbjohnson__litestream.json": ("litestream", "v2"),
    "cases_v2/ClementTsang__bottom.json": ("bottom", "v2"),
    "cases_v2/fastapi__full-stack-fastapi-template.json": ("fastapi", "v2"),
    "cases_v2/NYCU-AI-in-the-loop__Final-Project-group4.json": ("own", "v2"),
    "cases_conflict/honojs__hono.json": ("hono", "conflict"),
    "cases_conflict/modelcontextprotocol__typescript-sdk.json": ("mcp", "conflict"),
    "cases_conflict/simonw__llm.json": ("llm", "conflict"),
}
QUERY = """query($o:String!,$n:String!,$after:String){repository(owner:$o,name:$n){pullRequests(first:25,
after:$after,orderBy:{field:CREATED_AT,direction:DESC},states:[MERGED,CLOSED]){pageInfo{hasNextPage endCursor}
nodes{number createdAt closedAt mergedAt headRefOid files(first:100){nodes{path}}}}}}"""


def closed_prs(owner, name, cache):
    """Merged and closed PRs (number, dates, head commit, files), newest first, cached in repos/."""
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    out, after = [], None
    while True:
        args = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-F", f"o={owner}", "-F", f"n={name}"]
        if after:
            args += ["-F", f"after={after}"]
        for _ in range(3):  # large pages sometimes time out on GitHub's side
            run = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
            if run.returncode == 0:
                break
        run.check_returncode()
        page = json.loads(run.stdout)["data"]["repository"]["pullRequests"]
        out += [{"n": p["number"], "created": p["createdAt"], "closed": p["closedAt"], "merged": p["mergedAt"],
                 "head": p["headRefOid"], "files": sorted(f["path"] for f in p["files"]["nodes"])}
                for p in page["nodes"]]
        if not page["pageInfo"]["hasNextPage"] or page["nodes"][-1]["createdAt"] < "2019-01-01":
            break
        after = page["pageInfo"]["endCursor"]
    cache.write_text(json.dumps(out), encoding="utf-8")
    return out


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")


def merge_conflict(repo, a_head, b_head):
    """True / False from git merge-tree, None if a head commit is missing in the clone."""
    code = git(repo, "merge-tree", "--write-tree", "--no-messages", a_head, b_head).returncode
    return {0: False, 1: True}.get(code)


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def make_pairs():
    rows, kept = [], defaultdict(list)
    if PAIRS.exists():
        for row in json.loads(PAIRS.read_text(encoding="utf-8")):
            kept[row["repo"]].append(row)
    for case_file, (short, prefix) in SETS.items():
        paths = {run: EVALS / "results" / f"{prefix}-{short}-{SETUP}-run{run}.json" for run in (1, 2)}
        if not all(path.exists() for path in paths.values()):
            rows += kept[short]
            print(f"{short}: no result files, kept {len(kept[short])} rows from {PAIRS.name}")
            continue
        spec = json.loads((EVALS / case_file).read_text(encoding="utf-8"))
        owner, name = spec["repo"].rstrip("/").split("/")[-2:]
        clone = ROOT / "repos" / f"{owner}__{name}"
        prs = closed_prs(owner, name, ROOT / "repos" / f"{owner}__{name}.conflict.prs.json")
        by_n = {p["n"]: p for p in prs}
        git(clone, "fetch", "--quiet", "origin", "+refs/pull/*/head:refs/remotes/pr/*")
        runs = {run: {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))}
                for run, path in paths.items()}
        for case in spec["cases"]:
            b, truth = by_n[case["pr"]], set(runs[1][case["id"]]["truth"])
            for a in prs:
                if a["n"] == b["n"] or not (a["created"] < b["created"] < (a["closed"] or "9")):
                    continue
                if not a["merged"] or when(b["created"]) - when(a["created"]) > WINDOW:
                    continue
                shared = bool(set(a["files"]) & truth)
                row = {"repo": short, "case": case["id"], "b": b["n"], "a": a["n"], "shared": shared,
                       "conflict": merge_conflict(clone, a["head"], b["head"]) if shared else False}
                for run in (1, 2):
                    edit = {f["path"] for f in runs[run][case["id"]]["files"] if f.get("role", "edit") == "edit"}
                    row[f"r{run}"] = bool(set(a["files"]) & edit)
                rows.append(row)
    PAIRS.write_text(json.dumps(rows, indent=0), encoding="utf-8")
    print(f"{len(rows)} pairs written to {PAIRS.relative_to(ROOT)}")


def pct(k, n):
    return f"{k}/{n} ({k / n:.0%})" if n else "0/0"


def summary():
    rows = json.loads(PAIRS.read_text(encoding="utf-8"))
    tasks = defaultdict(lambda: {"overlap": False, "warned": [False, False], "conflict": False, "c_warned": False})
    for p in rows:
        t = tasks[(p["repo"], p["case"])]
        if p["shared"]:
            t["overlap"] = True
            for i, run in enumerate(("r1", "r2")):
                t["warned"][i] |= p[run]
        if p["conflict"]:
            t["conflict"] = True
            t["c_warned"] |= p["r1"] or p["r2"]
    print("| Repository | Tasks | Warned (both runs) | Tasks with a real conflict (warned) |\n|---|---|---|---|")
    total = [0, 0, 0, 0]
    for repo in dict.fromkeys(p["repo"] for p in rows):
        ts = [t for (r, _), t in tasks.items() if r == repo and t["overlap"]]
        if not ts:
            continue
        n = [len(ts), sum(all(t["warned"]) for t in ts), sum(t["conflict"] for t in ts),
             sum(t["c_warned"] for t in ts)]
        total = [x + y for x, y in zip(total, n)]
        print(f"| {repo} | {n[0]} | {n[1]} | {n[2]} ({n[3]}) |")
    print(f"| **Total** | **{total[0]}** | **{total[1]}** | **{total[2]} ({total[3]})** |\n")
    shared = [p for p in rows if p["shared"]]
    warned = sum(p[r] for p in rows for r in ("r1", "r2"))
    hits = sum(p[r] for p in shared for r in ("r1", "r2"))
    conflicts = [p for p in rows if p["conflict"]]
    print(f"{len(rows)} pairs, {len(shared)} overlapping, {len(conflicts)} real merge conflicts "
          f"({sum(p['conflict'] is None for p in shared)} unknown). Counts over both runs:")
    print(f"- overlapping pairs warned: {pct(hits, 2 * len(shared))}")
    print(f"- warnings that were real overlaps: {pct(hits, warned)}; "
          f"warning about every open PR: {pct(len(shared), len(rows))}")
    print(f"- real merge conflicts warned: {pct(sum(p[r] for p in conflicts for r in ('r1', 'r2')), 2 * len(conflicts))}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=["pairs", "summary"])
    {"pairs": make_pairs, "summary": summary}[ap.parse_args().step]()

"""The Claim dialog's file list: the files grouped by folder, and files worth suggesting.

Both are plain functions of paths, so the dialog in app.py only draws them.
"""
from pathlib import PurePosixPath

MAX_SUGGESTIONS = 6


def groups(files):
    """[(folder, [(path, name shown)])], in the order the files first appear.

    Files under the same top folder go together, under the deepest folder they all share
    ("evals/results/"), and show their path below it. Files at the root have folder "".
    """
    by_top = {}
    for f in files:
        by_top.setdefault(f.split("/", 1)[0] if "/" in f else "", []).append(f)
    out = []
    for top, paths in by_top.items():
        if not top:
            out.append(("", [(p, p) for p in paths]))
            continue
        common = []
        for parts in zip(*(p.split("/")[:-1] for p in paths)):
            if len(set(parts)) > 1:
                break
            common.append(parts[0])
        folder = "/".join(common) + "/"
        out.append((folder, [(p, p[len(folder):]) for p in paths]))
    return out


def suggestions(listed, worth_checking, importers, all_files, limit=MAX_SUGGESTIONS):
    """Files to offer next to the list, never one already listed: the files the AI read and
    marked worth checking, then files that import listed ones, then files beside listed ones."""
    folders = {str(PurePosixPath(f).parent) for f in listed}
    beside = [f for f in all_files if str(PurePosixPath(f).parent) in folders]
    seen, out = set(listed), []
    for f in [*worth_checking, *importers, *beside]:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out[:limit]


def clean(path):
    """A typed path as git lists it: no spaces around it, no leading "./" or "/"."""
    path = path.strip().replace("\\", "/")
    while path.startswith(("./", "/")):
        path = path[2:] if path.startswith("./") else path[1:]
    return path

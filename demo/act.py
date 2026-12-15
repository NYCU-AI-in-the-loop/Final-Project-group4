"""Play a teammate in the demo repository: start or merge a task's branch, as its owner.

    python demo/act.py start T5     # creates T5's branch with a commit: T5 is in progress
    python demo/act.py merge T2     # merges T2's branch like a pull request: T2 is done

Windows on the Plan view update by themselves within a few seconds.
"""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demo.make_demo_repo import Repo                     # noqa: E402
from impactmap import plan                                # noqa: E402
from impactmap.repo_scan import git                       # noqa: E402

DEFAULT_REPO = ROOT / "repos" / "bookshop"


def act(path, action, task_id):
    tasks, _ = plan.read(path, "main")
    task = next((t for t in tasks if t.id == task_id), None)
    if task is None or not task.branch:
        sys.exit(f"{task_id} is not a task with a branch in PLAN.md")
    r = Repo(path, date.today())
    who = task.owner if task.owner in ("alice", "bob", "carol", "dave", "erin") else "erin"
    branches = git(path, "branch", "--format=%(refname:short)").split()
    if action == "start":
        if task.branch in branches:
            sys.exit(f"{task.branch} already exists")
        r.git("switch", "-q", "-c", task.branch)
        f = task.files[0] if task.files else "README.md"
        (Path(path) / f).parent.mkdir(parents=True, exist_ok=True)
        with open(Path(path) / f, "a", encoding="utf-8") as out:
            out.write(f"\n# {task.title}: work in progress\n")
        r.commit(f"Start {task.title}", who, 0)
        r.git("switch", "-q", "main")
    elif action == "merge":
        if task.branch not in branches:
            sys.exit(f"{task.branch} does not exist: start it first")
        number = "".join(c for c in task.id if c.isdigit()) or "1"
        r.git("merge", "-q", "--no-ff", "-m", f"Merge pull request #{number} from bookshop/{task.branch}",
              task.branch, who=who)
        r.git("branch", "-q", "-D", task.branch)
    else:
        sys.exit("usage: python demo/act.py start|merge TASK_ID [REPO]")
    print(f"{action}: {task.id} {task.title} ({task.branch})")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    act(sys.argv[3] if len(sys.argv) > 3 else DEFAULT_REPO, sys.argv[1], sys.argv[2])

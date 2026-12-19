"""The Analysis view's summary: collisions and when each file can start, from git and PLAN.md only."""
from datetime import date

from impactmap.briefing import lines
from impactmap.diagram import Card
from impactmap.plan import Task

TODAY = date(2026, 12, 17)


def card(branch, author, files, issue=0):
    return Card(id=f"branch:{branch}", kind="branch", title=branch, author=author, files=files,
                issue=issue, branch=branch)


def task(id, owner, files, branch, start=date(2026, 12, 15), end=date(2026, 12, 20)):
    return Task(id, id, owner, start, end, branch=branch, files=files)


def test_no_collision_and_no_plan_says_start_now():
    out = lines(["a.py", "b.py"], [], [], {}, TODAY)
    assert out[0] == "Your change touches 2 files. Nobody else is working on them or on files that import them."
    assert "- **Now:** `a.py`, `b.py`." in out


def test_a_planned_task_on_my_file_is_waited_for_and_can_be_built_on():
    alice = card("feat/2-coupons", "alice", ["cart.py"])
    t2 = task("T2", "alice", ["cart.py"], "feat/2-coupons")
    out = lines(["cart.py", "new.py"], [(alice, "direct", ["cart.py"])], [t2], {"T2": "in progress"}, TODAY)
    assert out[0].endswith("collides with 1 piece of other work: alice (`feat/2-coupons`).")
    assert "- **Now:** `new.py`." in out
    assert ("- **After** alice's T2 (due 12/20) is merged: `cart.py`. "
            "Or start now on top of `feat/2-coupons`.") in out
    assert not any("No date" in line for line in out)


def test_unplanned_work_on_my_file_has_no_date_so_ask():
    bob = card("hotfix", "bob", ["cart.py"])
    out = lines(["cart.py"], [(bob, "direct", ["cart.py"])], [], {}, TODAY)
    assert not any("**Now:**" in line for line in out)       # cart.py is not free
    assert any(line.startswith("- **No date** for `cart.py`: bob's `hotfix`") for line in out)
    assert out[-1] == "No PLAN.md on the base branch, so there are no due dates to wait for."


def test_work_that_only_imports_mine_does_not_hold_my_files():
    carol = card("feat/ui", "carol", ["web.py"])
    out = lines(["cart.py"], [(carol, "imports", ["web.py"])], [], {}, TODAY)
    assert "- **Now:** `cart.py`." in out and not any("No date" in line for line in out)


def test_a_task_that_starts_later_goes_after_me():
    t5 = task("T5", "dave", ["cart.py"], "", start=date(2026, 12, 19), end=date(2026, 12, 22))
    out = lines(["cart.py"], [], [t5], {"T5": "not started"}, TODAY)
    assert "- **Now:** `cart.py`. Finish them before dave's T5 starts on 12/19." in out


def test_a_done_task_is_not_waited_for():
    t1 = task("T1", "dave", ["cart.py"], "feat/1")
    assert "- **Now:** `cart.py`." in lines(["cart.py"], [], [t1], {"T1": "done"}, TODAY)

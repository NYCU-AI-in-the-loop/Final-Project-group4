from impactmap.diagram import Card, collisions, overlaps, owned_by


def card(id, author, files=(), issue=0, kind="branch"):
    return Card(id=id, kind=kind, title=id, author=author, files=list(files), issue=issue)


def test_owned_by_matches_login_or_assignee_case_insensitively():
    assert owned_by(card("a", "KIKI"), "kiki")
    assert owned_by(card("a", "bob, kiki", kind="unknown"), "kiki")
    assert not owned_by(card("a", "bob"), "kiki")
    assert not owned_by(card("a", "bob"), "")


def test_someone_else_on_my_issue_is_a_direct_hit_even_without_files():
    mine = card("draft", "kiki", ["a.py"], issue=12, kind="draft")
    theirs = card("issue:12", "bob", issue=12, kind="unknown")
    other = card("branch:x", "carol", ["b.py"])
    assert collisions([mine, theirs, other], "draft", ["a.py"], ["b.py"], issue=12, me="kiki") == {
        "issue:12": ("direct", []), "branch:x": ("indirect", ["b.py"])}


def test_my_own_other_work_is_not_a_collision():
    mine = card("draft", "kiki", ["a.py"], kind="draft")
    old = card("issue:10", "kiki", ["a.py"], issue=10, kind="planned")
    assert collisions([mine, old], "draft", ["a.py"], [], me="kiki") == {}


def test_branch_without_a_pr_is_mine_by_email():
    branch = Card(id="branch:alice-local", kind="branch", title="x", author="Alice Smith", files=["a.py"],
                  email="alice@gmail.com")
    assert not owned_by(branch, "alice")
    assert owned_by(branch, "alice", emails=["alice@gmail.com"])
    assert collisions([branch], "draft", ["a.py"], [], me="alice", emails=["alice@gmail.com"]) == {}
    noreply = Card(id="branch:b", kind="branch", title="x", author="Alice Smith", files=[],
                   email="1+alice@users.noreply.github.com")
    assert owned_by(noreply, "alice")


def test_a_clicked_card_names_other_peoples_work_on_its_files_or_its_issue():
    clicked = card("pr:3", "alice", ["a.py", "b.py"], issue=12, kind="pr")
    same_file = card("branch:x", "bob", ["b.py", "c.py"])
    same_issue = card("issue:12", "carol", issue=12, kind="unknown")
    unrelated = card("branch:y", "dave", ["d.py"])
    assert overlaps(clicked, [clicked, unrelated, same_issue, same_file]) == [
        (same_file, ["b.py"]), (same_issue, [])]


def test_a_card_never_collides_with_its_own_authors_other_work():
    clicked = card("pr:3", "alice", ["a.py"], kind="pr")
    also_alice = card("branch:x", "Alice, bob", ["a.py"])
    assert overlaps(clicked, [clicked, also_alice]) == []

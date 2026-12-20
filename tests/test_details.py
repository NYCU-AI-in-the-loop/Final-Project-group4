"""The hover card (UI_ref H1, H2) and details panel (D1-D3) of a timeline card."""
from datetime import date

from impactmap import details, timeline
from impactmap.diagram import Card, overlaps
from impactmap.plan import Task

TODAY = date(2026, 12, 20)
ISSUES = {12: {"number": 12, "title": "Password reset", "url": "https://github.com/o/r/issues/12",
               "body": "## Steps\n- [x] Send a link\n- [ ] Expire it after **30** minutes", "assignees": ["wt"]}}
REPO = "https://github.com/o/r"


def bar(card_id, kind, title="t", people=("ann",), ongoing=True, url=""):
    return timeline.Bar(card_id, kind, title, "", list(people), date(2026, 12, 18), date(2026, 12, 23),
                        ongoing, url)


def test_a_branch_without_an_issue_is_named_by_its_branch_and_shows_its_latest_commit():
    card = Card(id="branch:origin/feat/x", kind="branch", title="origin/feat/x", author="ann",
                files=["app.py"], branch="feat/x")
    item = details.info(bar(card.id, "branch", "No linked issue"), card, commit=("Scroll to results", "12/19"),
                        repo_url=REPO)
    assert item.title == "feat/x" and item.mono_title
    assert ("No linked issue", "muted") in item.badges
    assert item.links == [("Open branch on GitHub", "https://github.com/o/r/tree/feat/x")]
    assert "Since 12/18, no planned end" == item.when
    assert "Scroll to results" in details.hover_html(item)
    assert "No collisions" in details.collisions_html(item)


def test_an_issue_shows_its_number_description_and_link_and_the_hover_card_its_first_lines():
    card = Card(id="issue:12", kind="planned", title="Password reset", author="wt", files=["a.py"], issue=12,
                url=ISSUES[12]["url"], since="2026-12-18T10:00:00Z")
    item = details.info(bar(card.id, "planned", "#12 Password reset"), card, issues=ISSUES)
    assert (item.number, item.title) == (12, "Password reset")
    assert item.description_label == "Issue description" and "- [ ] Expire" in item.description
    assert item.links == [("Open issue #12", ISSUES[12]["url"])]
    hover = details.hover_html(item)
    assert "Steps Send a link Expire it after 30 minutes" in hover and "##" not in hover
    assert "Double-click to open on GitHub" in hover


def test_assigned_without_files_cannot_be_checked_until_the_ai_guesses_them():
    card = Card(id="issue:12", kind="unknown", title="Password reset", author="wt", files=[], issue=12)
    item = details.info(bar(card.id, "unknown"), card, issues=ISSUES)
    assert not item.files_known and ("Files unknown", "info") in item.badges
    assert details.collisions_html(item) == ""
    assert "can't check" in details.hover_html(item)
    guessed = details.info(bar(card.id, "unknown"), card, issues=ISSUES, guess=["a.py"])
    assert guessed.files_known and guessed.guessed and guessed.files == ["a.py"]
    assert "AI guess" in details.files_html(guessed)


def test_collisions_list_my_task_first_then_other_work_and_its_files_are_red():
    card = Card(id="branch:b", kind="branch", title="b", author="ann", files=["src/a.py", "src/b.py"], branch="b")
    other = Card(id="branch:c", kind="branch", title="c", author="bob", files=["src/b.py"], branch="c")
    planned = details.task_card(Task("T3", "Front end", "carl", TODAY, TODAY, files=["src/a.py"]))
    found = details.collisions(card, overlaps(card, [card, other, planned]), ISSUES,
                               hit=("indirect", ["src/a.py"]), me="kiki")
    assert [(c.label, c.author, c.files) for c in found] == [
        ("Your task", "kiki", ["src/a.py"]), ("c", "bob", ["src/b.py"]), ("T3 Front end", "carl", ["src/a.py"])]
    item = details.info(bar(card.id, "branch"), card, found=found)
    box = details.collisions_html(item)
    assert "Collides with 3 pieces of work" in box and "imports these files" in box
    files = details.files_html(item)
    assert files.count("imd-hot") == 2 and "src/" in files and ">a.py</code>" in files


def test_finished_work_has_no_collision_box_and_other_peoples_text_is_escaped():
    evil = bar("pr:1", "merged", "<script>x</script>", people=["<img>"], url="https://github.com/o/r/pull/1")
    item = details.info(evil)
    assert item.finished and details.collisions_html(item) == ""
    out = details.hover_html(item) + details.head_html(item)
    assert "<script>" not in out and "<img>" not in out
    assert ("Open on GitHub", "https://github.com/o/r/pull/1") in item.links


def test_the_timeline_carries_each_hover_card_instead_of_a_plain_tooltip():
    cards = [Card(id="branch:a", kind="branch", title="a", author="ann", files=[], commits=["1"], branch="a"),
             Card(id="branch:b", kind="branch", title="b", author="bob", files=[], commits=["2"], branch="b")]
    bars = timeline.bars(cards, TODAY, {"1": "2026-12-16", "2": "2026-12-16"})
    out = timeline.html(bars, TODAY, hover={"branch:a": '<div class="imd imd-hc">A</div>'})
    a, b = out.split('data-id="branch:a"')[1], out.split('data-id="branch:b"')[1]
    assert a.split('data-id="branch:b"')[0].count('<template class="imt-hc-src"><div class="imd imd-hc">A</div></template>') == 1
    assert "imt-hc-src" not in b
    assert "title=" not in a.split(">")[0] and "title=" in b.split(">")[0]


def test_where_the_files_are_and_markdown_as_plain_text():
    assert details.folders_text(["app.py", "impactmap/x.py", "tests/t.py"]) == "in impactmap/, tests/ and the root"
    assert details.folders_text(["a/x", "b/x", "c/x", "d/x"]) == "in a/, b/ and 2 more folders"
    assert details.plain("See [the docs](http://x) and `code`\n\n```\nskip\n```", 100) == "See the docs and code"
    assert details.plain("x" * 300, 10) == "x" * 9 + "…"

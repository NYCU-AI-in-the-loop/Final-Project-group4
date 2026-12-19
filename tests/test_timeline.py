from datetime import date

from impactmap import github, timeline
from impactmap.diagram import Card
from impactmap.plan import Task

TODAY = date(2026, 12, 17)


def card(id, kind="branch", **kw):
    kw.setdefault("author", "zoe")
    return Card(id=id, kind=kind, title=kw.pop("title", id), files=[], **kw)


def bar(bars, card_id):
    return next(b for b in bars if b.card_id == card_id)


def test_dates_come_from_git_and_claims_and_open_work_lasts_a_few_days_but_at_least_to_today():
    cards = [card("branch:a", commits=["s1", "s2"], branch="a"),
             card("issue:7", kind="planned", issue=7, since="2026-12-15T08:00:00Z"),
             card("issue:8", kind="unknown", issue=8, author="ann, bob")]
    bars = timeline.bars(cards, TODAY, first_commit={"s1": "2026-12-12"})
    a, claimed, assigned = bar(bars, "branch:a"), bar(bars, "issue:7"), bar(bars, "issue:8")
    # Started 12/12: four days would end 12/15, but it is not merged, so it runs to today.
    assert (a.start, a.end, a.ongoing) == (date(2026, 12, 12), TODAY, True)
    assert (claimed.start, claimed.end) == (date(2026, 12, 15), date(2026, 12, 18))     # four days
    assert claimed.subtitle == "claimed 12/15"
    assert (assigned.start, assigned.end) == (TODAY, date(2026, 12, 20))
    assert assigned.people == ["ann", "bob"]


def test_a_plan_md_end_still_ahead_ends_the_bar_and_a_passed_one_is_said():
    cards = [card("branch:a", commits=["s1"], branch="a"), card("branch:b", commits=["s1"], branch="b", issue=5)]
    tasks = [Task("T1", "A", "zoe", date(2026, 12, 10), date(2026, 12, 19), branch="a"),
             Task("T2", "B", "zoe", date(2026, 12, 10), date(2026, 12, 15), issue=5)]
    bars = timeline.bars(cards, TODAY, {"s1": "2026-12-11"}, tasks)
    assert (bar(bars, "branch:a").end, bar(bars, "branch:a").ongoing) == (date(2026, 12, 19), False)
    b = bar(bars, "branch:b")
    assert b.ongoing and b.end == TODAY and "planned end 12/15 passed" in b.subtitle


def test_titles_name_the_issue_and_a_branch_without_one():
    cards = [card("branch:pr/9", kind="pr", pr=9, branch="30-export", issue=30, title="WIP export"),
             card("branch:chore", branch="chore/deps"),
             card("branch:pr/4", kind="pr", pr=4, branch="fix-x", title="Fix x")]
    bars = timeline.bars(cards, TODAY, issue_titles={30: "Add export to CSV"})
    assert (bar(bars, "branch:pr/9").title, bar(bars, "branch:pr/9").subtitle) == ("#30 Add export to CSV",
                                                                                  "PR #9 · 30-export")
    assert (bar(bars, "branch:chore").title, bar(bars, "branch:chore").subtitle) == ("No linked issue", "chore/deps")
    assert bar(bars, "branch:pr/4").title == "Fix x"


def test_the_users_draft_is_not_drawn():
    assert timeline.bars([card("draft", kind="draft")], TODAY) == []


def test_one_row_per_bar_earliest_first():
    first = {"1": "2026-12-11", "2": "2026-12-09"}
    cards = [card("a", commits=["1"]), card("b", commits=["2"]), card("c", kind="planned", since="2026-12-17")]
    assert [(b.card_id, b.row) for b in timeline.bars(cards, TODAY, first)] == [("b", 0), ("a", 1), ("c", 2)]


def test_columns_clip_at_the_window_and_keep_room_for_the_title():
    early = timeline.Bar("x", "branch", "", "", [], date(2026, 11, 1), TODAY, True)
    assert timeline.columns(early, TODAY) == (0, timeline.DAYS_BEFORE)            # clipped left, ends today
    planned = timeline.Bar("y", "branch", "", "", [], TODAY, TODAY, False)
    first, last = timeline.columns(planned, TODAY)
    assert last - first + 1 == timeline.MIN_COLUMNS
    far = timeline.Bar("z", "branch", "", "", [], TODAY, date(2027, 1, 30), False)
    assert timeline.columns(far, TODAY)[1] == timeline.DAYS_BEFORE + timeline.DAYS_AFTER   # clipped right


def test_html_escapes_other_peoples_text_and_gives_cards_an_id_and_github_link_to_click():
    evil = card("branch:x", branch="<b>x</b>", title="<script>alert(1)</script>", author="<img>",
                url='https://github.com/o/r/pull/1" onclick="x', commits=["1"], issue=0, kind="pr", pr=1)
    out = timeline.html(timeline.bars([evil], TODAY, {"1": "2026-12-16"}), TODAY)
    assert "<script>alert" not in out and "<b>x</b>" not in out and "<img>" not in out
    assert '" onclick="' not in out and 'onclick=' not in out.replace("&quot; onclick=&quot;", "")
    assert 'data-id="branch:x"' in out and 'data-url="https://github.com/o/r/pull/1&quot;' in out
    assert 'class="imt-day imt-today"' in out
    assert "Nobody has" in timeline.html([], TODAY)


def test_only_github_pages_are_opened_on_double_click():
    other = card("branch:y", url="javascript:alert(1)", commits=["1"], branch="y")
    out = timeline.html(timeline.bars([other], TODAY, {"1": "2026-12-16"}), TODAY)
    assert "data-url" not in out and 'data-id="branch:y"' in out


def test_with_my_task_colliding_cards_are_marked_and_the_rest_dimmed():
    cards = [card("branch:a", commits=["1"], branch="a"), card("branch:b", commits=["2"], branch="b"),
             card("branch:c", commits=["3"], branch="c")]
    bars = timeline.bars(cards, TODAY, {"1": "2026-12-14", "2": "2026-12-15", "3": "2026-12-16"})
    mine = timeline.my_bar("#36 Bulk delete", "claim · 4 files predicted", "kiki", TODAY)
    bars = timeline.with_mine(bars, mine)
    assert mine.row == 3 and (mine.start, mine.end) == (TODAY, date(2026, 12, 20))
    out = timeline.html(bars, TODAY, {"branch:a": ("same", "Same files"), "branch:b": ("imports", "<i>"),
                                      "draft": ("mine", "You · planned")})
    cls = {m[1]: m[0] for m in __import__("re").findall(r'class="([^"]*)" data-id="([^"]*)"', out)}
    assert "imt-same" in cls["branch:a"] and "imt-imports" in cls["branch:b"]
    assert "imt-dim" in cls["branch:c"] and "imt-mine" in cls["draft"]
    assert "Same files" in out and "&lt;i&gt;" in out and "You · planned" in out
    # Without my task nothing is dimmed.
    assert "imt-dim" not in timeline.html(bars, TODAY)


# --- Finished work, reached by scrolling back ---

def done(id, start, end, kind="merged", **kw):
    return {"id": id, "kind": kind, "title": kw.pop("title", id), "subtitle": "", "people": ["dave"],
            "start": start, "end": end, "url": "", "branch": "", **kw}


def test_finished_work_older_than_the_history_window_is_left_out_and_a_plan_branch_gives_the_title():
    old = (TODAY - __import__("datetime").timedelta(days=timeline.HISTORY_DAYS + 1)).isoformat()
    items = [done("a", "2026-12-01", "2026-12-05", branch="feat/1"), done("b", "2026-09-01", old),
             done("c", "2026-12-10", "2026-12-12", kind="weird")]
    tasks = [Task("T1", "Order history", "dave", date(2026, 12, 1), date(2026, 12, 5), branch="feat/1")]
    past = timeline.past_bars(items, TODAY, tasks)
    assert [(b.card_id, b.title, b.start, b.end, b.ongoing) for b in past] == [
        ("a", "T1 Order history", date(2026, 12, 1), date(2026, 12, 5), False)]


def test_finished_work_fills_free_days_in_existing_rows_and_never_moves_work_in_flight():
    open_bars = timeline.bars([card("branch:a", commits=["1"], branch="a"), card("branch:b", commits=["2"], branch="b")],
                              TODAY, {"1": "2026-12-14", "2": "2026-12-10"})
    rows = {b.card_id: b.row for b in open_bars}
    past = timeline.past_bars([done("old", "2026-12-01", "2026-12-08"),      # ends before both start
                               done("near", "2026-12-05", "2026-12-12"),     # overlaps b's row, not a's
                               done("long", "2026-11-20", "2026-12-13")],    # touches a's free day: new row
                              TODAY)
    drawn = {b.card_id: b.row for b in timeline.with_past(open_bars, past, TODAY)}
    assert {k: drawn[k] for k in rows} == rows == {"branch:b": 0, "branch:a": 1}
    assert drawn["near"] == 1 and drawn["old"] == 0 and drawn["long"] == 2


def test_the_chart_reaches_back_to_finished_work_with_today_marked_for_scrolling():
    open_bars = timeline.bars([card("branch:a", commits=["1"], branch="a")], TODAY, {"1": "2026-12-14"})
    short_chart = timeline.html(open_bars, TODAY)
    n = timeline.DAYS_BEFORE + timeline.DAYS_AFTER + 1
    assert f'--n:{n}"' in short_chart and f'data-today="{timeline.DAYS_BEFORE}"' in short_chart
    past = timeline.past_bars([done("done:pr/3", "2026-11-27", "2026-11-30")], TODAY)
    chart = timeline.html(timeline.with_past(open_bars, past, TODAY), TODAY)
    assert '--n:25"' in chart and 'data-today="20"' in chart   # 11/27 .. 12/21
    assert timeline.first_day(past, TODAY) == date(2026, 11, 27)


def test_finished_work_is_greyed_out_and_never_a_collision():
    open_bars = timeline.bars([card("branch:a", commits=["1"], branch="a")], TODAY, {"1": "2026-12-14"})
    past = timeline.past_bars([done("done:pr/3", "2026-12-01", "2026-12-05")], TODAY)
    out = timeline.html(timeline.with_past(open_bars, past, TODAY), TODAY, {"branch:a": ("same", "Same files")})
    cls = {m[1]: m[0] for m in __import__("re").findall(r'class="([^"]*)" data-id="([^"]*)"', out)}
    assert "imt-past" in cls["done:pr/3"] and "imt-dim" not in cls["done:pr/3"]
    assert "imt-same" in cls["branch:a"]
    assert "Merged" in timeline.legend({"merged"})


def test_merged_work_comes_from_merge_commits(tmp_path):
    from demo.make_demo_repo import PEOPLE, build
    from impactmap import repo_scan
    shop = build(tmp_path / "shop", today=TODAY)
    [item] = repo_scan.merged_work(shop, "main", "2026-11-01")
    assert (item["kind"], item["branch"], item["start"], item["end"]) == (
        "merged", "feat/1-order-history", "2026-12-12", "2026-12-13")
    assert item["subtitle"] == "PR #1 · merged 12/13" and item["people"] == [PEOPLE["dave"]]
    assert repo_scan.merged_work(shop, "main", "2026-12-14") == []


def test_closed_work_from_github_draws_an_issue_closed_by_a_pr_only_as_that_pr(monkeypatch):
    pulls = [{"number": 9, "title": "Export", "body": "Fixes #30", "head": {"ref": "export"},
              "user": {"login": "zoe"}, "created_at": "2026-12-02T01:00:00Z", "merged_at": "2026-12-06T01:00:00Z",
              "closed_at": "2026-12-06T01:00:00Z", "html_url": "https://github.com/o/r/pull/9"},
             {"number": 8, "title": "Try", "body": "", "head": {"ref": "try"}, "user": {"login": "bob"},
              "created_at": "2026-12-03T01:00:00Z", "merged_at": None, "closed_at": "2026-12-04T01:00:00Z",
              "html_url": "https://github.com/o/r/pull/8"},
             {"number": 2, "title": "Old", "body": "", "head": {"ref": "old"}, "user": {"login": "bob"},
              "created_at": "2026-01-01T01:00:00Z", "merged_at": None, "closed_at": "2026-02-01T01:00:00Z",
              "html_url": "https://github.com/o/r/pull/2"}]
    issues = [{"number": 30, "title": "Add export", "user": {"login": "ann"}, "assignees": [],
               "created_at": "2026-11-20T00:00:00Z", "closed_at": "2026-12-06T02:00:00Z",
               "html_url": "https://github.com/o/r/issues/30"},
              {"number": 31, "title": "Typo", "user": {"login": "ann"}, "assignees": [{"login": "cy"}],
               "created_at": "2026-12-01T00:00:00Z", "closed_at": "2026-12-02T00:00:00Z",
               "html_url": "https://github.com/o/r/issues/31"},
              {"number": 9, "pull_request": {}, "closed_at": "2026-12-06T01:00:00Z"}]
    monkeypatch.setattr(github, "api", lambda path: pulls if "/pulls" in path else issues)
    items = {i["id"]: i for i in github.closed_work("o", "r", "2026-11-01")}
    assert set(items) == {"done:pr/9", "done:pr/8", "done:issue/31"}
    assert (items["done:pr/9"]["kind"], items["done:pr/9"]["title"]) == ("merged", "#30 Add export")
    assert (items["done:pr/9"]["start"], items["done:pr/9"]["end"]) == ("2026-12-02", "2026-12-06")
    assert items["done:pr/8"]["kind"] == "closed" and "without merging" in items["done:pr/8"]["subtitle"]
    assert items["done:issue/31"]["people"] == ["cy"]


def test_initials():
    assert [timeline.initials(n) for n in ("Hans Liao", "hansliao2015", "vv-chang", "")] == ["HL", "HA", "VC", "?"]


def test_style_blocks_hold_nothing_that_looks_like_a_tag():
    """st.html's sanitizer drops a whole style block when its text contains something like a tag."""
    import re
    from impactmap import layout
    for css in (layout.CSS, timeline.CSS, timeline.STYLE):
        inner = css.strip().removeprefix("<style>").removesuffix("</style>")
        assert not re.search(r"<[/\w!]", inner)


def test_fresh_cards_glow():
    cards = [card("branch:a", commits=["1"], branch="a"), card("branch:b", commits=["2"], branch="b")]
    bars = timeline.bars(cards, TODAY, {"1": "2026-12-14", "2": "2026-12-15"})
    out = timeline.html(bars, TODAY, fresh={"branch:b"})
    cls = {m[1]: m[0] for m in __import__("re").findall(r'class="([^"]*)" data-id="([^"]*)"', out)}
    assert "imt-fresh" in cls["branch:b"] and "imt-fresh" not in cls["branch:a"]


def test_a_dragged_card_is_inserted_where_it_is_dropped_and_the_order_is_kept():
    cards = [card(f"branch:{x}", commits=[x], branch=x) for x in "abc"]
    days = {"a": "2026-12-14", "b": "2026-12-15", "c": "2026-12-16"}
    bars = timeline.bars(cards, TODAY, days)
    assert [b.card_id for b in bars] == ["branch:a", "branch:b", "branch:c"]        # earliest first
    order = timeline.move(bars, "branch:c", 0)          # the bottom card dropped at the top
    assert order == ["branch:c", "branch:a", "branch:b"]   # the others shift down, not swapped
    again = timeline.bars(cards, TODAY, days, order=order)
    assert [(b.card_id, b.row) for b in again] == [("branch:c", 0), ("branch:a", 1), ("branch:b", 2)]
    assert timeline.move(again, "branch:c", 2) == ["branch:a", "branch:b", "branch:c"]   # and back down
    # New work, not in the saved order, comes after it; unknown ids change nothing.
    more = timeline.bars(cards + [card("branch:d", commits=["d"], branch="d")], TODAY,
                         {**days, "d": "2026-12-10"}, order=order)
    assert [b.card_id for b in more][-1] == "branch:d"
    assert timeline.move(again, "nope", 0) == order


def test_my_task_starts_at_the_bottom_and_can_be_dragged_like_the_rest():
    cards = [card("branch:a", commits=["1"], branch="a"), card("branch:b", commits=["2"], branch="b")]
    days = {"1": "2026-12-14", "2": "2026-12-15"}
    mine = lambda: timeline.my_bar("Mine", "new feature", "me", TODAY)
    bars = timeline.with_mine(timeline.bars(cards, TODAY, days), mine())
    assert [(b.card_id, b.row) for b in bars] == [("branch:a", 0), ("branch:b", 1), ("draft", 2)]
    out = timeline.html(bars, TODAY, {"draft": ("mine", "You")})
    assert 'data-id="branch:a" data-row="0"' in out and 'data-id="draft" data-row="2"' in out
    order = timeline.move(bars, "draft", 0)
    assert order == ["draft", "branch:a", "branch:b"]
    again = timeline.with_mine(timeline.bars(cards, TODAY, days, order=order), mine(), order=order)
    assert sorted((b.row, b.card_id) for b in again) == [(0, "draft"), (1, "branch:a"), (2, "branch:b")]


def test_finished_bars_are_never_dragged():
    past = timeline.past_bars([{"id": "done:1", "kind": "merged", "title": "x", "start": "2026-12-10",
                                "end": "2026-12-11"}], TODAY)
    assert 'data-row="' not in timeline.html(timeline.with_past([], past, TODAY), TODAY)

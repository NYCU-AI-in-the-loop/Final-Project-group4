"""Recognising the user's own commits from their GitHub login, strictly (issue #22)."""
from impactmap.identity import describe, is_me, suggestions


def test_name_equal_to_login_case_insensitively():
    assert is_me("Alice", "a@x", "alice")
    assert not is_me("Alice Smith", "alice@gmail.com", "alice")      # a guess: left to the user


def test_github_noreply_emails_in_both_formats():
    assert is_me("Alice Smith", "alice@users.noreply.github.com", "alice")
    assert is_me("Alice Smith", "12345678+Alice@users.noreply.github.com", "alice")
    assert not is_me("Alicia", "12345678+alicia@users.noreply.github.com", "alice")
    assert not is_me("Bob", "alice@users.noreply.github.com.evil", "alice")


def test_emails_the_user_picked():
    assert is_me("Alice Smith", "Alice@Gmail.com", "alice", emails=["alice@gmail.com"])
    assert is_me("Alice Smith", "alice@gmail.com", "", emails=[" ALICE@gmail.com "])
    assert not is_me("Alice Smith", "alice@gmail.com", "alice", emails=["other@gmail.com"])


def test_nothing_is_me_without_a_login_or_emails():
    assert not is_me("", "", "")
    assert not is_me("alice", "alice@users.noreply.github.com", "")


def test_suggestions_put_likely_matches_first_and_leave_out_automatic_ones():
    authors = [("Bob", "bob@x"), ("Alice Smith", "alice@gmail.com"), ("Ali", "ali@x"),
               ("alice", "a1@x"), ("Alice Smith", "1+alice@users.noreply.github.com"), ("Al", "a.l@school.edu")]
    assert suggestions(authors, "alice") == [
        ("Alice Smith", "alice@gmail.com", True),        # email local part = login
        ("Al", "a.l@school.edu", False),
        ("Ali", "ali@x", False),                         # "ali" is in "alice", but too short to suggest
        ("Bob", "bob@x", False),
    ]                                                    # name = login and noreply: excluded already


def test_suggestions_match_a_short_git_name_inside_the_login():
    assert suggestions([("Kiki", "k123@school.edu"), ("Hans", "h@x")], "kiki0518")[0] == ("Kiki", "k123@school.edu", True)
    assert suggestions([("Kiki", "k123@school.edu")], "")[0] == ("Kiki", "k123@school.edu", False)


def test_suggestions_normalise_the_login_like_names_and_emails():
    assert suggestions([("H L", "hansliao@gmail.com")], "hans-liao")[0][2]
    assert suggestions([("H L", "hans.liao@gmail.com")], "Hans_Liao")[0][2]


def test_suggestions_do_not_search_for_a_short_login_inside_other_names():
    assert suggestions([("Alice Smith", "alice@x"), ("Sal", "sal@x")], "al") == [
        ("Alice Smith", "alice@x", False), ("Sal", "sal@x", False)]
    assert suggestions([("A L", "al@school.edu")], "al")[0][2]    # equal still counts


def test_describe_says_what_is_hidden_right_now():
    assert describe("tiangolo", []) == (
        "Hiding work by tiangolo: commits named tiangolo or from that login's GitHub noreply email. "
        "Pick your other emails under \"Also me\" in the results.")
    assert describe("tiangolo", ["tiangolo@gmail.com", "t@school.edu"]) == (
        "Hiding work by tiangolo: commits named tiangolo or from that login's GitHub noreply email, "
        "and 2 picked emails: tiangolo@gmail.com, t@school.edu.")
    assert describe(" ", ["t@school.edu"]) == (
        "Hiding commits from 1 picked email: t@school.edu. Enter your GitHub login above to also hide "
        "your PRs and noreply commits.")
    assert describe("tiangolo", [], hint=False) == (
        "Hiding work by tiangolo: commits named tiangolo or from that login's GitHub noreply email.")
    assert describe("t", ["t@x"], fmt=lambda s: f"`{s}`") == (
        "Hiding work by `t`: commits named `t` or from that login's GitHub noreply email, and 1 picked email: `t@x`.")
    assert describe("", []) == "Nothing is hidden: enter your GitHub login above, or pick your emails under \"Also me\" in the results."

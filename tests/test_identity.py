"""Recognising the user's own commits from their GitHub login, strictly (issue #22)."""
from impactmap.identity import is_me


def test_name_equal_to_login_case_insensitively():
    assert is_me("Alice", "a@x", "alice")
    assert not is_me("Alice Smith", "alice@gmail.com", "alice")      # a guess: left to the user


def test_github_noreply_emails_in_both_formats():
    assert is_me("Alice Smith", "alice@users.noreply.github.com", "alice")
    assert is_me("Alice Smith", "12345678+Alice@users.noreply.github.com", "alice")
    assert not is_me("Alicia", "12345678+alicia@users.noreply.github.com", "alice")
    assert not is_me("Bob", "alice@users.noreply.github.com.evil", "alice")


def test_emails_given_on_the_command_line():   # cli --exclude-email
    assert is_me("Alice Smith", "Alice@Gmail.com", "alice", emails=["alice@gmail.com"])
    assert is_me("Alice Smith", "alice@gmail.com", "", emails=[" ALICE@gmail.com "])
    assert not is_me("Alice Smith", "alice@gmail.com", "alice", emails=["other@gmail.com"])


def test_nothing_is_me_without_a_login_or_emails():
    assert not is_me("", "", "")
    assert not is_me("alice", "alice@users.noreply.github.com", "")

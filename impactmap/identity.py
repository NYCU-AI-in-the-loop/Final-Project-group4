"""Whether a commit author is the user, from their GitHub login (issue #22).

Git commits carry a name and an email, never a GitHub login, and names are not unique. So only
what is certain counts automatically: a name equal to the login, or the login's GitHub noreply
address. Any other email of the user's counts only when given (the CLI's --exclude-email).
"""
import re

NOREPLY = re.compile(r"(?:\d+\+)?([^@+]+)@users\.noreply\.github\.com", re.IGNORECASE)


def is_me(name, email, login, emails=()):
    """True if the author `name` <`email`> is the user with GitHub `login`, or one of `emails`."""
    email = (email or "").strip().lower()
    if email and email in {e.strip().lower() for e in emails}:
        return True
    login = (login or "").strip().lower()
    if not login:
        return False
    noreply = NOREPLY.fullmatch(email)
    return (name or "").strip().lower() == login or bool(noreply and noreply.group(1) == login)

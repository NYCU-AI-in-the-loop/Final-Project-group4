"""Whether a commit author is the user, from their GitHub login (issue #22).

Git commits carry a name and an email, never a GitHub login, and names are not unique. So only
what is certain counts automatically: a name equal to the login, or the login's GitHub noreply
address. Any other email of the user's counts only when the user picked it.
"""
import re

NOREPLY = re.compile(r"(?:\d+\+)?([^@+]+)@users\.noreply\.github\.com", re.IGNORECASE)


def is_me(name, email, login, emails=()):
    """True if the author `name` <`email`> is the user with GitHub `login`, or one of their picked `emails`."""
    email = (email or "").strip().lower()
    if email and email in {e.strip().lower() for e in emails}:
        return True
    login = (login or "").strip().lower()
    if not login:
        return False
    noreply = NOREPLY.fullmatch(email)
    return (name or "").strip().lower() == login or bool(noreply and noreply.group(1) == login)


MIN_HINT = 4   # characters a name or email must share with the login to be suggested


def _letters(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _looks_like(text, login):
    """One contains the other, ignoring case and punctuation; the shorter needs MIN_HINT characters."""
    text, login = _letters(text), _letters(login)
    if not text or not login:
        return False
    return text == login or (len(login) >= MIN_HINT and login in text) or (len(text) >= MIN_HINT and text in login)


def suggestions(authors, login):
    """[(name, email, maybe_me)] for the "Also me" list: one per email, likely matches first.

    `authors` are (name, email) pairs from git. Authors is_me() already recognises are left out.
    `maybe_me` is only a hint (the email's local part or the name resembles the login); nothing
    is excluded until the user picks it.
    """
    login = (login or "").strip().lower()
    seen, result = set(), []
    for name, email in authors:
        email = (email or "").strip().lower()
        if not email or email in seen or is_me(name, email, login):
            continue
        seen.add(email)
        local = email.split("@")[0].split("+")[-1]
        maybe = bool(login) and (_looks_like(local, login) or _looks_like(name, login))
        result.append((name, email, maybe))
    return sorted(result, key=lambda a: (not a[2], a[0].lower(), a[1]))


def describe(login, emails, hint=True, fmt=str):
    """One sentence saying whose work is hidden right now, so a login typed but not yet applied shows.

    `hint`: point to the "Also me" list (left out right above it). `fmt` formats the login and
    each email, e.g. as markdown code so the UI shows them literally.
    """
    login = (login or "").strip()
    emails = [e.strip() for e in emails if e.strip()]
    picked = f"{len(emails)} picked email{'s' if len(emails) != 1 else ''}: {', '.join(map(fmt, emails))}"
    if login:
        auto = f"Hiding work by {fmt(login)}: commits named {fmt(login)} or from that login's GitHub noreply email"
        if emails:
            return f"{auto}, and {picked}."
        return f"{auto}." + (' Pick your other emails under "Also me" in the results.' if hint else "")
    if emails:
        return f"Hiding commits from {picked}. Enter your GitHub login above to also hide your PRs and noreply commits."
    return 'Nothing is hidden: enter your GitHub login above, or pick your emails under "Also me" in the results.'

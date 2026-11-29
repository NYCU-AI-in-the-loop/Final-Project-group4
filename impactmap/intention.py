"""What the user wants to do, from one text box: "Add password reset by email" or "I'm working on #12"."""
import re

# "#12" as a word: not "abc#12", not a URL fragment like ".../issues#12".
ISSUE_REF = re.compile(r"(?<![\w/&])#(\d+)\b")


def referenced_issue(text, issues):
    """(the first open issue mentioned in `text` or None, mentioned numbers that are not open issues)."""
    by_number = {i["number"]: i for i in issues}
    numbers = [int(n) for n in ISSUE_REF.findall(text)]
    unknown = [n for n in numbers if n not in by_number]
    found = next((by_number[n] for n in numbers if n in by_number), None)
    return found, unknown

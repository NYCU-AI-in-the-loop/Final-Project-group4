"""Claim comments: the one comment Impact Map keeps on an issue to say who will touch which files.

The top of the comment is for people; a hidden HTML comment at the bottom carries the same
facts as JSON so the tool can read them back without parsing prose:

    <!-- impactmap:v1 {"user": "kiki", "files": ["a.py"], "status": "planned"} -->

The version tag lets a later format coexist with comments already posted on GitHub.
"""
import json
import re
from dataclasses import dataclass

MARKER_RE = re.compile(r"<!--\s*impactmap:v1\s+(\{.*?\})\s*-->", re.S)
ANY_MARKER_RE = re.compile(r"<!--\s*impactmap:")


class BadClaim(ValueError):
    """The comment has an impactmap marker, but its data cannot be read."""


@dataclass
class Claim:
    user: str
    files: list
    status: str = "planned"
    issue: int = 0
    comment_id: int = 0
    updated_at: str = ""          # ISO time from GitHub


def build(user, files, overlaps=()):
    """Markdown for a claim comment.

    `overlaps`: [(label, author, shared_files)], e.g. ("#24", "bob", ["models.py"]).
    Other people are referenced by issue/branch, never @mentioned, so nobody gets notified.
    """
    lines = [f"🗺️ **Impact Map: {user} is starting work on this issue**", "", "Expected to touch:"]
    lines += [f"- `{f}`" for f in files] or ["- (no files listed yet)"]
    for label, author, shared in overlaps:
        lines += ["", f"⚠ Possible overlap: {label} ({author}) also edits "
                  + ", ".join(f"`{f}`" for f in shared)]
    data = json.dumps({"user": user, "files": list(files), "status": "planned"}, ensure_ascii=False)
    # "--" can only occur inside JSON strings, where \u002d decodes back to "-". Without this,
    # a name containing "-->" would end the HTML comment early.
    data = data.replace("--", "-\\u002d")
    lines += ["", f"<!-- impactmap:v1 {data} -->"]
    return "\n".join(lines)


def parse(body):
    """Claim from a comment body; None if it is not an Impact Map comment.

    Raises BadClaim if it is one but its data is unreadable (edited by hand, newer format...).
    """
    m = MARKER_RE.search(body or "")
    if not m:
        if ANY_MARKER_RE.search(body or ""):
            raise BadClaim("unknown impactmap comment version")
        return None
    try:
        data = json.loads(m.group(1))
        user, files = data["user"], data["files"]
    except (ValueError, KeyError, TypeError) as e:
        raise BadClaim(f"unreadable impactmap data: {e}") from e
    if not isinstance(user, str) or not isinstance(files, list) or not all(isinstance(f, str) for f in files):
        raise BadClaim("impactmap data has the wrong types")
    return Claim(user=user, files=files, status=str(data.get("status", "planned")))

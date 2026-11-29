"""The model's JSON can come with extra text around it (found by the prompt test suite, case R8)."""
import json
from types import SimpleNamespace

import pytest

from impactmap.predictor import predict

PAYLOAD = json.dumps({"off_topic": False, "files": [{"path": "api/auth.py", "reason": "x", "confidence": 0.9}]})


def client_returning(text):
    reply = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))


@pytest.mark.parametrize("text", [
    PAYLOAD + "\n\nNote: the tests may need updating too.",           # what R8 returned
    "Here are the files:\n" + PAYLOAD,
    "```json\n" + PAYLOAD + "\n```\nThese are my best guesses.",
])
def test_json_with_extra_text_is_still_read(text, monkeypatch):
    monkeypatch.delenv("IMPACTMAP_MOCK", raising=False)
    result = predict("Update the auth flow", ["api/auth.py"], provider="claude", client=client_returning(text))
    assert result.source == "ai" and [p.path for p in result.files] == ["api/auth.py"]


def test_text_without_json_still_falls_back(monkeypatch):
    monkeypatch.delenv("IMPACTMAP_MOCK", raising=False)
    result = predict("Update the auth flow", ["api/auth.py"], provider="claude", client=client_returning("Sorry."))
    assert result.source == "keyword"

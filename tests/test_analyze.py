import json
import subprocess
from types import SimpleNamespace

import pytest

from impactmap import repo_scan
from impactmap.analyze import analyze, for_user, next_steps
from impactmap.predictor import OffTopic, predict, predict_keywords


def run(repo, *args, author="alice", email=None):
    email = email or f"{author}@x"
    env = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": email, "GIT_COMMITTER_NAME": author,
           "GIT_COMMITTER_EMAIL": email, "PATH": "/usr/bin:/bin:/opt/homebrew/bin"}
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def write(repo, path, text):
    p = repo / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


@pytest.fixture
def repo(tmp_path):
    run(tmp_path, "init", "-b", "main")
    write(tmp_path, "api/auth.py", "def login(): pass\n")
    write(tmp_path, "api/users.py", "from api.auth import login\n")
    write(tmp_path, "web/src/Login.tsx", "import { login } from './client'\n")
    write(tmp_path, "web/src/client.ts", "export const login = 1\n")
    write(tmp_path, "README.md", "demo\n")
    write(tmp_path, ".github/CODEOWNERS", "/web/ @frontend-team\n")
    run(tmp_path, "add", ".")
    run(tmp_path, "commit", "-m", "init")
    # bob works on auth in an unmerged branch
    run(tmp_path, "switch", "-c", "bob-auth")
    write(tmp_path, "api/auth.py", "def login(): return 1\n")
    run(tmp_path, "commit", "-am", "auth", author="bob")
    # carol's branch is already merged -> must not be reported
    run(tmp_path, "switch", "main")
    run(tmp_path, "switch", "-c", "carol-done")
    write(tmp_path, "README.md", "demo 2\n")
    run(tmp_path, "commit", "-am", "docs", author="carol")
    run(tmp_path, "switch", "main")
    run(tmp_path, "merge", "--ff-only", "carol-done")
    return tmp_path


def fake_client(payload):
    msg = SimpleNamespace(content=json.dumps(payload))
    create = lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=msg)])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_in_flight_skips_merged_branches(repo):
    branches = repo_scan.in_flight_branches(repo, "main")
    assert [(b.name, b.author, b.files, b.email) for b in branches] == [("bob-auth", "bob", ["api/auth.py"], "bob@x")]


def test_recent_authors_tell_people_apart_by_email(repo):
    # Two people named Alex; one person who changed her name and the case of her email.
    for name, email in [("Alex", "alex.a@x"), ("Alex", "alex.b@x"), ("Alice", "Alice.S@x"), ("Alice Smith", "alice.s@x")]:
        write(repo, "api/auth.py", f"# {name} {email}\n")
        run(repo, "commit", "-am", "edit", author=name, email=email)
    assert repo_scan.recent_authors(repo)["api/auth.py"] == {
        ("Alex", "alex.a@x"): 1, ("Alex", "alex.b@x"): 1, ("Alice Smith", "alice.s@x"): 2, ("alice", "alice@x"): 1}


def test_import_graph_python_and_ts(repo):
    g = repo_scan.import_graph(repo, repo_scan.list_files(repo))
    assert g["api/users.py"] == {"api/auth.py"}
    assert g["web/src/Login.tsx"] == {"web/src/client.ts"}


def test_codeowners():
    rules = [("/web/", ["@fe"]), ("*.py", ["@py"])]
    assert repo_scan.owners_for(rules, "web/src/a.ts") == ["@fe"]
    assert repo_scan.owners_for(rules, "api/x.py") == ["@py"]
    assert repo_scan.owners_for(rules, "docs/web/a.md") == []


def test_analyze_flags_conflict_and_dependent(repo):
    client = fake_client({"off_topic": False, "files": [
        {"path": "api/auth.py", "reason": "login logic", "confidence": 0.9},
        {"path": "api/ghost.py", "reason": "made up", "confidence": 0.5}]})
    report = analyze(repo, "Add password reset to login", me="alice",
                     predictor=lambda d, f, readme="", **kw: predict(d, f, readme, client=client))
    rows = {r.path: r for r in report.rows}
    assert rows["api/auth.py"].risk == "high"
    assert rows["api/auth.py"].branches == [("bob-auth", "bob")]
    assert rows["api/users.py"].kind == "imports a predicted file"
    assert "api/ghost.py" not in rows
    assert any("do not exist" in w for w in report.warnings)
    assert report.rows[0].path == "api/auth.py"


def test_llm_failure_falls_back_to_keywords(repo):
    def boom(**kw):
        raise ConnectionError("no network")
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=boom)))
    result = predict("change the auth login flow", repo_scan.list_files(repo), client=client)
    assert result.source == "keyword"
    assert result.files[0].path == "api/auth.py"
    assert "unavailable" in result.warnings[0]


def test_keyword_fallback_without_matches_is_an_empty_result(repo):
    """Issue #19: no matching path must give a no-result state with next steps, not an empty map."""
    def keywords_only(description, files, **kw):
        return predict_keywords(description, files)
    report = analyze(repo, "Add password reset by email", predictor=keywords_only)
    assert report.source == "keyword"
    assert report.empty
    assert "No file paths matched" in report.warnings[-1]
    steps = next_steps(report)
    assert any("API key" in s for s in steps) and any("file or folder names" in s for s in steps)


def test_report_with_files_is_not_empty(repo):
    def keywords_only(description, files, **kw):
        return predict_keywords(description, files)
    assert not analyze(repo, "change the auth login flow", predictor=keywords_only).empty


def test_bad_input():
    with pytest.raises(ValueError):
        predict("  ", ["a.py"])
    with pytest.raises(OffTopic):
        predict("what is the weather today", ["a.py"], client=fake_client({"off_topic": True, "files": []}))


def test_nested_package_root(tmp_path):
    run(tmp_path, "init", "-b", "main")
    write(tmp_path, "lab/src/board/board/tasks.py", "x = 1\n")
    write(tmp_path, "lab/src/board/board/cli.py", "from board import tasks\n")
    write(tmp_path, "lab/src/board/board/report.py", "from board.tasks import x\n")
    run(tmp_path, "add", ".")
    run(tmp_path, "commit", "-m", "init")
    g = repo_scan.import_graph(tmp_path, repo_scan.list_files(tmp_path))
    assert g["lab/src/board/board/cli.py"] == {"lab/src/board/board/tasks.py"}
    assert g["lab/src/board/board/report.py"] == {"lab/src/board/board/tasks.py"}


def test_file_without_recent_commits(repo):
    client = fake_client({"off_topic": False, "files": [{"path": "api/auth.py", "reason": "x", "confidence": 0.9}]})
    report = analyze(repo, "Add password reset to login", me="alice", days=0,
                     predictor=lambda d, f, readme="", **kw: predict(d, f, readme, client=client))
    assert report.rows[0].recent == []


def picked(repo, me, emails=(), **kw):
    """analyze() with every file predicted, so each file's recent authors are in the report."""
    files = repo_scan.list_files(repo)
    client = fake_client({"off_topic": False, "files": [{"path": f, "reason": "x", "confidence": 0.5} for f in files]})
    return analyze(repo, "Add password reset to login", me=me, exclude_emails=emails, base="main",
                   predictor=lambda d, f, readme="", **k: predict(d, f, readme, client=client), **kw)


def recent(report, path):
    return dict(next(r for r in report.rows if r.path == path).recent)


@pytest.fixture
def people(repo):
    """Alice commits as "Alice Smith" from her laptop and through GitHub's web UI; two people are named Alex."""
    for name, email, text in [("Alice Smith", "alice@gmail.com", "1"), ("Alice Smith", "9+alice@users.noreply.github.com", "2"),
                              ("Alex", "alex.a@x", "3"), ("Alex", "alex.b@x", "4")]:
        write(repo, "api/users.py", f"from api.auth import login  # {text}\n")
        run(repo, "commit", "-am", "edit", author=name, email=email)
    run(repo, "switch", "-c", "alice-local")              # Alice's branch without a PR
    write(repo, "web/src/client.ts", "export const login = 2\n")
    run(repo, "commit", "-am", "wip", author="Alice Smith", email="alice@gmail.com")
    run(repo, "switch", "main")
    return repo


def test_own_commits_by_another_name_need_the_email(people):
    report = picked(people, "alice")
    assert recent(report, "api/users.py") == {"Alice Smith": 1, "Alex": 1}      # noreply commit left out
    assert "alice-local" in [b.name for b in report.branches]
    report = picked(people, "alice", emails=["alice@gmail.com"])
    assert "Alice Smith" not in recent(report, "api/users.py")
    assert "alice-local" not in [b.name for b in report.branches]


def test_people_with_the_same_name_are_excluded_separately(people):
    rows = next(r for r in picked(people, "", emails=["alex.a@x"]).rows if r.path == "api/users.py").recent
    assert [name for name, _ in rows].count("Alex") == 1


def test_changing_who_i_am_needs_no_new_analysis(people):
    calls = []
    files = repo_scan.list_files(people)
    client = fake_client({"off_topic": False, "files": [{"path": f, "reason": "x", "confidence": 0.5} for f in files]})

    def predictor(d, f, readme="", **k):
        calls.append(d)
        return predict(d, f, readme, client=client)

    report = analyze(people, "Add password reset to login", base="main", predictor=predictor)
    client_ts = next(r for r in report.rows if r.path == "web/src/client.ts")
    assert client_ts.risk == "high"                    # Alice's own branch, seen by nobody in particular

    mine = for_user(report, "alice", ["alice@gmail.com"])
    assert calls == ["Add password reset to login"]    # the AI was asked once
    again = picked(people, "alice", ["alice@gmail.com"])
    assert (mine.rows, mine.branches) == (again.rows, again.branches)
    assert next(r for r in mine.rows if r.path == "web/src/client.ts").risk == "medium"   # only CODEOWNERS left
    assert for_user(mine, "", []) == report            # and back

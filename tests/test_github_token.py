"""The GitHub token typed on the start page: per session, never in git's arguments."""
import threading

from impactmap import github


def test_a_typed_token_wins_over_env_and_empty_falls_back(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "from-env")
    github.use_token("typed ")
    assert github.token() == "typed"
    github.use_token("")
    assert github.token() == "from-env"


def test_a_token_set_in_one_session_is_not_seen_by_another(monkeypatch):
    """Streamlit runs each session's script in its own thread: a token must stay in its thread."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    seen = {}

    def session(name, value):
        github.use_token(value)
        seen[name] = github.token()

    one = threading.Thread(target=session, args=("one", "secret-1"))
    one.start(), one.join()
    two = threading.Thread(target=lambda: seen.update(two=github.token()))
    two.start(), two.join()
    assert seen == {"one": "secret-1", "two": ""}


def test_cloning_sends_the_token_in_the_environment_never_in_the_arguments(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(github, "git", lambda repo, *args, env=None: calls.append((args, env)) or "")
    monkeypatch.setattr(github, "open_prs", lambda owner, name: [])
    github.use_token("secret-token")
    try:
        github.prepare("https://github.com/o/r", cache_dir=tmp_path)
    finally:
        github.use_token("")
    clone_args, clone_env = calls[0]
    assert "clone" in clone_args
    assert not any("secret" in a or "Authorization" in a for args, _ in calls for a in args)
    assert clone_env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader"
    assert clone_env["GIT_CONFIG_VALUE_0"].startswith("Authorization: Basic ")


def test_no_token_means_no_auth_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    github.use_token("")
    assert github.git_auth_env() is None


def test_every_dialog_sets_the_session_token_first():
    """A button inside a dialog reruns only the dialog, where the token from the last full run is
    gone (PR #43 review: a claim posted without it). AppTest reruns the whole page, so it cannot
    show this; every dialog must set the token itself before anything else."""
    import ast
    from pathlib import Path
    tree = ast.parse((Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8"))
    dialogs = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
               and any("dialog" in ast.unparse(d) for d in f.decorator_list)]
    assert len(dialogs) >= 5
    for f in dialogs:
        body = [s for s in f.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        assert ast.unparse(body[0]) == "use_session_token()", f.name


def test_a_shared_server_opens_github_urls_only(monkeypatch):
    """IMPACTMAP_GITHUB_ONLY=1: a folder path is refused, so nobody opens a clone on the server
    (e.g. a private one another visitor opened with a token) without GitHub checking access."""
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    root = str(Path(__file__).resolve().parent.parent)            # a git repository on this machine

    monkeypatch.setenv("IMPACTMAP_MOCK", "1")
    monkeypatch.setenv("IMPACTMAP_GITHUB_ONLY", "1")
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["repo"] = root                              # as if typed on the start page
    app.run()
    assert not app.exception
    assert any("is not a GitHub URL" in e.value for e in app.error)

    monkeypatch.setenv("IMPACTMAP_GITHUB_ONLY", "0")              # local use: the folder opens
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["repo"] = root
    app.run()
    assert not app.exception and not app.error


def test_a_shared_server_never_uses_github_token_from_the_environment(monkeypatch):
    """On Streamlit Cloud a GITHUB_TOKEN secret would make every visitor act as its owner."""
    monkeypatch.setenv("GITHUB_TOKEN", "owners-token")
    monkeypatch.setenv("IMPACTMAP_GITHUB_ONLY", "1")
    github.use_token("")
    assert github.token() == ""
    github.use_token("visitors-own")
    assert github.token() == "visitors-own"
    github.use_token("")
    monkeypatch.setenv("IMPACTMAP_GITHUB_ONLY", "0")
    assert github.token() == "owners-token"                 # on your own machine .env still works

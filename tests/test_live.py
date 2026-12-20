"""live.watch(): a page fetches from GitHub as soon as GitHub's branches change (fake poll, no network)."""
import subprocess


def watch_page(repo, heads_file):
    """A page that only runs live.watch(), with a poll that reads 'GitHub's branches' from a file."""
    from pathlib import Path
    import streamlit as st
    from impactmap import live
    st.session_state["plan_polled_at"] = 0          # poll on every run, not only every POLL_SECONDS
    live.watch(repo, 0, lambda: Path(heads_file).read_text())


def test_a_change_in_githubs_branches_fetches_once(tmp_path):
    from streamlit.testing.v1 import AppTest
    from impactmap import live
    repo = tmp_path / 'clone'
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    heads = tmp_path / 'heads'
    heads.write_text('aaa\trefs/heads/main\n')
    page = AppTest.from_function(watch_page, args=(str(repo), str(heads)))
    page.run()
    assert live.FETCH_KEY not in page.session_state                    # first look: nothing to compare
    page.run()
    assert live.FETCH_KEY not in page.session_state                    # nothing changed: no fetch
    heads.write_text('aaa\trefs/heads/main\nbbb\trefs/heads/impactmap/plan\n')     # a teammate saved the plan
    page.run()
    assert page.session_state[live.FETCH_KEY] == 1
    page.run()
    assert page.session_state[live.FETCH_KEY] == 1                     # fetched once per change


def test_remote_heads_uses_git_not_the_api_and_never_waits_for_a_password(monkeypatch):
    from impactmap import github
    seen = {}

    def fake_git(repo, *args, env=None, input=None, timeout=None):
        seen.update(args=args, env=env, timeout=timeout)
        return 'aaa\trefs/heads/main\n'
    monkeypatch.setattr(github, 'git', fake_git)
    github.use_token('github_pat_secret')
    try:
        assert github.remote_heads('/clone', 'org', 'repo') == 'aaa\trefs/heads/main\n'
    finally:
        github.use_token(None)
    # No credential helper: Git Credential Manager would open a login window on every poll.
    assert seen['args'] == ('-c', 'credential.helper=', 'ls-remote', '--heads', 'https://github.com/org/repo.git')
    assert 'github_pat_secret' not in ' '.join(seen['args'])          # git() shows its arguments in errors
    assert seen['env']['GIT_TERMINAL_PROMPT'] == '0' and seen['env']['GIT_CONFIG_KEY_0'].endswith('extraHeader')
    assert seen['timeout'] == github.LS_REMOTE_SECONDS


def test_git_gives_up_after_its_timeout(tmp_path):
    import pytest
    from impactmap.repo_scan import git
    with pytest.raises(RuntimeError, match='longer than'):
        git(tmp_path, 'hash-object', '--stdin', input=None, timeout=0.000001)

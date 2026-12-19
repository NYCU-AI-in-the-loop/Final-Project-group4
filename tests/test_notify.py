import json
from datetime import date

import pytest

from impactmap import notify
from impactmap.plan import Task

TODAY = date(2026, 12, 14)


@pytest.fixture
def shop(tmp_path):
    from demo.make_demo_repo import build
    return build(tmp_path / 'bookshop', today=TODAY)


def merge(shop, task_id):
    from demo.act import act
    act(shop, 'merge', task_id)


def test_a_merge_tells_the_owner_who_waited_on_its_files(shop):
    merge(shop, 'T2')                          # alice's coupon codes: dave's T5 waits on payments.py
    text = notify.message(shop, 'main', 'feat/2-coupon-codes', today=TODAY)
    assert text.startswith(notify.MARKER)
    assert '@dave' in text and 'T5' in text and '`shop/payments.py`' in text and 'can start now' in text
    assert '@alice' not in text and '@bob' not in text and '@erin' not in text


def test_a_merge_nobody_waited_for_posts_nothing(shop):
    merge(shop, 'T4')                          # carol's login timeout: nobody else plans auth.py
    assert notify.message(shop, 'main', 'fix/4-login-timeout', today=TODAY) == ''


def test_a_branch_that_is_not_in_the_plan_posts_nothing(shop):
    assert notify.message(shop, 'main', 'someone/elses-branch', today=TODAY) == ''


def task(id, owner, files=(), after=(), start=TODAY, end=TODAY, branch=''):
    return Task(id, f'Task {id}', owner, start, end, branch=branch or f'b/{id}', after=list(after), files=list(files))


def test_files_still_held_by_another_task_say_who_they_wait_for():
    # a.py waited for both T1 and T2; c.py waited for T1 only; b.py never waited for T1.
    t1, t2 = task('T1', 'alice', ['a.py', 'c.py']), task('T2', 'erin', ['a.py', 'b.py'], end=date(2026, 12, 19))
    t3 = task('T3', 'bob', ['a.py', 'b.py', 'c.py'])
    status = {'T1': 'done', 'T2': 'in progress', 'T3': 'not started'}
    found = notify.unblocked([t1, t2, t3], status, {'T1'}, TODAY)
    assert [w.id for w, _, _ in found] == ['T2', 'T3']          # erin's T2 waited on a.py too
    waiting, files, still = found[1]
    assert sorted(files) == ['a.py', 'c.py'] and [(b.id, fs) for b, fs in still] == [('T2', ['a.py'])]
    text = notify.body([t1], [(waiting, files, still)])
    assert "@bob" in text and "`c.py` can start now; `a.py` still waits for erin's T2 (due 12/19)." in text


def test_a_task_after_the_merged_one_is_told_even_without_shared_files():
    t1, t2 = task('T1', 'alice', ['a.py']), task('T2', 'bob', ['z.py'], after=['T1'])
    status = {'T1': 'done', 'T2': 'waiting'}
    [(waiting, files, still)] = notify.unblocked([t1, t2], status, {'T1'}, TODAY)
    assert waiting.id == 'T2' and files == [] and still == []
    assert 'comes after it in PLAN.md and can start now' in notify.body([t1], [(waiting, files, still)])


def test_finished_tasks_and_tasks_that_did_not_wait_are_left_out():
    t1, t2, t3 = task('T1', 'alice', ['a.py']), task('T2', 'bob', ['a.py']), task('T3', 'carol', ['q.py'])
    status = {'T1': 'done', 'T2': 'done', 'T3': 'not started'}
    assert notify.unblocked([t1, t2, t3], status, {'T1'}, TODAY) == []


def test_text_from_plan_md_cannot_mention_or_format():
    t1 = task('T1', 'alice', ['a.py'])
    t2 = Task('T2', 'Ask @everyone **now**', 'not a login!', TODAY, TODAY, files=['a.py'])
    text = notify.body([t1], [(t2, ['a.py'], [])])
    assert '@everyone' not in text and '**now**' not in text and '@not' not in text


def event_file(tmp_path, merged=True, merged_by='alice'):
    path = tmp_path / 'event.json'
    path.write_text(json.dumps({'pull_request': {
        'number': 2, 'merged': merged, 'merge_commit_sha': '',
        'merged_by': {'login': merged_by} if merged else None,
        'base': {'ref': 'main'}, 'head': {'ref': 'feat/2-coupon-codes'}}}))
    return str(path)


@pytest.fixture
def fake_github(monkeypatch):
    from impactmap import github
    calls, existing = [], []

    def api(path, method='GET', body=None):
        calls.append((method, path, body))
        return existing if method == 'GET' else {'html_url': 'https://github.com/o/n/pull/2#c1'}
    monkeypatch.setattr(github, 'api', api)
    monkeypatch.setenv('GITHUB_REPOSITORY', 'o/n')
    monkeypatch.setattr(notify, '_today', lambda: TODAY)
    return calls, existing


def test_main_comments_once_on_the_merged_pull_request(shop, tmp_path, fake_github):
    calls, existing = fake_github
    merge(shop, 'T2')
    assert notify.main(['--repo', str(shop), '--event', event_file(tmp_path)]) == 0
    posts = [c for c in calls if c[0] == 'POST']
    assert len(posts) == 1 and posts[0][1] == '/repos/o/n/issues/2/comments' and '@dave' in posts[0][2]['body']

    existing.append({'body': posts[0][2]['body']})    # a re-run of the workflow finds its own comment
    calls.clear()
    assert notify.main(['--repo', str(shop), '--event', event_file(tmp_path)]) == 0
    assert not [c for c in calls if c[0] == 'POST']


def test_main_dry_run_and_closed_without_merge_post_nothing(shop, tmp_path, fake_github, capsys):
    calls, _ = fake_github
    merge(shop, 'T2')
    assert notify.main(['--repo', str(shop), '--event', event_file(tmp_path), '--dry-run']) == 0
    assert '@dave' in capsys.readouterr().out
    assert notify.main(['--repo', str(shop), '--event', event_file(tmp_path, merged=False)]) == 0
    assert not calls


def test_the_person_who_merged_is_not_told_about_their_own_merge(shop, tmp_path, fake_github, capsys):
    calls, _ = fake_github
    merge(shop, 'T2')                          # dave, who waited for alice's T2, merges it himself
    assert '@dave' not in notify.message(shop, 'main', 'feat/2-coupon-codes', today=TODAY, merged_by='Dave')
    assert notify.main(['--repo', str(shop), '--event', event_file(tmp_path, merged_by='dave')]) == 0
    assert not [c for c in calls if c[0] == 'POST']   # nobody else waited: no comment at all
    assert 'No task' in capsys.readouterr().out

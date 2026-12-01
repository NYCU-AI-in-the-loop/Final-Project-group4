# Prompt test suite — v2-fastapi-haiku-codecheck-run2

- Date: 2026-12-01 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/fastapi/full-stack-fastapi-template at `each case's merge commit` · code check
- Tokens: 141,232 in, 12,651 out (18 calls)
- **Passed 8/9**
- Replay cases (9): mean recall **0.92**, mean precision **0.84** (pass = recall ≥ 0.6); lenient precision 0.92; recall incl. 'check' files 0.94; files marked edit 4.3

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| F1 | replay (1 files, issue) | Celery worker not starting

The docker container for the celery worker is not starting.
This is the log:
```
INFO:__main__:Initializing service
INFO:__main__:Starting call to '__main__.init', this is the 1st time calling it.
INFO:__main__:Service finished initializing
You are using `-A` as an option of the worker sub-command:
celery worker -A celeryapp <...>
The support for this usage was removed in Celery 5.0. Instead you should use `-A` as a global option:
celery -A celeryapp worker <...>
Usage: celery worker [OPTIONS]
Try 'celery worker --help' for help.
Error: No such option: -A
``` | PASS | recall 1.0, precision 0.5 | `src/backend/app/worker-start.sh`, `src/docker-compose.override.yml`, `src/backend/app/pyproject.toml`, `src/backend/celeryworker.dockerfile`, `src/backend/app/app/core/celery_app.py` |
| F2 | replay (1 files, pr) | ♻️ Simplify reset password logic by removing duplicate code

### Description
This pull request refactors the `reset_password` API endpoint to delegate password hashing and database update logic to the existing `crud.update_user` method.
The original implementation in `reset_password` contained redundant code that is already handled in `crud.py`, resulting in unnecessary duplication.
This refactor aims to keep the password update process and database queries in one place (`crud.py`), making it easier to manage and update if needed. | PASS | recall 1.0, precision 1.0 | `backend/app/api/routes/login.py`, `backend/app/crud.py`, `backend/tests/api/routes/test_login.py`, `backend/tests/crud/test_user.py`, `backend/app/core/security.py` |
| F3 | replay (2 files, pr) | 🐛Update `items.py` to return status code `403` in case of insufficient permissions

Change error 400 to error 403 when not enough permissions when requesting items. I think it is better a 403 than a 400 (bad request). | PASS | recall 1.0, precision 1.0 | `backend/app/api/routes/items.py`, `backend/tests/api/routes/test_items.py`, `backend/app/api/deps.py`, `frontend/src/routes/_layout/items.tsx` |
| F4 | replay (2 files, pr) | 🐛 Handle non-existing user IDs in `read_user_by_id`

Fix an issue where `read_user_by_id` would fail to return if the requested user ID did not exist.
* Return `404 - Not Found` when ID does not exist.
* Request without sufficient permission will always result in `403 - Unauthorized`.
* Add tests to test requesting non-existing user IDs as superuser and normal user. | PASS | recall 1.0, precision 1.0 | `backend/app/api/routes/users.py`, `backend/tests/api/routes/test_users.py`, `frontend/src/client/sdk.gen.ts`, `backend/app/api/deps.py`, `backend/app/crud.py` |
| F5 | replay (2 files, pr) | ♻️ Remove modify id script in favor of openapi-ts config

This PR removes the modify-id script; this is now handled by a custom config for `openapi-ts`.
The behaviour is slightly different, as we are now only renaming the methods and not the types, which is better in cases where we have operations with the same name; see #1429's `create_user` for an example :) | PASS | recall 1.0, precision 0.5 | `frontend/modify-openapi-operationids.js`, `scripts/generate-client.sh`, `frontend/openapi-ts.config.ts`, `frontend/src/client/sdk.gen.ts`, `frontend/src/client/types.gen.ts` |
| F6 | replay (4 files, pr) | 🚨 Enable `ARG001` to prevent unused arguments

I noticed in some places we have unused arguments (especially `db` in tests). I've
added the `ARG001` rule to prevent that 😊 | PASS | recall 0.75, precision 1.0 | `backend/pyproject.toml`, `backend/app/tests/api/routes/test_items.py`, `backend/app/tests/api/routes/test_users.py`, `backend/app/tests/api/routes/test_login.py`, `backend/app/tests/crud/test_user.py` |
| F7 | replay (4 files, pr) | ✨ Add support for setting `POSTGRES_PORT`

In some unusual setups (cloud managed databases, yay!) the default port is not used for the postgres database.
This fixes a bug in the alembic template, to properly include the content of POSTGRES_PORT in the PostgresDSN | PASS | recall 1.0, precision 1.0 | `backend/app/core/config.py`, `backend/app/alembic/env.py`, `docker-compose.yml`, `.env`, `backend/app/core/db.py` |
| F8 | replay (15 files, pr) | 🔒️ Add zizmor and fix audit findings

Changes applied:
* Setup daily interval and 7 days cooldown period for Dependabot
* Added `pre-commit` package ecosystem to Dependabot config
* Ignored `dangerous-triggers` rule for `pull_request_target` and `workflow_run` (checked that they are used in a safe way)
* Specified minimal permissions on workflow level, moved permissions to the job level
* Ignored `secrets-outside-env` rule as using the environments would require approval for each run (and without required approvals it wouldn't make sense)
* **Specified `environment` for `deploy-staging.yml` and `deploy-production.yml` workflows to protect secrets, updated deployment docs**
* Added `persist-credentials: false` for `actions/checkout` when persisting is not needed by other steps
* Specified version of uv to install for `astral-sh/setup-uv` (Note that Dependabot will not upgrade it, but Renovate can do it)
* Specified run condition in latest-changes to make it clear that it only runs for merged PRs
* Replaced `uvx prek` command with `uv run prek` - `uvx` uses latest version (unpinned), it's better to use locked version
* Added zizmor pre-commit hook
* Added zizmor workflow to check on push to `master` (`pre-commit` hook will only work if workflow files updated by PR)
* Added timeouts for jobs (except `deploy-**` jobs as they are not being run or our repo and should probably be adjusted in real project repos) -  multiplied average time by 2-3, and set 5 minutes for short (less than 1 minute) tasks
---
Added smokeshow and zizmor dependencies to root level project as I think they should be there.
I think we should also move `prek` there and maybe other dev dependencies | PASS | recall 0.93, precision 1.0 | `.pre-commit-config.yaml`, `pyproject.toml`, `.github/dependabot.yml`, `.github/workflows/pre-commit.yml`, `.github/workflows/deploy-staging.yml` |
| F9 | replay (7 files, pr) | ♻️ Simplify domains with `api.example.com` for API and `dashboard.example.com` for frontend, improve local development with `localhost`

Simplify local development with the same ports as local reloading servers, this way it's easier to swap the Docker frontend for the local frontend and the Docker server for a local `fastapi dev` server or similar.
Having separated domains also opens the possibilities for deploying things even on different servers. | **FAIL** | recall 0.57, precision 0.57 | `docker-compose.yml`, `docker-compose.override.yml`, `docker-compose.traefik.yml`, `.env`, `backend/app/core/config.py` |

F6 missed: `backend/app/api/routes/users.py`

F9 missed: `.github/workflows/playwright.yml`, `backend/app/utils.py`

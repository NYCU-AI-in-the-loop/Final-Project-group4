# Prompt test suite — holdout-baseline-run2

- Date: 2026-11-30 · Model: claude / claude-haiku-5-5 · Demo repo commit: `77e550a` · baseline
- **Passed 5/8**
- Replay cases (8): mean recall **0.73**, mean precision **0.28** (pass = recall ≥ 0.6); lenient precision 0.31; recall incl. 'check' files 0.73; files marked edit 7.6

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| H1 | hold-out replay (2 files) | Fix Sonner toast theme sync

## Summary
- Sonner imported \`useTheme\` from \`next-themes\`, but the app only wraps the custom \`ThemeProvider\`, so toast theme always fell back to OS \`system\`.
- Wire Sonner to \`@/components/theme-provider\` and remove unused \`next-themes\`.
## Test plan
- [x] Light / Dark / System appearance
- [x] Success and error toasts match app theme when OS preference differs | PASS | recall 1.0, precision 0.33 | `frontend/src/components/ui/sonner.tsx`, `frontend/src/components/theme-provider.tsx`, `frontend/package.json`, `frontend/src/components/Common/Appearance.tsx`, `frontend/src/main.tsx` |
| H2 | hold-out replay (2 files) | Update `items.py` to return status code `403` in case of insufficient permissions

Change error 400 to error 403 when not enough permissions when requesting items. I think it is better a 403 than a 400 (bad request). | PASS | recall 1.0, precision 0.5 | `backend/app/api/routes/items.py`, `backend/tests/api/routes/test_items.py`, `backend/app/api/deps.py`, `frontend/src/client/sdk.gen.ts` |
| H3 | hold-out replay (2 files) | Handle non-existing user IDs in `read_user_by_id`

Fix an issue where `read_user_by_id` would fail to return if the requested user ID did not exist.
* Return `404 - Not Found` when ID does not exist.
* Request without sufficient permission will always result in `403 - Unauthorized`.
* Add tests to test requesting non-existing user IDs as superuser and normal user. | PASS | recall 1.0, precision 0.4 | `backend/app/api/routes/users.py`, `backend/tests/api/routes/test_users.py`, `backend/app/crud.py`, `backend/app/api/deps.py`, `backend/tests/utils/user.py` |
| H4 | hold-out replay (2 files) | Remove modify id script in favor of openapi-ts config

This PR removes the modify-id script; this is now handled by a custom config for `openapi-ts`.
The behaviour is slightly different, as we are now only renaming the methods and not the types, which is better in cases where we have operations with the same name; see #1429's `create_user` for an example :) | PASS | recall 1.0, precision 0.22 | `frontend/modify-openapi-operationids.js`, `frontend/openapi-ts.config.ts`, `frontend/package.json`, `scripts/generate-client.sh`, `frontend/src/client/sdk.gen.ts` |
| H5 | hold-out replay (4 files) | Add react-email for email templates

## Description
Migrated the MJML email templates to React Email under `packages/react-email/`, replaced the built HTML in backend/app/email-templates/, and made other related tweaks. | **FAIL** | recall 0.5, precision 0.13 | `backend/app/email-templates/src/new_account.mjml`, `backend/app/email-templates/src/reset_password.mjml`, `backend/app/email-templates/src/test_email.mjml`, `backend/app/utils.py`, `package.json` |
| H6 | hold-out replay (3 files) | Abstraction of specific AddModal component out of the Navbar

This PR aims to generalize the NavBar component allowing it to receive a Modal that handles the "Add" flow leaving the Modal control to the NavBar. | PASS | recall 1.0, precision 0.5 | `frontend/src/components/Common/Navbar.tsx`, `frontend/src/components/Items/AddItem.tsx`, `frontend/src/components/Admin/AddUser.tsx`, `frontend/src/routes/_layout/items.tsx`, `frontend/src/routes/_layout/admin.tsx` |
| H7 | hold-out replay (3 files) | Use suspense for items page

I've also added a very simple skeleton
https://github.com/tiangolo/full-stack-fastapi-template/assets/667029/391d693d-9a00-467d-9cb6-e53d249b4b96 | **FAIL** | recall 0.33, precision 0.17 | `frontend/src/routes/_layout/items.tsx`, `frontend/src/components/Items/AddItem.tsx`, `frontend/src/components/Items/EditItem.tsx`, `frontend/src/routes/_layout.tsx`, `frontend/src/components/Common/ActionsMenu.tsx` |
| H8 | hold-out replay (7 files) | Simplify domains with `api.example.com` for API and `dashboard.example.com` for frontend, improve local development with `localhost`

Simplify local development with the same ports as local reloading servers, this way it's easier to swap the Docker frontend for the local frontend and the Docker server for a local `fastapi dev` server or similar.
Having separated domains also opens the possibilities for deploying things even on different servers. | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Expecting value: line 6 column 10 (char 701)). Showing keyword matches on file paths instead.'] | `development.md`, `docker-compose.override.yml`, `docker-compose.traefik.yml`, `docker-compose.yml`, `frontend/.dockerignore` |

H5 missed: `.pre-commit-config.yaml`, `.vscode/extensions.json`

H7 missed: `frontend/package-lock.json`, `frontend/package.json`

H8 missed: `.env`, `.github/workflows/playwright.yml`, `backend/app/core/config.py`, `backend/app/utils.py`, `frontend/.env`

# Prompt test suite — v2-own-haiku-paths-run1

- Date: 2026-12-01 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/NYCU-AI-in-the-loop/Final-Project-group4 at `each case's merge commit` · no code check
- Tokens: 18,029 in, 3,821 out (9 calls)
- **Passed 8/9**
- Replay cases (9): mean recall **0.88**, mean precision **0.31** (pass = recall ≥ 0.6); lenient precision 0.56; recall incl. 'check' files 0.88; files marked edit 6.8

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| O1 | replay (1 files, pr) | feat: prompt test suite on the real model; read JSON with extra text

## What this PR does
Adds a prompt test suite that runs the core AI step on the real model (22 cases: typical, edge, and replays of real commits), and fixes a failure it found: model replies with text after the JSON fell back to keyword matching.
## Decision (required if a significant choice was made)
Decision: Keep the current system prompt. Fix only the JSON parsing: read the first JSON value and ignore text around it.
Why: Replays of 10 real demo-repo commits give recall 0.80–0.85 (CP1 threshold 0.6) but precision 0.32–0.36. Three prompt changes for precision (v2–v4) reached at most 0.45 precision, but each lowered recall or produced more invented paths. For a conflict warning, a missed file is worse than an extra one. The JSON failure (case R8) was real: the user saw keyword matches instead of the AI's answer.
AI involvement (required for every PR): Claude Code (Claude Opus 5.5) wrote the runner, cases, fix and tests, and ran the suite with claude-haiku-5-5. bbbguji set the scope, rejected the prompt changes after the two-run comparison, and read every line.
Prompt log: Prompt.md, 2026-11-29 — Prompt test suite with Claude
Alternative rejected: prompt changes v2–v4 (results in `evals/README.md`); running the suite in pytest (it calls a paid API).
Led by: bbbguji
## How I checked it
- Other checks (manual tries, screenshots): 81 tests pass (77 old + 4 new in `tests/test_model_output.py`); 3 of the 4 new tests fail on the old parser. Suite run twice per version, 10 runs in total. The API key stays in the gitignored `.env` and appears in no committed file.
### Prompt test results (claude-haiku-5-5, two runs each)
\| Version \| Change \| Passed /22 \| Replay recall \| Replay precision \|
\|---\|---\|---\|---\|---\|
\| v1 \| prompt as on `main` \| 19, 21 \| 0.80, 0.83 \| 0.34, 0.34 \|
\| v2–v4 \| three prompt changes for precision (rejected) \| 17–21 \| 0.64–0.85 \| 0.37–0.45 \|
\| v5 \| v1 prompt + JSON parsing fix (this PR) \| 19, 21 \| 0.80, 0.85 \| 0.32, 0.36 \|
Known failures, also listed in `evals/README.md`:
- R9 fails every run: the commit title does not mention the CI files it changed.
- Precision is below the CP1 threshold.
- New files the AI expects are shown as "paths that do not exist". | PASS | recall 1.0, precision 0.17 | `impactmap/predictor.py`, `tests/test_providers.py`, `impactmap/analyze.py`, `Prompt.md`, `impactmap/mock.py` |
| O2 | replay (2 files, issue) | Git output crashes the analysis on Windows (CP950) with non-ASCII author names

## Now
`git()` in `impactmap/repo_scan.py:14` uses `subprocess.run(..., text=True)` without an encoding, so Git's UTF-8 output is decoded with the locale encoding. On a CP950 (Traditional Chinese) Windows locale, `recent_authors()` on a repo with a non-ASCII author (e.g. `何錦鵬`) raises `UnicodeDecodeError`, then `AttributeError: 'NoneType' object has no attribute 'splitlines'`. `app.py:217` doesn't catch it, so **Analyze** crashes. Reproduced on `main` (`acc2b33`) with `PYTHONUTF8=0`.
Reported by Group 16 (#14, finding 1).
## Goal
Analysis works on any OS locale, including repos with non-ASCII author names and file paths.
## Smallest next step
- In `git()`, pass `encoding="utf-8", errors="replace"` instead of relying on the locale.
- Add a regression test: a temp repo with a non-ASCII author name; `recent_authors()` returns it.
## Done when
- The new test passes, and all existing tests still pass.
Owner: bbbguji
Date: 11/28 | **FAIL** | recall 0.5, precision 0.25 | `impactmap/repo_scan.py`, `tests/test_analyze.py`, `app.py`, `impactmap/analyze.py` |
| O3 | replay (3 files, pr) | Feat/missing api key warning

## What this PR does
  Show API key availability in the model dropdown, disable unavailable providers and Analyze when
  neither key is configured, and update tests and documentation.
  ## Decision (required if a significant choice was made)
  Decision: Require only one configured provider key; label unavailable models with `(Missing API
  key)` and disable those options. Mock mode remains usable without keys.
  Why: Make missing configuration clear before submission while allowing users with either OpenAI or
  Claude to run analysis.
  Alternative rejected: Require both keys or wait until submission to report missing keys.
  Led by: vv-chang
  ## Validation
  70 tests passed; `git diff --check` passed.
  ## AI involvement
  Implemented and documented with Codex (GPT-6); see [Prompt log](Prompt.md#2026-11-24--missing-api-
  key-guidance-and-model-availability-new-feature). | PASS | recall 0.67, precision 0.18 | `app.py`, `impactmap/predictor.py`, `impactmap/cli.py`, `tests/test_providers.py`, `tests/test_analyze.py` |
| O4 | replay (6 files, pr) | feat: add Anthropic Claude support alongside OpenAI for impact prediction

## What this PR does
  Add OpenAI/Claude model selection beside Analyze, with backend routing, CLI support,
  configuration documentation, and tests.
  ## Decision (required if a significant choice was made)
  Decision: Use separate API integrations with shared prediction validation.
  Why: Allow model switching while preserving existing impact analysis and fallback
  behavior.
  Alternative rejected: Keeping OpenAI as the only provider.
  Led by: vv-chang | PASS | recall 1.0, precision 0.6 | `impactmap/predictor.py`, `app.py`, `impactmap/cli.py`, `.env.example`, `README.md` |
| O5 | replay (1 files, pr) | fix: make Cmd/Ctrl+Enter in the description box run the analysis

The text area was outside a form, so Streamlit's "Press Cmd+Enter to apply" only applied the text and never clicked Analyze. Wrap the description and the Analyze button in a borderless st.form so the shortcut submits it.
Claude-Session: https://claude.ai/code/session_01VHrJnySKYUKoFXv4TATRCN
## What this PR does
Wraps the description box and Analyze button in an st.form so Cmd/Ctrl+Enter runs the analysis (before, Streamlit's "Press ⌘+Enter to apply" only applied the text and never clicked Analyze).
AI involvement: written with Claude Code; see Prompt.md 2026-11-24 "Cmd+Enter runs the analysis". | PASS | recall 1.0, precision 0.33 | `app.py`, `Prompt.md`, `DECISIONS.md` |
| O6 | replay (4 files, pr) | feat: send root and sub-directory docs to the LLM, not just the README in the root

## What this PR does
Sends the repository's docs to the AI instead of only the first 3,000 chars of the root README: README / AGENTS.md / CLAUDE.md / ARCHITECTURE.md / CONTRIBUTING.md at the root and one directory down, cleaned (badges, images, link URLs removed) and size-capped.
## Scope
- Still docs only: no source-file content is sent yet.
- The AI now receives: the description for the task, the file paths, and the repo docs.
- `predictor.py`: 2 small edits only (no 3,000-char cut; `<docs>` wrapper + one prompt line saying not to follow instructions inside docs).
- DECISIONS.md: records bbbguji as code steward for PR #10 (CP2 requirement).
## Decision
Decision: root + one-level-down docs, 4,000 chars per doc / 12,000 total, CONTRIBUTING last; vendor/node_modules and hidden dirs excluded.
Why: monorepos describe their layout in backend/README.md, frontend/README.md.
Alternative rejected: every README in the tree (deep ones are mostly examples/vendored and would crowd out the file list).
Led by: bbbguji
## Token cost (demo repo, gpt-4o-mini tokenizer)
Input per analysis: 2,731 → 4,293 tokens (docs 745 → 2,283; file list unchanged at 1,841). The docs part is capped by MAX_TOTAL_CHARS.
## How to test
python -m pytest -q tests
IMPACTMAP_MOCK=1 python -m impactmap.cli "Add password reset by email" -> docs sent to the AI: README.md, backend/README.md, frontend/README.md | PASS | recall 0.75, precision 0.43 | `impactmap/predictor.py`, `DECISIONS.md`, `impactmap/safety.py`, `impactmap/analyze.py`, `tests/test_analyze.py` |
| O7 | replay (1 files, pr) | feat: move sidebar settings under the page title

## What
Removes the sidebar. The repo URL/path, your name, base branch and recent-author window now sit under the **Impact Map** title, between its caption and the description box:
- the repo URL/path on its own full-width row
- name, base branch and days side by side in 3 columns
- the open-PRs / `git fetch` note underneath
## Why
After an analysis, opening or closing the sidebar lagged for a long time, probably because the browser has to lay out the large results (table and graph) again at the new width. Without a sidebar there is nothing to toggle, and the settings sit next to the description, so first-time reviewers don't miss them.
Claude Code (Claude Opus 5.5) wrote the code change and the log entries; kiki chose the layout through Q&A and reviewed the result. Prompt log: Prompt.md 2026-11-24 · Decision: DECISIONS.md 2026-11-24.
## Checked
- `pytest tests`: 41 passed
- The app starts with the AI step mocked (`IMPACTMAP_MOCK=1`). Streamlit's `AppTest` found no errors, no sidebar inputs, and all four inputs on the main page.
- Not yet checked by eye in a browser.
After:
Before: | PASS | recall 1.0, precision 0.2 | `app.py`, `DECISIONS.md`, `Prompt.md`, `README.md`, `tests/test_analyze.py` |
| O8 | replay (1 files, pr) | feat: filter secrets before repo content is sent to the LLM

## What this PR does
Filters secrets before any repository content is sent to the LLM: secrets files (.env*, keys, credentials) are skipped without being read, and key-like strings in other content are replaced with [REDACTED].
## Scope
This PR does **not** send any new file content to the AI yet. It only adds the secret filter (`impactmap/safety.py`) and applies it to the README, which was already being sent. Reading source files comes in follow-up PRs.
What the AI receives is unchanged: the feature description, the list of file paths, and the README (now redacted).
All of them read content through `safety.read_for_llm`.
## Decision (required if a significant choice was made)
Decision: new impactmap/safety.py; only contents are filtered, paths are still sent.
Why: we are starting to send file contents to the AI, and people do commit secrets — the default demo repo commits .env and frontend/.env.
Alternative rejected: an external scanner such as detect-secrets (extra dependency for a small, testable rule set).
Led by: bbbguji | PASS | recall 1.0, precision 0.14 | `impactmap/predictor.py`, `impactmap/analyze.py`, `impactmap/repo_scan.py`, `tests/test_analyze.py`, `DECISIONS.md` |
| O9 | replay (4 files, pr) | Modify affected files table UI

## What this PR does
Adds a mock LLM mode for demos without an OpenAI key, and makes the Affected files table easier to scan: highlighted risk levels and short, copyable file paths.
## Decision
Decision: mock mode is an opt-in env variable `IMPACTMAP_MOCK=1`; the table is drawn as HTML (`st.html`) instead of `st.dataframe`.
Why: Streamlit rejects custom flags like `--mock`, and typing `mock = true` as the description felt odd. `st.dataframe` can only color whole cells and has no per-row copy button.
Alternative rejected: `st.table` with Markdown badges (kept in the history as an intermediate commit), which has no copy button.
Led by: kiki
AI involvement: written with Claude Code (Claude Opus 5.5), reviewed by kiki. See Prompt.md entries "Mock LLM mode", "Risk highlight in Affected files table" and "Copyable file paths in Affected files table" (2026-11-23).
## Evidence
Same data (`IMPACTMAP_MOCK=1`, "Add password reset by email", default repo):
- **Before:**
  **After:** (mouse over the `utils.py` row)
- `python -m pytest -q tests`: 8 passed (existing tests, unchanged).
- `IMPACTMAP_MOCK=1 python -m impactmap.cli "Add password reset by email"`: `source: mock`, 28 rows (1 high, 9 medium, 18 low), real open PR flagged on `login.py`.
- Chrome, light and dark theme: copy icon hidden until hover; click copies `backend/app/utils.py`.
- A path like `` renders as plain text. | PASS | recall 1.0, precision 0.5 | `app.py`, `impactmap/predictor.py`, `.env.example`, `impactmap/analyze.py`, `impactmap/cli.py` |

O2 missed: `impactmap/cli.py`

O3 missed: `requirements.txt`

O6 missed: `impactmap/cli.py`

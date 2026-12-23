# Decisions Log

## 2026-09-21 — Initial code steward
**What:** vv-chang is the initial code steward for the team.
**Why:** has experience coordinating tasks and keeping track of team progress.

## 2026-11-23 — Prototype stack: Python, Streamlit, OpenAI
**What:** The first prototype ("Impact Map") is a Python package (`impactmap/`) with a Streamlit UI (`app.py`) and a CLI. The AI step calls the OpenAI API (key in `.env`, model configurable with `OPENAI_MODEL`, default `gpt-4o-mini`) and must return JSON.
**Why:** Fastest way to get the main task running end to end for the Week 12 cross-team review; reviewers can use a web page without setup beyond `pip install`. Prompt log: Prompt.md (2026-11-23).

## 2026-11-23 — AI suggests, git facts decide the warnings; never block
**What:** The LLM only predicts which files a planned change will touch (with a reason and confidence). Who is affected comes from git: other people's unmerged branches/open PRs, recent authors (90 days), CODEOWNERS, plus files that import a predicted file (one hop). Paths the LLM invents are dropped and reported. If the LLM fails, we fall back to keyword matching on paths and label it "not AI"; empty or off-topic input is rejected with a message.
**Why:** Follows our CP1 human-AI boundary (AI flags, humans decide) and interview findings: warnings must name affected teammates and must not slow down parallel work. One-hop imports cover "different files, same module", which GitHub's conflict detection misses.

## 2026-11-23 — Open PRs count as in-flight work; default demo repo
**What:** When given a GitHub URL, the tool clones it into `repos/` (gitignored) and fetches every open PR head as `pr/<number>`, attributed to the PR author's GitHub login. Default repo: https://github.com/fastapi/full-stack-fastapi-template.
**Why:** On GitHub most teammates' work lives in PRs from forks, not in branches of the repo. The template has a Python backend and TS frontend (matches our back-end/front-end scenario) and had 12 open PRs from 10 authors on 2026-11-23; pallets/flask had only 3 open PRs from 2 authors.

## 2026-11-23 — Mock LLM mode via `IMPACTMAP_MOCK=1`
**What:** The env variable replaces only the AI step with a fixed sample; everything else uses real repo data. Off by default, so normal behavior is unchanged.
**Why:** Lets people without an OpenAI key see the results page. Typing `mock = true` felt odd and Streamlit rejects `--mock`, so we used an env variable.

## 2026-11-23 — Filter secrets before repo content goes to the LLM
**What:** `impactmap/safety.py` skips secrets files (`.env*`, keys, credentials; `.env.example` allowed) and replaces key-like strings with `[REDACTED]` before content is sent to the AI. Paths are not filtered.
**Why:** We are starting to send file contents, and people do commit secrets (the demo repo commits `.env`). Rejected: an external scanner (extra dependency). Led by bbbguji.

## 2026-11-23 — Code steward: kiki for PR #7
**What:** kiki was code steward for PR #7 (hansliao2015, first Impact Map prototype), kiki's first review in this repo: approved it on 2026-11-23 and merged it a minute later. The approval had no written comment; one was added on 2026-12-01.

## 2026-11-23 — Code steward: vv-chang for PR #8
**What:** vv-chang was code steward for PR #8 (kiki0518, affected files table UI): approved it on 2026-11-23 with one non-blocking comment (consider whether the table design scales to future features) and merged it.
**Handoff:** kiki answered on 2026-12-01: #28 makes the team board the main view and keeps this table as the detail panel for one's own change.

## 2026-11-23 — Walking skeleton: fake the AI, paths only
**What:** In the walking skeleton (`docs/walking_skeleton.md`, merged PR #7) the AI step was faked with `IMPACTMAP_MOCK=1` in the real model's JSON format, and we cut file contents: the AI saw only file paths and the README.
**Why:** The pieces could be connected and run end to end without an API key or a secret filter; file contents came later: the secret filter first (#9), then docs (#11) and code (#27).

## 2026-11-24 — Code steward: kiki for PR #9
**What:** kiki was code steward for PR #9 (bbbguji, secrets filtered before repo content goes to the LLM): asked for a scope note in the PR description (the PR only adds `safety.py` and applies it to the README; it sends no new file content yet), then approved and merged it on 2026-11-24. The approval itself had no written comment.
**Handoff:** bbbguji added the Scope section to the description on 2026-12-01, after the merge.

## 2026-11-24 — Settings under the title, no sidebar
**What:** The repo, name, base-branch and day-window inputs move from the sidebar to the main page, between the title caption and the description box (repo on its own row, the other three side by side).
**Why:** After an analysis, opening or closing the sidebar lagged for a long time, probably because the browser has to lay out the large results (table and graph) again at the new width. Without a sidebar there is nothing to toggle, and the settings sit next to the description, so first-time reviewers don't miss them.

## 2026-11-24 — Send root and sub-directory docs to the AI, not just the README
**What:** `impactmap/context.py` sends README/AGENTS.md/CLAUDE.md/ARCHITECTURE.md/CONTRIBUTING.md from the root and one level down, cleaned and capped (4,000 chars each, 12,000 total), inside `<docs>` marked as data, not instructions.
**Why:** Monorepos describe their layout in `backend/README.md`, `frontend/README.md`. Demo repo: 3 docs sent instead of 3,000 chars of the root README (2,731 → 4,293 input tokens). Led by bbbguji.

## 2026-11-24 — Code steward: vv-chang for PR #11
**What:** vv-chang was code steward for PR #11 (bbbguji, root and sub-directory docs sent to the AI): approved it on 2026-11-24 with one question (does the extra context improve file prediction enough to justify the extra tokens?) and merged it.
**Handoff:** bbbguji measured the cost only (2,731 → 4,293 input tokens on the demo repo, about $0.0002 more per analysis with Haiku); accuracy with and without the sub-directory docs has not been compared.

## 2026-11-24 — Code steward: bbbguji for PR #10
**What:** bbbguji was code steward for PR #10 (kiki, settings under the title): ran it locally in mock mode with pytest (41 passed), approved with one non-blocking suggestion (the long "Your name…" label wraps and misaligns the three inputs; shorten it and move the note into `help=`), and merged it.
**Handoff:** the label suggestion is left as a follow-up for kiki.

## 2026-11-24 — OpenAI / Claude model selection
**What:** Added a compact model-provider selector beside Analyze and `--provider` / `--model` options to the CLI. OpenAI and Claude use separate API integrations with shared prediction validation and the existing git-based impact analysis. `AI_PROVIDER` sets the default provider; `OPENAI_MODEL` and `ANTHROPIC_MODEL` configure its model. UI selection takes precedence over the default, and reports retain the provider/model that produced them. Selecting a provider alone makes no API request. Mock mode disables the selector and continues to use fixed predictions without calling either API.
**Why:** Let users choose either provider without duplicating conflict detection, ownership lookup, dependency analysis, or report rendering. Keeping the original provider/model on each report prevents a selection change from relabeling an earlier result.
**Configuration handling:** Invalid or blank `AI_PROVIDER` settings show a warning and default the UI selection to OpenAI; users can still select Claude and run analysis.
**Follow-up resolved:** The missing-key UI policy is defined in the entry below; invalid-provider handling remains a separate configuration check.


## 2026-11-24 — Show API key availability and disable unavailable models
**What:** The UI needs only one of `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Missing, empty, and whitespace-only values are unavailable. Such providers remain visible as `(Missing API key)` but cannot be selected. Initial selection uses a configured provider when the preferred provider has no key. When neither key is present, show setup guidance before repository loading and disable Analyze. Keep a server-side missing-key guard at submission. Mock mode hides these notices, disables model selection, and allows Analyze without keys.
**Why:** Make configuration problems visible before submission while allowing users with either provider to work. This explicitly makes missing credentials a UI prerequisite; the earlier “never block” principle still applies to collaboration-risk warnings. CLI keyword fallback and API-failure fallback are unchanged.
**Implementation:** A small Streamlit v2 component (`impactmap/model_picker.py` and `.js`) renders a native select with individually disabled options. The dependency now requires Streamlit 1.67 or newer. Selection alone makes no model API request; availability checks only inspect nonblank values, not credential validity or credits.

## 2026-11-24 — Code steward: bbbguji for PR #12
**What:** bbbguji was code steward for PR #12 (hansliao2015, Cmd/Ctrl+Enter runs the analysis): checked in mock mode that the shortcut and the Analyze button both work and that a too-short description still shows the error (49 tests passed), approved and merged it.
**Handoff:** none.

## 2026-11-24 — Code steward: hansliao2015 for PR #13
**What:** hansliao2015 was code steward for PR #13 (vv-chang, Claude support alongside OpenAI): requested changes (a bad `AI_PROVIDER` crashed the page; a missing key blocked analysis instead of falling back to keywords; no DECISIONS.md entry or AI-involvement note), then approved the revision (63 tests passed), agreeing to leave the missing-key blocking to a follow-up PR, and merged it.
**Handoff:** the suggested DECISIONS.md line for the default model change (`gpt-4o-mini` → `gpt-6-luna`) is not added yet.

## 2026-11-24 — Code steward: hansliao2015 for PR #15
**What:** hansliao2015 was code steward for PR #15 (vv-chang, API key availability in the model dropdown): checked locally that with one key the other model shows "(Missing API key)" and cannot be selected, and with no key a "Missing API key" notice appears; 70 tests passed; approved and merged it.

## 2026-11-25 — Code steward: vv-chang for PR #16
**What:** vv-chang was code steward for PR #16 (kiki0518, AI involvement line in the PR template): approved it on 2026-11-25 with one suggestion (a field for untested scenarios and why, so reviewers see the risks) and merged it.
**Handoff:** kiki agreed to add a "Not tested, and why" line in a follow-up PR; the template does not have it yet.

## 2026-11-25 — Code steward: vv-chang for PR #23
**What:** vv-chang was code steward for PR #23 (kiki0518, three AI usage rules rewritten so they can be checked from a PR): checked that the rules match the updated PR template, approved it on 2026-11-25 and merged it.

## 2026-11-26 — Git output is always read as UTF-8 (issue #21)
**What:** `git()` decodes UTF-8 (`errors="replace"`) and runs git with `core.quotePath=false` and `i18n.logOutputEncoding=UTF-8`; the CLI prints `?` for characters its output encoding lacks.
**Why:** On CP950 Windows a non-ASCII author name crashed Analyze (Group 16, #14). Beyond the issue, the check found non-ASCII paths came back as `"\347\231..."` on every OS, and fixing `git()` alone made `cli > out.txt` crash on "é". Rejected: asking users to set `PYTHONUTF8=1`. Led by bbbguji.

## 2026-11-29 — Main view: a team diagram built from git and GitHub issues
**What:** The page opens with "Who is working on what": the base branch's last 5 commits, each unmerged branch or open PR as a row forking from its base commit, and a card per row (author, status, linked issue, files). GitHub issues are the unit of planned work: a claimed issue without commits is a dashed row from the newest commit, an assigned issue without a claim says "files unknown". Cards sharing files are outlined in red; clicking a card lists its files and overlaps. The free-text Analyze stays as a second input and adds a private dotted "draft" card (session only, never posted). The graphviz impact map and the unmerged-branches list are removed; settings move into an expander under the title that starts open and can be folded away (still not the sidebar, see 2026-11-24).
**Why:** The old page showed nothing until you wrote a description, and the most useful fact (who works where) was hidden at the bottom. Git only sees work after a branch exists; issues let planned work show up before any code. Rejected for now: dragging cards and simulated rebase (later branch), a VS Code extension (too costly for the final project).

## 2026-11-29 — Claim comments are the shared state
**What:** Claiming an issue posts one comment on it: a readable list of expected files plus a hidden `<!-- impactmap:v1 {"user", "files", "status"} -->` block the tool reads back (unreadable or unknown-version blocks are skipped with a warning). There is one claim comment per issue: "Update claim #N" on my own claim edits that comment in place, and Claim is hidden once someone else has the issue. Overlaps are referenced as `#24` or a branch name, never `@mentioned`. Posting is shown in full and needs an explicit "Post comment and assign me"; the files are the AI's guess from the issue text, edited by the user. Requires `GITHUB_TOKEN` with "Issues: Read and write".
**Why:** No server or database: GitHub already stores and shares the comments, and teammates can read them without the tool. The version tag lets the format change while old comments stay on GitHub. Confirming before posting follows our rule that AI suggests and humans decide.

## 2026-11-29 — Linking branches to issues, and who "me" is
**What:** A PR's closing keyword (`Closes/Fixes/Resolves #N`) links it to an issue; otherwise its branch name (`issue-30`, `30-add-export`). Only open issue numbers count. "Me" defaults to the GitHub login of `GITHUB_TOKEN` (editable).
**Why:** Closing keywords are GitHub's standard and the most reliable; branch names cover work before a PR exists. Git's `user.name` often differs from the GitHub login used by PRs and assignees.

## 2026-11-29 — Diagram drawn with Cytoscape.js, laid out in Python
**What:** A Streamlit v2 component (`impactmap/team_diagram.py` / `.js`) loads Cytoscape.js 3.30.2 from jsDelivr. Python (`impactmap/diagram.py`) computes every position; edges are straight except where a branch drops from its base commit, which turns right with one rounded corner (`round-taxi` turning at the end); only cards can be dragged.
**Why:** Same component mechanism as the model picker, no React build, no 400 KB file in the repo (the app needs the network for GitHub anyway). Cytoscape's default taxi edges turned mid-way and drew a ladder of crossing lines with many branches; turning only at the end reads like `git log --graph`, and fixed positions look the same on every load.

## 2026-11-29 — Collisions are analyzed against one intention, never all pairs
**What:** Nothing is analyzed until the user says what they want to do, in one text box: a change ("Add password reset by email") or an issue ("I'm working on #12", detected as `#N` of an open issue; any other number gives a warning and the text is treated as a description). Without it the board is neutral. With it, the board marks only collisions with that intention: red = edits the same files, amber = edits files that import mine (one hop), everything else dimmed. "#12" uses the files its branch or claim already lists, with no AI call; otherwise the AI predicts them. Claiming moved into the results ("Claim #12"); the separate "Issues you can take" list was removed. The board is a pannable, zoomable dark canvas with compact cards (branch name and issue number), hover tips, and a full-screen mode.
**Why:** Comparing every pair of in-flight work answered a question nobody asked and filled the board with red. The user's question is "will what I am about to do collide with someone?", so the input is required and the analysis is relative to it. One box (not a mode switch) was chosen by the team for less UI; the `#N` rule makes it unambiguous enough. Rejected for now: a real merge check with `git merge-tree` (only possible when both sides have commits).

## 2026-11-29 — Prompt test suite on the real model; keep the prompt, fix JSON parsing
**What:** `evals/` runs 22 cases (5 typical, 7 edge, 10 replays of real demo-repo commits) on Claude and records pass/fail, precision and recall. The model's JSON is now read even with text around it.
**Why:** Unit tests use fake model replies, so they never showed how the prompt behaves. Replays give recall 0.80–0.85 (CP1 threshold 0.6) but precision 0.32–0.36. Rejected: three prompt changes for precision (v2–v4 in `evals/README.md`): at best 0.45 precision, with lower recall or more invented paths; a missed file is worse than an extra warning. Led by bbbguji.

## 2026-11-29 — Code steward: vv-chang for PR #25
**What:** vv-chang was code steward for PR #25 (bbbguji, prompt test suite on the real model; JSON read with extra text): ran the tests (81 passed), checked the evaluation results against the table in the PR description, approved it on 2026-11-29 with one suggestion (add `--provider claude` to the example command, since `AI_PROVIDER` defaults to `openai` while the setup note uses `ANTHROPIC_API_KEY`) and merged it.
**Handoff:** fixed by bbbguji in #27 (`evals/README.md` and `CLAUDE.md` now pass `--provider claude`).

## 2026-11-30 — Code check: the AI reads the code of the files it picked
**What:** A second model call sends the code of the (up to 15) files picked from paths, through `safety.read_for_llm`, and the AI marks each `edit` or `check`. `check` files rank one risk level lower, and only `edit` files pull in the files that import them. The UI still shows both in one table (next PR).
**Why:** Precision was 0.33, below the CP1 target of 0.6. On 8 hold-out replays never used for tuning, precision 0.80 and recall 0.81 (was 0.81). Rejected: `edit`/`check` in one call (0.72 / 0.65), confidence ≥ 0.5 (0.64 / 0.69), function names next to paths (no gain, so PR3 file cards are dropped). Cost: one more call, about 3–5 s, up to 50,000 characters of code. Recall drops to 0.59 with title-only descriptions (`evals/README.md`). Led by bbbguji.

## 2026-11-30 — Code steward: vv-chang for PR #26
**What:** vv-chang was code steward for PR #26 (bbbguji, CLAUDE.md and the prompt card): approved it on 2026-11-30 with one suggestion (PROMPT_CARD.md should say that without a key the UI disables Analyze, while the CLI and `predict()` fall back to keyword matching) and merged it.
**Handoff:** fixed by bbbguji in #27 (PROMPT_CARD.md now describes both).

## 2026-12-01 — Code steward: hansliao2015 for PR #27
**What:** hansliao2015 was code steward for PR #27 (bbbguji, code check): ran the suite (86 passed), read `predictor.py` and `analyze.py`, and confirmed that a failed code check keeps the first AI answer with a warning; approved it with one suggestion (tell users near Analyze that file contents, up to 50k characters, are sent to the model) and merged it.
**Handoff:** bbbguji agreed to add that notice in a follow-up PR.

## 2026-12-01 — Evaluation on four repositories; default model unchanged
**What:** Added 38 replay cases on litestream (Go), bottom (Rust), our repository and fastapi (as a "model may have seen it" control), described by linked issues where possible, and ran Haiku (paths only, code check) and Opus 5.5 (code check) twice each. The default model stays `claude-haiku-5-5`.
**Why:** The earlier sets used one repository and after-the-fact PR text. On the new repositories the code check gives precision 0.57 / recall 0.59 with Haiku and 0.54 / 0.77 with Opus, so neither meets the CP1 targets; Opus costs about 40x more per analysis (~$0.11). Whether to switch the model (or use Opus only for the code check) is left to a team discussion. Rejected for now: conflict-level evaluation (pairs of open PRs on the same files), listed as untested. Led by bbbguji.

## 2026-12-01 — Merge day (filled in afterwards; steward: bbbguji)
**Plan:** not written before the session; reconstructed on 2026-12-02 from the PR record (`docs/merge_day.md`). Open that evening: #28 team board (kiki), #31 steward log (kiki), #33 no-result state (vv-chang), #32 multi-repo evaluation (bbbguji), #34 steward log (hansliao2015). Order: the large feature first (#28), then the small docs PR on the same file (#31), the fix touching `app.py` (#33), the evaluation (#32), the last docs PR (#34).
**Outcome (2026-12-01, 18:56–21:55 Taipei):** merged #28, #31, #33, #32, #34; closed none. Conflicts when updating with `main`: #28 in `DECISIONS.md`, `Prompt.md`, `README.md`, `app.py` (kept both sides; "worth checking" rows from the code check not counted as collisions); #32 in `Prompt.md` (kept both entries). Tests: 89 passed on #28 and #32, 91 on #33. Fresh-clone test: not done that evening. Left for after CP2: #35 (#22, opened after the session), issues #18, #29, #30.

## 2026-12-01 — Code steward: kiki for PR #34
**What:** kiki was code steward for PR #34 (hansliao2015, steward entries for #13 and #15; docs only): approved it on 2026-12-01 without a written comment and merged it.
**Handoff:** none.

## 2026-12-01 — Code steward: bbbguji for PR #28
**What:** bbbguji was code steward for PR #28 (kiki0518, team diagram): requested changes (an issue already taken by a teammate was shown as mine with no collision; every rerun re-read git, ~3 s), then re-checked the revision (89 tests passed, reruns 0.09 s), tried it in the browser with the real API, approved and merged it.
**Handoff:** a branch without a PR carries the git author name, so one's own branch could show as "taken"; resolved later by #35.

## 2026-12-01 — Code steward: bbbguji for PR #31
**What:** bbbguji was code steward for PR #31 (kiki0518, steward entry for #7; docs only): checked the approve and merge times and the later comment on #7 against the GitHub API, approved and merged it.
**Handoff:** none.

## 2026-12-01 — Code steward: bbbguji for PR #33
**What:** bbbguji was code steward for PR #33 (vv-chang, no-result state, #19): ran the tests (91 passed), the CLI without a key and the page with a failing key; approved and merged it.
**Handoff:** two follow-ups are still open: a report with only "worth checking" files still says nobody else is working on them, and "Add an API key" can mislead in the UI.

## 2026-12-02 — Code steward: bbbguji for PR #36
**What:** bbbguji was code steward for PR #36 (kiki0518, walking skeleton worksheet; docs only): approved it on 2026-12-02 with a short thank-you and no requested changes, and merged it.
**Handoff:** none.

## 2026-12-01 — Own work: exact matches only, other emails picked by the user (issue #22)
**What:** A commit or branch is the user's when its author name equals their GitHub login, its email is the login's noreply address, or its email is one they picked under **Also me** (suggestions marked "maybe you", never pre-selected). Recent edits are grouped by email, so two people with the same name stay apart. `analyze()` keeps everyone's commits and branches; `for_user()` applies the login and picked emails on every run, so changing them needs no new AI call. A line under the settings and above the list says what is hidden right now.
**Why:** Commits carry a name and an email, never a login, and names are not unique; comparing the login with the name missed most people's own commits (Group 16, #14). Any automatic match is a guess the user cannot see, and a wrong one silently hides a teammate. Rejected: mapping emails to logins with the GitHub API (rate limits, no local paths; possible later as an option), the local `git config` identity (the user may enter another login), several logins as tags in the login field (the login is also who claims issues; field left to #30). Led by hansliao2015.

## 2026-12-13 — Code steward: kiki for PR #35
**What:** kiki was code steward for PR #35 (hansliao2015, own commits excluded by login or email, #22): read the diff and ran it on the demo repo (104 tests passed), then requested changes on 2026-12-02 (emails picked under "Also me" were lost after Clear, so the next analysis warned about the user's own commits again), with two non-blocking points (the login was not normalised when suggesting "maybe you" emails, and a very short login matched too many people; "Other checks" in the PR description looked empty). After hansliao2015 fixed the first two and replied that the checks were already in the description, approved it on 2026-12-13 and merged it. The approval had no written comment.
**Handoff:** none left open; "Also me" was later removed (see 2026-12-20).

## 2026-12-15 — The team plan lives in PLAN.md, its status comes from git (Plan view)
**What:** The Plan view reads the team's tasks from `PLAN.md` on the base branch, one section per task (owner as a GitHub login, start, end, and optionally branch, after, files, issue). Whether a task is not started, in progress or done is never written there: it comes from git (its branch exists, an open PR comes from it, or a merge commit on the base names it). A new task is typed as one sentence; the AI predicts its files (the same analysis as the Analysis view), and the steps (what can start now, what waits for whom) are computed from the plan and git, not by the AI. New tasks stay drafts in the browser session; only the local demo repository can commit them to PLAN.md, and nothing is posted to GitHub. Waiting is suggested, never forced.
**Why:** No backend, login or deployment is needed, the plan is versioned and reviewed like code, and a coding agent can keep it up to date. Trying the page, also at the demo, cannot change a real repository. Rejected: a database that every developer edits (the team's first idea). The team confirmed PLAN.md on 2026-12-15 after the PR #38 review: a database would only matter for seeing each other's new tasks live across computers, which the demo does not need. Also rejected: opening a PR straight from the form. Known limits: work that is not in PLAN.md is not drawn, conflicts use the planned files rather than real diffs, and a GitHub URL is fetched again only every 10 minutes; the Analysis view stays until the two views are merged. Led by hansliao2015.

## 2026-12-15 — Code steward: bbbguji for PR #38
**What:** bbbguji was code steward for PR #38 (hansliao2015, Plan view): requested changes (the demo could not be reset on Windows; a task was lost when two people added one at the same time; files from the previous task stayed after an AI error), then re-tested the fixes on Windows with real Haiku (136 tests passed), approved and merged it.
**Handoff:** squash-merged tasks go back to "not started", and `PLAN.md` lines mixing names with and without backticks drop the ones without.

## 2026-12-15 — Code steward: vv-chang for PR #37
**What:** vv-chang was code steward for PR #37 (kiki0518, merge day worksheet and record): approved it on 2026-12-15 with three requested additions (Part 0 overlap column: #34 for #28, #32 for #33, #28 for #34, and which PRs #32's `DECISIONS.md` change overlaps with; the time range and test counts in the Part 4 outcome, to match DECISIONS.md; the status of #35 and #36, both merged, in the PR description) and merged it.
**Handoff:** the three additions were not made before the merge; `docs/merge_day.md` still lacks them.

## 2026-12-15 — The Plan view also compares what branches really change
**What:** A task now collides on its planned files plus the files its branch already changes; the extra ones are marked "not in its plan". Branches and open PRs that no unfinished task names are drawn too ("not in the plan"). They have no due date, so the page says "Check with zoe first" instead of making a task wait, and never calls their files free. When two tasks' branches already changed the same file, neither waits: both are told to agree who merges first. "Also me" is on both views and shares the same picks.
**Why:** The Plan view said "nobody else plans to change these files" while a teammate was changing them on a branch missing from PLAN.md, or outside their plan. Planned and real files are combined because real diffs alone miss work that has not started. Still only in the Analysis view: files that import yours, same-issue warnings, claimed issues without a branch, card details. Led by bbbguji.

## 2026-12-15 — Code steward: hansliao2015 for PR #39
**What:** hansliao2015 was code steward for PR #39 (bbbguji, Plan view compares what branches really change): ran the tests (149 passed, macOS), reviewed the changes with Claude Code, ran `in_flight_branches()` on our own repository (0.5 s), approved it with four non-blocking suggestions and merged it.
**Handoff:** suggestions left as follow-ups: one commit on two branch names is drawn twice; `match_branches()` only strips `origin/`; the inner `started()` shadows a parameter; an extra blank line in this file.

## 2026-12-17 — Teammates waiting for a merge are told in a comment by a GitHub Action
**What:** When a pull request is merged, `.github/workflows/notify-on-merge.yml` runs `impactmap/notify.py`, which comments on that pull request and @-mentions the owners of `PLAN.md` tasks that were waiting for it (a step of theirs had it as a blocker, or they list it under After). GitHub then notifies them, by email too if they have that on. Who waited is computed with the Plan view's own steps, before and after the merge, so the comment and the page agree; the AI plays no part. The toast on the Plan view stays for people who have the page open.
**Why:** The toast only reaches someone who has the Plan view open at that moment. A comment reaches the person waiting wherever they are, and an Action runs exactly once per merge even when nobody has the page open. Rejected: posting from the Plan view (every open window would post, or someone must remember to click), and email (SMTP secrets and a login-to-email map that GitHub mentions already cover). Known limits: forks get a read-only token, and the local demo repository is not on GitHub, so the demo shows the comment with `--dry-run`. Led by kiki0518.

## 2026-12-17 — Code steward: hansliao2015 for PR #40
**What:** hansliao2015 was code steward for PR #40 (kiki0518, "Plan this task" button): ran the tests (159 passed, macOS), reviewed `app.py` and `planning_page.py` with Claude Code, agreed with reusing the analysis instead of asking the AI again, approved and merged it.
**Handoff:** none; the separate Plan view was later removed (see 2026-12-20, The Timeline is the only view).

## 2026-12-18 — The Plan view fetches a GitHub repository again while it is open
**What:** For a GitHub URL the Plan view fetches again (git fetch and the open PR list) every minute with `GITHUB_TOKEN`, every 5 minutes without, so a merge or a new branch shows up with its toast without a reload. If that fetch fails, the page keeps the last data with a warning and tries again at the next interval. A local path is still never fetched.
**Why:** The page only watched local git refs, which never change for a GitHub URL until something fetches, so it stayed stale with nobody using it (its caption said "fetched again every 10 minutes", which only happened on a rerun). Without a token GitHub allows 60 requests an hour; a fetch costs 2 (open PRs and issues; the Plan view does not read issue comments), about 24 an hour for one open tab, so several tabs can still hit the limit. Rejected: fetching a local clone too (it would change the user's own remote refs behind their back). Led by bbbguji.

## 2026-12-18 — Code steward: hansliao2015 for PR #42
**What:** hansliao2015 was code steward for PR #42 (bbbguji, Plan view fetches again while open): requested one change (the "showing what was fetched at" time also moved on cached reruns) and noted that requests without a token could pass 60 an hour. bbbguji fixed the time and made the Plan view read only the issue list; hansliao2015 re-ran the tests (152 passed), approved and merged it.
**Handoff:** several open tabs without a token can still hit GitHub's limit (noted in the README).

## 2026-12-19 — Code steward: hansliao2015 for PR #41
**What:** hansliao2015 was code steward for PR #41 (kiki0518, merge notifications): dry-ran the comment on the bookshop demo (only dave was mentioned) and checked that forks never get a write token. Requested one change (whoever merges should not be @-mentioned about their own merge), then checked the fix and its new test (162 passed), approved and merged it.
**Handoff:** bbbguji noted that a merged PR from a fork makes the job fail with a 403; not changed before the merge.

## 2026-12-19 — One timeline is the main view; the AI step starts from Add Task
**What:** The app opens on a start page that asks only for a repository and an optional GitHub token. It then shows a timeline (a plain Gantt chart) of everyone's open work and their work finished in the last weeks. Add Task describes a new feature or picks an issue; the AI predicts its files as before, and my task is drawn on the timeline with work on the same files or issue in red, work importing my files in amber, and the rest dimmed. Login, base branch and author window are no longer asked: the login is the token's, the base is `IMPACTMAP_BASE` or the default branch, the window is 90 days. Plan and Analyze stay as tabs for now. Cards can be dragged to another row; that order lives in the browser session only.
**Why:** Trying the page as our target user, it asked too much before the first question, two views predicted files the same way, and the Plan chart mixed a git graph with a Gantt chart. Rejected: keeping git-graph lines in the timeline (too many symbols), and sharing the dragged order with the team (it would need somewhere to store it). Led by kiki0518.

## 2026-12-19 — Code steward: bbbguji for PR #43
**What:** bbbguji was code steward for PR #43 (kiki0518, redesign around one timeline): ran it on Windows (195 tests passed) and through the demo bookshop, then requested one change (a token typed on the start page was lost inside dialogs, so a claim could fail or be posted from the `.env` account). Re-checked the fix in the browser and its new test (196 passed), approved and merged it.
**Handoff:** a real claim post with a typed token was not tested in the PR; bbbguji asked whether not-started `PLAN.md` tasks should be on the timeline (they are now drawn as planned tasks).

## 2026-12-19 — A GitHub token typed in the page stays in that browser session
**What:** A token typed on the start page is used for that browser session only. It is kept in a context variable, never in `os.environ`, a file, the cache keys (a hash is used) or the page address, and git gets it through environment variables for one command, so it never shows in error messages or `.git/config`. Without one, `GITHUB_TOKEN` from `.env` is used.
**Why:** Private repositories and claiming need a token, and users should not have to edit `.env`. Streamlit serves every session from one process, so `os.environ` would hand one person's token to everyone. Led by kiki0518.

## 2026-12-19 — A shared server opens GitHub URLs only
**What:** With `IMPACTMAP_GITHUB_ONLY=1` the start page accepts only GitHub URLs; a folder path shows an error. Unset, a local path still opens.
**Why:** On a deployed server a folder path opens that server's clones without asking GitHub, so a private repository one visitor opened with a token could be read by anyone. Rejected: dropping local paths everywhere (the bookshop demo and local testing use them). Led by bbbguji.

## 2026-12-19 — Code steward: kiki for PR #44
**What:** kiki was code steward for PR #44 (bbbguji, a shared server opens GitHub URLs only): checked that the start page and `?repo=` both go through `load_repo`, that a private repository's URL opened without access still fails on `git fetch`, and that the new test fails against main's `app.py` (197 tests passed). Requested one change (add `IMPACTMAP_GITHUB_ONLY` to the README's `.env` example with a line on when to set it), then approved the revision and merged it on 2026-12-19. The approval had no written comment.
**Handoff:** the flag is off by default, so a new deployment is only protected if someone sets it to `1`.

## 2026-12-20 — PLAN.md moves to its own branch and follows GitHub issues
**What:** `PLAN.md` now lives on `impactmap/plan`, a branch holding only that file, made from the base branch's `PLAN.md` the first time. The app syncs it with the open issues whenever it reads them and commits through the GitHub Contents API only when the text changed (retried on a teammate's commit in between). GitHub decides the facts: an assigned or claimed issue gets a `## #12` section, whose title and Owner follow GitHub, and a closed issue gets `**Closed:**`. People decide the dates: Start and End are never changed by the sync, End is optional (4 days without one), a new section starts on its claim's day and ends on its milestone's due date. Tasks written by hand keep their title and owner. The timeline ends a bar on its issue's closed day, else on its End, else after 4 days, and draws plan tasks nobody started. My own task's ends can be dragged; the days are saved with Claim. With a token, open pages poll the plan branch every 15 seconds, so a task one person adds appears for everyone. Without a token, or with `IMPACTMAP_PLAN_WRITE=0`, nothing is written.
**Why:** GitHub issues have no target date, and the claim comment would have been a second place for dates next to PLAN.md. A branch of its own lets the app commit without pull requests on the base branch, and git keeps every change. This reverses part of 2026-12-15: the plan is now written by the app, not only through pull requests. Rejected: milestone due dates alone (shared by many issues), Projects v2 date fields (GraphQL and another token scope), dates in the issue body (free text). Known limits: one page (100) of open issues is read, a branch is linked to a closed issue only by its name, and two pages with different cached issue lists can retitle a section back and forth until both fetch. Led by kiki0518.

## 2026-12-20 — A new feature can be saved to the plan
**What:** After Add Task, a new feature (no issue) has **Save to plan**: it commits the task to PLAN.md on the plan branch as the next `T<n>`, with my login as Owner, my files and the days I dragged (no End if I did not). My draft then becomes that PLAN.md task, drawn like everyone's. A claimed issue still reaches PLAN.md only through Claim.
**Why:** Only claimed issues were shared, so a teammate never saw work that had no issue. Rejected: opening a GitHub issue for every new feature and claiming it (posts to the repository for every idea, and more steps in the demo). Saving needs a token on a GitHub URL; a local path asks for the owner's login. Led by kiki0518.

## 2026-12-20 — A task without a Branch line uses its issue's branch
**What:** A PLAN.md task with an issue (a `#12` section from Claim, or an Issue line) and no Branch line takes the branch named for that issue (`12-x`, `issue-12`) or the pull request that closes it (`Closes #12`); a merged one first, and never a branch another task names. Statuses, the page's started/merged toasts, the Plan view and the merge notification all use it. A claim's files are written to its section's Files and follow the claim comment.
**Why:** Claim and Save to plan write no Branch, so a claimed task never counted as started or merged and nobody was notified. Rejected: writing Branch into PLAN.md when the branch appears (one more commit per branch, and it would go stale when a branch is renamed). Known limit: squash and rebase merges are still not recognised. Led by kiki0518.

## 2026-12-20 — Open pages check GitHub's branches with git ls-remote every 5 seconds
**What:** Instead of asking the REST API for the plan branch every 15 seconds (token only), every open page runs `git ls-remote --heads` every 5 seconds and fetches when any branch moved: the plan branch (a saved task or claim), a new or deleted branch, or the base branch (a merge). The full fetch every minute (5 without a token) stays for what moves no branch, e.g. a new issue or assignee.
**Why:** For the demo a teammate's change should show in seconds, and a merge's toast waited for the minute fetch. ls-remote costs no API request, so the 5,000-an-hour limit is not spent on polling, and a public repository needs no token. Rejected: polling the API every 5 seconds (720 requests an hour per tab, two branches double that; three tabs hit the limit) and ETag requests (one branch per request). Known limits: each open page runs git on the server every 5 seconds; a branch pushed to a fork moves no branch here, so its PR shows at the next full fetch. Led by kiki0518.

## 2026-12-20 — "What to do next" after an analysis, worded by the AI from git facts
**What:** Right under the analysis (Timeline summary band, and under Analyze) a panel gives a headline and up to five ordered steps. `impactmap/next_steps.py` builds the facts from git and GitHub (collisions, their authors and files, whether the issue can be claimed) and a second model call words them. Every step is checked: a ref, backticked path or `#N` not in the facts drops the step; a same-issue or same-files collision the AI leaves out is added back by rule with a warning. Mock mode, no key or an AI failure → the same facts worded by rules. Which of the two wrote it is shown on hover only (a visible line was noise to the user); a fallback still shows a warning; the summary is kept per set of facts, so reruns do not call the model again.
**Why:** Users saw separate warnings but not what to do first. vv-chang chose AI wording over rules-only; to keep "the AI suggests, git decides", the AI may only order and phrase facts git found and cannot hide or invent a collision. Rejected: sending people's names to be checked in free text (the UI shows names under each step instead). Led by vv-chang.

## 2026-12-20 — Code steward: bbbguji for PR #45
**What:** bbbguji was code steward for PR #45 (vv-chang, "What to do next" panel): ran it with real Haiku on the demo repository (210 tests passed), then requested changes (the last step could tell the user to claim a task that cannot be claimed). Re-checked the fix (211 tests passed; 0 of 6 runs mention claiming when there is no claimable issue, 3 of 3 do when there is one), approved and merged it.
**Handoff:** the panel pushes the timeline down after an analysis; left for a follow-up.

## 2026-12-20 — A GitHub token can be remembered in the browser
**What:** The start page has "Remember this token in this browser", off by default. When ticked, the token is kept in the browser's localStorage and used on the next visit; unticking it and pressing Next forgets it, and a saved token GitHub no longer accepts is forgotten by itself. The server still keeps it per session only. With `IMPACTMAP_GITHUB_ONLY=1`, `GITHUB_TOKEN` from the environment is never used.
**Why:** On the deployed app every reload, sleep or redeploy lost the session, so people typed the token again each time. This changes 2026-12-19 ("stays in that browser session") only when the user opts in. The shared-server rule closes a gap found while planning this: a `GITHUB_TOKEN` secret on Streamlit Cloud would make every visitor act as its owner. Rejected: sessionStorage (lost when the tab closes), a cookie (sent with every request, no safer against scripts), GitHub OAuth (GitHub is not OIDC, so `st.login` cannot do it; much more work). Known limit: any script on the page could read localStorage. Led by kiki0518.

## 2026-12-20 — Documentation placeholders are not hidden from the AI
**What:** The `NAME=value` rule in `safety.redact` leaves values that are only placeholder words: `your-openai-api-key`, `<token>`, `xxxxxxxx`, `changethis`, `example-password`. A value with digits, or in a known key format (`sk-…`, `github_pat_…`), is still hidden.
**Why:** Our own README's `.env` example raised "Hid 2 secret-looking value(s) in README.md" on every analysis, which reads like a leak during a demo. Rejected: dropping the `NAME=value` rule (it catches real committed passwords). Led by kiki0518.

## 2026-12-20 — Opening a repository never writes to it; the sync is saved with Save and Claim
**What:** The page brings PLAN.md in step with the issues in memory only. The sync is committed together with the user's own Save to plan or Claim, in one commit; a Claim always commits now, so its section and files reach PLAN.md for the merge notification. Without a token nothing warns until a Save or Claim fails. Also from the PR #46 review: `repo_scan.git()` sends and reads bytes (Windows text mode turned `\n` into `\r\n`, so the local plan was saved as `PLAN.md\r`), and `git ls-remote` runs with no credential helper (Git Credential Manager opened a login window on every poll).
**Why:** bbbguji's review: a visitor with a write token got a new `impactmap/plan` branch just by looking, and visitors without a token saw "Not saved" on every view. This reverses part of the 2026-12-20 entry "PLAN.md moves to its own branch": the app no longer commits the sync on its own. Known cost: a closed issue or a new assignee reaches PLAN.md on GitHub only at the next Save or Claim; until then every page shows it from its own sync. Led by kiki0518.

## 2026-12-20 — The Timeline is the only view
**What:** The Plan and Analyze views and the header tabs are removed; the page is the Timeline. What only the Plan view had moved there: Save to plan asks for the title, Owner (me by default, or a teammate), After (filled in from what my files wait for) and writes a Branch line (`t7-title-words`); Claim also asks for After; "When you can start" under my task gives the steps per file (`schedule_text.py`, rule text, no AI); my bar starts when the tasks it waits for end. The model choice is in Add Task (only with keys for both providers) and Also me became a toolbar popover (removed later the same day, see the "Also me" entry below). The git graph (team_diagram, Cytoscape) is dropped.
**Why:** The three views showed the same facts three ways, and the demo only used the Timeline. Without a Branch line a saved task never counted as started or merged. Rejected: a drafts area to plan several tasks at once (Add Task and Save to plan once per task does the same); keeping the git graph (nobody used it, and it loaded Cytoscape from a CDN). Led by kiki0518.

## 2026-12-20 — The Claim dialog picks files from a folder tree, with suggestions (UI_ref A5)
**What:** The Claim dialog has two columns. Left: the files grouped by folder, each with a checkbox (a folder's box checks all of it), a badge on files another branch also edits, folders that collapse, and **Add a file**, a search over the repository's files that lists up to 6 suggested files first and also takes a new path. Right: the overlap warning, the comment in short (4 files, then "…and N more"; **Copy markdown** copies all of it), After, and **Assign me** (on by default). Grouping and suggestions are in `impactmap/file_tree.py`. **Edit file list** uses the same checklist (UI_ref A5_1), with a **Why** popover per file in place of the affected-files table, and **Reset to the original guess**.
**Why:** Editing paths in a text box meant typing them from memory, and a typo claimed a file nobody would touch. Suggestions come from git and the analysis already made (worth-checking files, importers, files in the same folder), so no new AI call. Rejected: an AI call for suggestions (cost and a prompt change for something git already answers). Led by kiki0518.

## 2026-12-20 — "Also me" is removed
**What:** The Also me popover (pick other commit emails as yours) is gone, with `identity.suggestions()` and `identity.describe()`. Your own work is still recognised from the token's login: commits named after it or from its GitHub noreply email. The CLI keeps `--exclude-email`.
**Why:** The user asked to remove it; with the token's login most of one's own work is already recognised, and the popover was one more control on a page meant to be read at a glance. Known cost: commits made with another email (e.g. a school address) count as a teammate's, so they can show up as a collision. Led by kiki0518.

## 2026-12-20 — A card shows a hover card and, on click, a details panel (UI_ref H1-H2, D1-D3)
**What:** Hovering a timeline card shows what it is, who, when, the first lines of its issue/PR/task description, its first collision with the shared files and where its files are. A click opens a panel along the right edge: collisions (red, each with its shared files, or green "no collisions"), the description (or the branch's latest commit when it has no issue), and its files by folder, colliding ones red. Built from git and GitHub facts only (`impactmap/details.py`). An assigned issue with no files can have them predicted from the panel: the existing file prediction, shown as an AI guess, kept in the session only. The legend of card kinds is removed (the hover card names the kind); the collision legend stays. Every dialog is centered vertically.
**Why:** The browser's plain tooltip and a small centered dialog did not show what collides or why. Rejected: D1's "Link an issue" (no way to link a branch to an issue yet) and posting from "Ask … to claim" (it opens the issue on GitHub instead). Led by kiki0518.

## 2026-12-20 — Save to plan suggests a title and description; the description is kept in PLAN.md
**What:** Save to plan asks the model once for a short title and a tidied description of the text I typed (`impactmap/task_text.py`, a new prompt, given only that text inside `<note>` tags, its answer checked). Without a key, in mock mode or when the answer fails the checks, the first sentence is the title and the text as typed the description, with a warning. Both are edited before saving. The description goes in PLAN.md as quoted (`> `) lines under the task's fields and shows in the task's details. Author (written as Owner) is a selectbox with me first and the team's logins, or any typed login; the dates are picked; After starts with the unfinished tasks that edit my files.
**Why:** The title was the raw description cut at 80 characters, and the rest of what I wrote was lost. Quoted lines cannot be read as a field, heading or code fence, so a description cannot change a task. Known limit: the new prompt is not in the prompt test suite (it predicts no files); it was only tested with fake clients. Led by kiki0518.

## 2026-12-23 — Code steward: bbbguji for PR #51
**What:** bbbguji was code steward for PR #51 (vv-chang, steward entries for seven PRs; docs only): checked all seven entries against the PRs with `gh` and their follow-ups on `main`, approved it with one non-blocking wording fix for the #37 entry and merged it.
**Handoff:** the #37 wording fix was not made before the merge.

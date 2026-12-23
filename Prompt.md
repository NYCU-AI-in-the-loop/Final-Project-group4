# Prompt Log

Every prompt that produced code, text, or a decision that ended up in the repo.
Tags: `new feature`, `main`, `summary`.

---

## 2026-11-23 — Impact Map first prototype `new feature`

**Who:** Hans
**Tool / model:** Claude Code, Claude Opus 5.5
**Related:** PR for branch `feat/impact-map`; DECISIONS.md entries dated 2026-11-23

### Prompts (in order, original wording)

1. "According to Group4_CP1.pdf and the Week 12 lab spec, discuss with me an initial implementation."
   → AI proposed a 5-step pipeline (ingest repo, find in-flight work, LLM predicts files,
   expand by imports, ranked output + failure states) and asked about stack and LLM.
2. "用python可以。LLM的api用.env，裡面有openai key。現在先做一個版本出來"
   → AI wrote `impactmap/` (repo_scan, predictor, analyze), `app.py` (Streamlit), CLI and tests.
3. "你建議可以拿哪個github repo去測試？可以用github上別人的repo。然後預設就用這個。"
   → AI compared candidates by open PRs/authors, picked fastapi/full-stack-fastapi-template,
   added `impactmap/github.py` (clone URL + fetch open PRs as `pr/<n>`) and made it the default.
4. "你覺得現在的實作怎麼樣？" → review of limitations (recorded in "Known gaps" below).
5. "幫我把現在的實作放到local repo上面" / "也更新Prompt.md, DECISIONS.md" → this entry.

### What we kept

- Overall pipeline and module split; Streamlit UI; OpenAI with JSON output; keyword fallback.
- Default demo repo fastapi/full-stack-fastapi-template.

### What changed vs. the AI's first output

- The AI first started writing code directly in this repo; we had it move to a scratch folder
  first, then copied it here on a feature branch after it ran.
- Bugs found while verifying (the AI ran tests + real runs, a human checked the output):
  - Crash when a predicted file had no commits in the last 90 days (`dict` has no `most_common`).
    Fixed + regression test.
  - Import expansion chained through several hops depending on sort order; limited to one hop.
  - Python imports in nested package roots (e.g. `lab11/src/teamboard/teamboard/tasks.py`
    imported as `teamboard.tasks`) were not resolved; now matched by module suffix + test.
  - CLI argument order was fragile; repo became a `--repo` option.

### How it was checked

- `python -m pytest -q tests`: 8 passed (temp git repos with fake teammates' branches; fake LLM client).
- Real OpenAI run on the default repo: predicted `login.py`, `deps.py`, etc. and flagged open PRs
  touching them. Streamlit UI driven headlessly (`streamlit.testing.v1.AppTest`) for empty,
  normal and off-topic input; bad API key → keyword fallback with a warning.

### Known gaps (not done yet)

- Prediction accuracy not measured (CP1 threshold: >60% precision/recall); next: replay merged PRs.
- LLM sees file paths only, not file contents.
- TS path aliases (`@/...`) not resolved: in the demo repo ~200 of ~260 frontend imports are missed.
- One-hop import expansion is noisy (e.g. `models.py` pulls in 15+ low-risk files).

---

## 2026-11-23 — Mock LLM mode `new feature`

**Who:** kiki · **Tool / model:** Claude Code, Claude Opus 5.5 · **Related:** DECISIONS.md 2026-11-23 (mock mode)

1. "Read SPEC-mock-llm.md to implement mock, ask me if you're not sure about some decision." (spec deleted; decision in DECISIONS.md)
   → `impactmap/mock.py`: fixed sample prediction, triggered by typing `mock = true`.
2. "I think to let the user type \"mock = true\" is a bit of strange, could I just use mock mode
   type in command? streamlit run app.py --mock?" → Streamlit rejects `--mock`, so we switched to
   the env variable `IMPACTMAP_MOCK=1` and removed the text trigger.

**Kept / changed:** kept the AI's mock module; dropped its mock tests (not worth it for a demo helper); changed the trigger (text → env variable).
**Checked:** existing 8 tests still pass; CLI with `IMPACTMAP_MOCK=1` on the default repo shows `source: mock`.

---

## 2026-11-23 — Risk highlight in Affected files table `new feature`

**Who:** kiki · Claude Code, Claude Opus 5.5 · branch `feat/affected-files-table-ui`

"修 Affected files table，我想要他在 high medium low 的 risk 能有紅、黃、綠，我不想要改變儲存格顏色，我想要他本身像是被 highlight"
→ switched to `st.table`, the only way to highlight the text itself (loses sort/search).
Checked: runs in mock mode without errors; colors not checked by eye yet.

## 2026-11-23 — Copyable file paths in Affected files table `new feature`

**Who:** kiki · Claude Code, Claude Opus 5.5 · branch `feat/affected-files-table-ui`

"the content in file column of Affected files table is too long for user, turn it into a copyable text(maybe show icon at the right side when hovering?)"
→ table drawn as HTML (`st.html`): file name + dim folder, copy icon on row hover. Streamlit strips `<svg>`, so the icon is CSS.
Checked: hover + copy tested in Chrome (light/dark) in mock mode.

---

## 2026-11-23 — Secret filter before sending repo content to the LLM `new feature`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/sensitive-filter` · **Related:** DECISIONS.md 2026-11-23 (filter secrets)

1. "閱讀專題要求與 repo……我負責的是『現在僅用檔名分析，應該要包含到讀檔案 repo (/root, 但要排除機敏檔案)』……仔細思考後和我討論目前做法可不可行、有哪些地方可以改進" → AI proposed a plan: root/sub-dir docs + per-directory index cached outside the target repo, keyed by git SHAs, and a secret filter first; split into several small PRs.
2. "粒度用目錄層級、LLM 摘要明確觸發、用方案B……開始著手處理PR1" → `impactmap/safety.py`, wired into the README read in `analyze.py`, `tests/test_safety.py`.
3. "DECISIONS.md再稍微精簡一點，之後再次檢查有沒衝突和錯誤後發出pr" → re-check found a bug: the `PASSWORD=...` rule also hid ordinary code (`password_hash = get_password_hash(password)`) in 19 of 252 files of the demo repo. Fixed: the value must be one literal ending the line, and dotted names (object attributes) are skipped → 0 false positives; added `.envrc`.

**Kept / changed:** kept the AI's module and tests; fake keys in tests are built by string concatenation so the repo never contains a real-looking key (push protection). Paths are not filtered, only contents.
**Checked:** 41 tests pass (8 old + 33 new). On the default repo: `.env` and `frontend/.env` are skipped, and no source/doc file has a redaction (false positives 19 → 0 after the fix). CLI in mock mode unchanged.

---

## 2026-11-24 — Move sidebar settings under the title `UI`

**Who:** kiki · Claude Code, Claude Opus 5.5 · branch `feat/settings-under-title` · **Related:** DECISIONS.md 2026-11-24

"want to remove side bar, and let the content in side bar move to under "Impact Map" heading."
"…there would be a long delay while opening and closing the side bar after analyses… so I think remove it would be a better choice" (reason, added to DECISIONS.md)
→ AI asked which heading (page title vs. graph subheader), layout, expander or not; agreed: page title, repo full width + 3 columns, all visible.
Checked: tests pass; app starts headless in mock mode.

---

## 2026-11-24 — Root and sub-directory docs as AI context `new feature`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/repo-docs-context` · **Related:** DECISIONS.md 2026-11-24 (docs context)

1. "PR已經merge了，開始做PR2。先說明之前程式是怎麼處理的，現在有修改哪一些東西、功能" → `impactmap/context.py` (find, clean, cap docs), wired into `analyze.py`; `predictor.py` drops the 3,000-char README cut and wraps docs in `<docs>`; CLI prints which docs were used; `safety.read_for_llm` now decodes as UTF-8 regardless of OS locale.
2. "再次確認pr2的內容有無錯誤" → re-check found two gaps: a doc containing `</docs>` could close the docs block early (prompt injection), and docs under `vendor/`/`node_modules/` would be sent. Fixed both + tests.

**Kept / changed:** kept the AI's module and tests. On the demo repo every run showed a yellow "doc over size limit" warning for CONTRIBUTING.md; changed to an info field (`context_skipped`), since leaving out a low-priority doc is expected.
**Checked:** 49 tests pass (41 old + 8 new). Demo repo: 4 docs found, 3 sent; input 2,731 → 4,293 tokens (gpt-4o-mini tokenizer). CLI and Streamlit (headless, mock mode) run without errors.

---

## 2026-11-24 — Cmd+Enter runs the analysis `UI`

**Who:** Hans · Claude Code, Claude Opus 5.5 · branch `fix/cmd-enter-submits`

"I found a problem where the UI hints: cmd+enter to submit, but it did not work properly. Am I misunderstanding it, or is it a real bug?"
→ AI found the hint actually says "Press ⌘+Enter to apply": outside a form it only applies the text and does not click Analyze (Streamlit 1.67 shows "submit form" only inside `st.form`). Wrapped the description box and Analyze button in a borderless `st.form`.
Checked: 49 tests pass; headless AppTest in mock mode: submitting the form renders the results with no errors.


---

## 2026-11-24 — Missing API key guidance and model availability `new feature`

**Tool / model:** Codex, GPT-6 · **Branch:** `feat/missing-api-key-warning` · **Related:** DECISIONS.md 2026-11-24 (API key availability)

### Prompts (original wording)

1. "請pull最新的main，並且重新開一個分支，我這次要實作的功能是，當沒有填寫.env時，前端要顯示miss api key等字樣"
2. "如果剛剛已經有建立新的分支，繼續修改就好"
3. "如果openai或是claude只要其中一個有就可以，miss的可以在下拉選單後面()寫出，那如果兩個都沒有，分析按鈕就要不能按"
4. "請根據這次所有的改動更新所有應該要更新的文件"

**Kept / changed:** Kept missing-key setup guidance and the submission guard. Changed the initial warning for every absent key to a warning only when both are absent; otherwise show `(Missing API key)` beside the unavailable provider. The current implementation uses a custom dropdown that disables unavailable options, selects an available provider initially, and disables Analyze when neither key is configured. Mock mode remains usable without keys. Updated README, `.env.example`, and the decision log to match, including the Streamlit 1.67 minimum and the distinction between UI prerequisites and CLI fallback.

**Validation scope:** Automated tests cover absent/empty/whitespace keys, either provider configured alone, both configured, disabled dropdown-option data, Analyze availability, setup guidance before a repository-loading failure, and mock mode. Streamlit AppTest inspects component data and simulated selection state; it does not establish browser rendering or native dropdown interaction correctness. Tests use simulated providers and do not call paid model APIs.

---

## 2026-11-26 — Git output crash on non-UTF-8 Windows (issue #21) `bug fix`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `fix/git-output-encoding` · **Related:** issues #21, #14 (Group 16, finding 1); DECISIONS.md 2026-11-26 (UTF-8 git output)

1. "現在開始修這個問題一(已經發出issue了，在issue#21，之後發PR)。先說明之前程式是怎麼處理的，現在有修改哪一些東西、功能。之後請你在一次完整的檢查相關程式有無問題(確保不會再有bug)" → `git()` decodes as UTF-8 and forces git's path/log encoding; CLI no longer crashes on names the output encoding lacks; `tests/test_encoding.py`.

**Kept / changed:** kept the fix proposed in #21. The check added two things it did not list: non-ASCII paths came back as `"\347\231..."`, and with `git()` alone fixed, `python -m impactmap.cli > out.txt` crashed on "é" under cp950.
**Checked:** 77 tests pass (70 old + 7 new) with `PYTHONUTF8=0` (cp950) and `1`; 6 of the 7 new tests fail on the old code under cp950. Streamlit (headless, mock mode, cp950) crashed before and works now; demo repo results are unchanged.

---

## 2026-11-29 — Team diagram and issue claims `new feature`

**Who:** kiki · **Tool / model:** Claude Code, Claude Opus 5.5 · **Branch:** `feat/team-diagram` · **Related:** DECISIONS.md 2026-11-29 (four entries)

### Prompts (original wording)

1. "我在想現在的專案會不會互動性太低，能不能把它做成更合作的形式？給我一點建議：我目前想到的是想辦法讓它更貼近 git 的 graph 一點，同一個專案的眾人彼此可以看到之後的狀態之類的"
   → AI suggested sharing planned work ("intents") and a lane view on top of git.
2. "我斟酌一下 現在的狀態是這個專案很難用，而且我覺得重點很不明顯，感覺應該要有辦法讓大家看到現在在解的 issue 之類的，讓大家知道彼此正在忙什麼，避免會有 conflict 的狀態" / "然後他可以直接去 issue 下面留言說即將要動到什麼之類的"
   → GitHub issues as the unit of work; a claim comment with a hidden JSON block as the shared state.
3. "應該會以 git 的紀錄當成中心吧？ 他本質上是一個 git graph 然後拉出去說誰正在做什麼（連到 issue）" / "可不可以靠拖卡片來 rebase?"
   → git graph backbone with issue cards; dragging to rebase becomes a preview only (deferred).
4. "我覺得好像還是可以有輸入自己想動什麼的部分，就那個當作 issue 以外的另一種 input，但就式同時可以看到現在在被動的有哪些"
   → the free-text Analyze stays and becomes a private draft card on the same diagram.
5. "開始照 redesign.md 開始改，維持 atomtic commit" → AI asked two rounds of design questions; answers: scope = data layer + diagram, no CLI; link issues by PR closing keyword, then branch name; settings stay out of the sidebar; tests at the end; "都照你的建議" for the rest.

**Kept / changed:** The proposal (kept locally, not in the repo) said "move settings to the sidebar"; changed after DECISIONS.md 2026-11-24 showed the sidebar was removed for lag. Cytoscape taxi edges were replaced with Python-placed corners after they drew crossing "ladders". AI escaped `--` in the hidden JSON as `\u002d` (a name containing `-->` would have ended the HTML comment) and kept that escape outside the f-string for Python 3.11.
**Checked:** 77 existing tests pass after every commit (no new tests yet: deferred to a later commit, as agreed). Run on a Python 3.12 venv: the local `.venv` is Python 3.10, and Streamlit 1.67 needs 3.11+, so 8 UI tests fail there before and after this branch. Browser checks with headless Chrome in mock mode on the demo repo: the diagram renders 11 PRs + 1 branch; Analyze adds the draft card; the claim dialog shows the AI's files, overlaps and the exact comment. Posting was checked only with a fake `save_claim` (no comment was posted to any real repository); AppTest cannot click buttons inside `st.dialog`. The demo repo has no open issues, so the planned and unknown cards were checked with fake issue data.

---

## 2026-11-29 — Board as a whiteboard; collisions against one intention `new feature`

**Who:** kiki · **Tool / model:** Claude Code, Claude Opus 5.5 · **Branch:** `feat/team-diagram` · **Related:** DECISIONS.md 2026-11-29 (collisions against one intention)

### Prompts (original wording)

1. "現在圖片那邊呈現太少資訊了" → AI asked which information; answer: who it overlaps with → names on cards and labelled arcs.
2. "我想像的 graph 區應該是可以隨意拖曳滑動的，風格上像這樣：… 一眼看到的只有那個 branch 相關的 branch name 跟 issue number，更細節的地方需要靠 hover 來顯示，或是去點那個 PR 的文字之類的" (with a screenshot of a dark whiteboard UI as style reference) → dark dotted pannable canvas, compact cards, hover tips, double-click to GitHub.
3. "Who is working on what 的視窗應該要更長更大（或是甚至可以按個按鈕extend full screen 他的定位更像一塊白板" → board at least 75% of the window, full-screen button.
4. "這個的預設值我希望是展開的" (Repository and settings) → expander starts open.
5. "本來的 affected file 跟其他的 graph 以外的事不是都不見了？" → AI found the table only showed while the draft was selected (a bug) and that the graphviz map was removed on purpose.
6. "現在如果我都沒有input text 進去，這樣要分析什麼？我們不是希望要分析 conflict 嗎？" / "不輸入的時候其實不應該要分析東西，一定要輸入 … 「我現在想要做 .... 的功能」「我正在寫 #12 的 issue 」接下來的圖都是根據會不會跟這個 intention 撞到來 analyze" → AI asked four questions; answers: neutral board without input, one text box, highlight only my collisions, fold claiming into the input.

**Kept / changed:** AI proposed a mode switch for the two kinds of input; the team chose one text box. AI's first board design compared every pair of cards; replaced by collisions against the intention. Inside Streamlit's shadow DOM, Cytoscape's hover events never fire, so hover is tracked on the canvas element; headless Chrome refuses real full screen, so a window-filling fallback was added.
**Checked:** 77 existing tests pass after each commit (Python 3.12 venv; no new tests yet). AppTest with fake issue data: no input (neutral), "#7" with a claim (no AI call, its card marked as mine), free text, "#9" unclaimed (Claim #9 shown), "#99" unknown (warning). Headless Chrome: pan, hover tips on cards, commits and arcs, click keeps the view, window-filling full screen. Not checked: real browser full screen, wheel zoom, double-click opening GitHub.

---

## 2026-11-29 — Prompt test suite with Claude `new feature`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 (suite runs: claude-haiku-5-5) · branch `feat/prompt-test-suite` · **Related:** DECISIONS.md 2026-11-29 (prompt test suite)

1. (summary) Asked the AI to build the prompt test suite and run it on Claude with the team's API key → `evals/run_prompt_suite.py`, `evals/prompt_cases.json` (12 fixed cases + 10 commit replays), results in `evals/results/`.

**Kept / changed:** kept the AI's runner and cases. The AI's first fix (prompt: never list new files) changed nothing measurable over two runs, so it was dropped, as were two prompt changes for precision (v2–v4). Kept only the JSON parsing fix, which came from a real failure (R8).
**Checked:** 81 tests pass (77 old + 4 new); 3 of the 4 new tests fail on the old parser. Suite run twice per version (10 runs); the key stays in the gitignored `.env` and appears in no result file.

---

## 2026-11-29 — CLAUDE.md and prompt documentation card `summary`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `docs/claude-md-prompt-card` · **Related:** CP2 (CLAUDE.md, prompt documentation card)

1. "先更新最新進度後，做 CLAUDE.md 和 prompt documentation card。有任何問題都和我討論" → `CLAUDE.md` (commands, design rules, how to change the prompt, team process), `PROMPT_CARD.md` (what the AI does, how it is prompted, how it fails), one README line linking both.

**Kept / changed:** kept the AI's structure. Removed two claims the eval data cannot support (confidence vs. correctness is not recorded); the rule "commit/push only when asked" was cut to "the author reads every changed line".
**Checked:** every number in the card matches `evals/README.md`; 81 tests pass.

---

## 2026-11-30 — Raising prediction precision `new feature`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 (suite runs: claude-haiku-5-5) · branch `feat/precision` · **Related:** DECISIONS.md 2026-11-30 (code check); issue #18

1. "現在在最新的main下，仔細思考後，和我討論改善方法，嘗試把正確率拉高。我任何問題都先和我確認" → AI proposed five approaches; I chose four (edit/check tiers, code check, file cards, a larger model), a hold-out set with PR descriptions, and lenient scoring next to the strict one.
2. Decisions asked one by one (run the cheap ones first, hold-out rule 2023 or later, adjust the code check once, keep only the best, UI later).
3. "把這些限制寫進 evals/README.md。另外列出表格比較不同方法在不同資料上的數據" → comparison table and "Limits of this evaluation" in `evals/README.md`; card and CLAUDE.md updated, plus vv-chang's notes on #25 (`--provider claude`) and #26 (no key disables Analyze).

**Kept / changed:** kept the code check. Dropped the file cards (PR3) and the tiers prompt after measuring them; the larger-model run was not done. Removed two hold-out commits from 2020 (old repo layout).
**Checked:** 86 tests pass (81 old + 5 new) with `PYTHONUTF8=0` and `1`; dev set 2 runs per approach, hold-out 2 runs each; one real analysis of the demo repo.

---

## 2026-12-01 — Empty result state for keyword fallback `bug fix`

**Who:** vv-chang · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `fix/19-keyword-empty-result` · **Related:** issue #19

1. "二個issue要開二個分支處理，先處理#19" → `Report.empty` and `next_steps()` in `analyze.py`; the UI shows an error with next steps instead of an empty table and "Nobody else is working on these files"; the CLI prints a NO RESULT block; README explains what keyword matching can and cannot find; PROMPT_CARD.md "Weak fallback" row updated.

**Kept / changed:** kept the AI's version after reading every changed line; PROMPT_CARD.md row added after asking which docs were missed.
**Checked:** 91 tests pass (89 old + 2 new); CLI without API keys on "Add password reset by email" prints the no-result state.

---

## 2026-12-01 — Multi-repo evaluation `evaluation`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 (suite runs: claude-haiku-5-5, claude-opus-5-5) · branch `feat/eval-v2` · **Related:** DECISIONS.md 2026-12-01; CP2 updated evaluation report

1. "跟我討論該怎麼設計這個evaluation dataset、測試範圍。其中也可以測試將模型更新(opus5.5)的效果" → AI proposed repos after the training cutoff, issue text as descriptions, strata by file count and three setups; I chose each option (litestream + bottom + our repo, fastapi as a memory control, Opus two runs after a cost estimate).

**Kept / changed:** kept the selection rule; fixed two selector bugs found while reviewing the picks (a 0-file PR counted as 2–3 files; fastapi tooling PRs not skipped, now the hold-out gitmoji rule). fastapi window moved before 2026-07 because only one new PR was left.
**Checked:** 86 tests pass; every case list read before any model run; 2 runs per setup (Opus about $8 in total); the key stays in `.env`.

---

## 2026-12-02 — Merge day worksheet `summary`

**Who:** kiki · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `docs/merge-day` · **Related:** DECISIONS.md 2026-12-01 "Merge day"

1. (summarised) Fill in the merge day worksheet afterwards for the merges on 2026-12-01 → AI drafted `docs/merge_day.md` and the DECISIONS entry from the PRs and merge commits.

**Kept / changed:** wrote the team check answers myself.
**Checked:** PR numbers, merge times and conflicts against GitHub and `git log`.
## 2026-12-01 — Exclude the user's own commits by email `bug fix`

**Who:** hansliao2015 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `fix/22-exclude-own-commits` · **Related:** issue #22, DECISIONS.md 2026-12-01 (own work)

1. "我覺得現在的做法感覺有點naive" and follow-ups → AI explained that git commits have a name and an email but no login, and compared guessing (name rules, local git config, GitHub API) with a strict default plus manual exclusion; I chose strict + manual by email, no API and no local git config, and rewrote #22.
2. "因為改的東西比較多，可以分不同commit，然後確認沒問題再繼續做。我覺得可以改analyze的架構" → five commits: emails in `repo_scan`, `identity.is_me`, `analyze()` split into `for_user()`, the **Also me** picker and `--exclude-email`, then this doc commit; I approved each step before the next and tried the picker in the UI.
3. "press enter to apply，好像使用者沒有辦法確定現在生效的是什麼？" → a line saying what is hidden right now (`identity.describe`).

**Kept / changed:** I rejected tags in the login field (kept the login single, used tags for emails) and reading the local git config.
**Checked:** 104 tests pass (91 old + 13 new; most new tests were seen failing before the code); template repo in mock mode and with the Claude API: login `tiangolo` shows Sebastián Ramírez until `tiangolo@gmail.com` is picked, `alejsdev` is hidden by her noreply email, and neither change calls the AI again. Browser check: the AI drove the page in Chrome (Playwright, mock mode, login `tiangolo`); it found "Select all" in the picker, emails shown as mailto links and a repeated hint, all fixed in the last code commit. Not covered: the board (the template repo has no branches without a PR) and narrow screens.

---

## 2026-12-01 — Walking skeleton worksheet `summary`

**Who:** kiki · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `docs/walking-skeleton` · **Related:** merged PR #7

1. (summarised) Fill in the walking skeleton worksheet afterwards from our session notes and the PRs → AI drafted `docs/walking_skeleton.md`.

**Kept / changed:** kept Part 1 and the path as we wrote them; rewrote the team check.
**Checked:** PR numbers and authors against GitHub.

---

## 2026-12-13 — PR #35 review round: Also me survives Clear, login normalised `bug fix`

**Who:** hansliao2015 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `fix/22-exclude-own-commits` · **Related:** PR #35 review by kiki (2026-12-02)

1. "PR35 我有 comment 可能需要改一些東西 跟解 conflict" → AI merged main (Prompt.md: kept both 2026-12-01 entries), wrote a UI test reproducing kiki's point 1 (pick an email → Clear → analyse again: the pick was gone), then moved the picks to `also_me`, which no widget owns, as kiki suggested.
2. Point 2 → tests first, then `_looks_like()` normalises the login like names and emails, and a login under 4 characters only matches when equal.

**Kept / changed:** kiki's suggested fix as written; point 3 was already in the PR body.
**Checked:** 106 tests pass (104 + 2 new; the Also me UI test was extended and seen failing first).

---

## 2026-12-13 — Plan view: task creation on a timeline from PLAN.md `new feature`

**Who:** hansliao2015 · **Tool / model:** Claude Code, Claude Opus 5.5 (app runs: claude-haiku-5-5) · branch `feat/planning-page` · **Related:** CP3 split (專案任務建立, 盛瑋 and 漢軒); DECISIONS.md to follow once the team agrees

1. "我覺得我們的理解不太一樣……timeline view 的渲染會根據專案的文件(source of truth)，這個文件可以由llm幫忙維護" → instead of the database the team discussed, the timeline is read from `PLAN.md` on the base branch and status comes from git; built on a separate Plan page so it does not collide with the Analysis page. AI wrote `impactmap/plan.py`, `planning_page.py` and the prototype.
2. "表單按送出之後直接開pr，會不會有點太武斷了……demo的時候也會讓其他人試用" → new tasks become session drafts first; only the demo repository (`demo/make_demo_repo.py`) can save them to PLAN.md, and nothing is posted to GitHub.
3. "github tokens我要給他什麼權限？" → classic token with `public_repo` only (summarised; the token stays in `.env`). The owner field defaults to the token's login, and an issue can be picked as the task.
4. "感覺有點拖累開發……從最現實的情況去想" and "重複造輪子、agent衝突這點，其實並沒有那麼嚴重" → I rejected "agents collide" as the main problem. We settled on a planning helper: one sentence → the AI predicts files → conflicts and steps are computed (not by the AI) → the developer reviews and adjusts. Waiting is suggested, never forced.
5. "盡量從ux角度去想怎麼樣是懶人受益的做法" → per-file steps ("start now with X, Y after T2"), a one-line headline, example tasks, two-person demo scripts (`demo/act.py start|merge`).
6. "做成像git graph(vscode套件)那樣，是以branch為單位？" and "一個人做完功能，畫面會自動跟著變動" → the timeline became a git graph that runs into the future (dataviz skill for colours and marks), updates itself every 3 s with a toast when a teammate starts or merges a branch. Later: thicker lines that curve into their rows.
7. "這部分好像做了太多功能？CP2……分工不均" → screenshots and a Notion page for the team; parts to hand over listed there. Compared with the Analysis graph: Plan only draws tasks in PLAN.md and checks planned files, not real diffs or imports, so Analysis stays until the two are merged.

**Kept / changed:** PLAN.md instead of a database, the separate page, drafts before any write, and the split proposal are my calls, waiting for the team. I asked for the graph style, curves and the live update; the AI dropped drag-to-pan (a fixed 7-days-back window instead) while fixing a graph that stopped redrawing.
**Checked:** 129 tests pass (23 new in `tests/test_plan.py`, fake model clients). Two browser windows on the demo repo (Playwright): Alice's merge showed up on Bob's graph with a toast within about 3 s. Haiku on "Pay with a saved card" gave the same 3 files on 3 runs. Not covered: GitHub URL repos are cached about 10 minutes, so they are not live.

---

## 2026-12-15 — Plan view compares what branches really change `new feature`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 (app runs: claude-haiku-5-5) · branch `feat/plan-real-work` · **Related:** PR #38; DECISIONS.md 2026-12-15

1. "這幾個問題存在嗎?哪一些比較重要?" (a teammate's list of gaps between Plan and Analysis) → AI reproduced them on the demo repository; the worst: Plan called files free while someone was changing them on a branch missing from PLAN.md or outside their plan.
2. "先處理比較嚴重的1、2。過程中有任何問題或疑問都先和我確認" → AI asked four questions before coding. I chose: only these two gaps in this PR; "check with them first" instead of waiting; mark files as outside the plan; "Also me" on the Plan view too.
3. "再檢查一下這次新增的功能有沒有什麼問題" → AI found four more cases: two tasks sharing a branch waited for each other, a renamed file was missed under its old name, many branches made a very long message, and two people who changed the same file were each told to wait for the other. For the last one I chose "agree who merges first".

**Kept / changed:** planned and real files are combined (the list suggested real diffs; those miss work not started yet). AI also made `in_flight_branches()` skip branches with their own history (e.g. `gh-pages`), which made it fail.
**Checked:** 149 tests pass (13 new). In the browser with real Haiku: a branch missing from PLAN.md showed up on bob's open page by itself.

---

## 2026-12-15 — "Plan this task" opens the Plan view with the analyzed task `new feature`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-from-analysis` · **Related:** CP3 split (kiki: a button on the Analysis view that carries the result to the Plan view)

1. "先幫我分析一下目前專案的狀況，我需要等別人才能開始嗎？" → AI found the Plan view already merged (#38, #39), so nothing to wait for, and pointed at the Plan form's session keys and the rule that a new title asks the AI again.
2. "好，先開 branch 做排進計畫按鈕" → AI wrote a full-app test first (AppTest), then `planning_page.prefill()` and the button. The files go in as the prediction for that title, so the Plan view does not ask the AI a second time.
3. "請說明如何在本機執行並測試此功能。" / "目前畫面上未顯示 Plan this task 按鈕，請協助確認原因。" → run steps on the demo bookshop; the button was missing because I was on the other branch.

**Kept / changed:** `prefill()` lives in `planning_page.py` so the Plan form's key names stay in one file. The button only shows when files were found.
**Checked:** 150 tests pass (1 new). Streamlit logs one "default value and Session State" warning when the view switches (log only, not on the page); left as is because it is the view widget's URL binding.

---

## 2026-12-17 — Merge comments for teammates who waited `new feature`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/merge-notifications` · **Related:** CP3 split (kiki: real notifications instead of the Plan view's toast); DECISIONS.md 2026-12-17

1. "處理 GitHub comment" → AI asked who should post the comment; I chose a GitHub Action on merge over a button on the Plan view, and to commit the button branch first.
2. AI wrote `tests/test_notify.py` first (the demo bookshop with a real merge of T2, fake GitHub API), then `impactmap/notify.py` and the workflow. A test caught a wrong first version that said a file still waited when only another file of the same task did; now each file says who it waits for.
3. "幫我想一個範例的 new feature" → "Free shipping on orders over 1000" on the demo: `orders.py` can start now, `cart.py` waits for alice's T2; after merging T2 the comment @-mentions carol and dave.
4. "那在網頁那邊做什麼事情的時候 會有 github action?" → nothing on the page triggers it: only a merge on GitHub. The page and the Action meet in PLAN.md.

**Kept / changed:** I chose GitHub comments and the Action. The comment goes on the merged pull request, not on each waiting task's issue, so there is one comment per merge.
**Checked:** 159 tests pass (9 new). `--dry-run` on the demo after `python demo/act.py merge T2` printed the comment for dave. Not covered: the workflow has not run on GitHub yet; it only runs once it is on `main`.

## 2026-12-18 — Plan view fetches GitHub again while it is open `bug fix`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-github-refresh` · **Related:** DECISIONS.md 2026-12-18

1. "先更新到最新main上，之後仔細思考，檢查還有沒有哪裡有問題或缺乏什麼功能。我要再發一個PR。有任何問題或疑問都先和我討論" → AI found and reproduced: a GitHub URL's Plan view never updates by itself; squash-merged tasks go back to "not started"; `PLAN.md` lines mixing backticks drop names; hans's four notes on #39. Merge comments outside the app are kiki's #41, so not repeated.
2. Choices in AI's question form: only the GitHub refresh in this PR; every minute with a token, 5 without; local paths not fetched.
3. "隊友有要求我做修改，先說明有什麼問題" (hansliao2015's review of #42) → AI checked both points: the warning's time moved on every rerun (a bug); the rate estimate was right in direction, though the fastapi numbers were high (1 open issue, no comments). I chose to also stop the Plan view from reading issue comments it does not use: 2 requests a fetch.

**Kept / changed:** AI rewrote its first, harder-to-read version of the fallback before showing me the change. Repo warnings (e.g. rate limit) now also show on the Plan view.
**Checked:** 152 tests pass (2 new; after the review they also check the warning's time and that the Plan view reads no comments). Plan view on this repository's real GitHub URL: fetched on open, and again when the interval was forced to pass, with no error.

---

## 2026-12-16 — Redesign around one timeline (UI reference A1–A4, L3) `new feature`

**Who:** kiki · **Tool / model:** Claude Code, Claude Opus 5.5 (app runs: mock mode) · branch `feat/redesign-ui` · **Related:** DECISIONS.md 2026-12-19

### Prompts (in order, summarised)

1. 「以 target user 的角度檢視目前的網頁。」→ too many settings up front, two overlapping views, a chart mixing a git graph with a Gantt chart.
2. 「逐步釐清使用流程：先輸入 repo URL 與 token，再顯示整個團隊的工作，最後由 Add Task 加入新功能或認領 issue；圖表改為單純的甘特圖。」→ the flow; colliding work is colored, the rest dimmed.
3. 「依照 UI reference 改版。」→ start page (A1), fixed header with the views as tabs, timeline (A2), accent `#67D4F5`; several rounds of styling.
4. 「時間軸可左右捲動以查看已完成的工作；移除設定欄位，登入身分改由 access token 取得。」
5. 「時間軸上的卡片可點擊查看詳情、雙擊開啟 GitHub，之後實作 A3 與 A4。」→ Add Task, collisions on the timeline, and card details that name the work colliding with it.
6. 「將 Plan 頁面的 toast 通知也加到時間軸。」→ shared `impactmap/live.py`.
7. 「讓每張卡片（包括自己的 task）都能上下拖曳，放開時插入該位置。」
8. 「在顯示 A2 之前加入 L3 載入畫面，讓 A2 一次完整呈現。」
9. 「將目前的變更拆成 atomic commits，docs 不 commit。」→ the redesign proposal and reference screens stay out of the repo.
10. 「處理 PR #43 的 review comment。」→ every dialog sets the session's token first: a button inside a dialog reruns only the dialog, which lost the typed token (found by bbbguji).

**Kept / changed:** the flow, the plain Gantt chart, removing the settings and the loading screen are my calls. From the AI I kept the per-session token and the per-session row order; I rejected its first drag version, which swapped cards.
**Checked:** 196 tests pass (34 new; each commit passes on its own). Headless Chrome on the demo repository (mock mode): clicks, Add Task, collisions, dragging, merge toasts, and the loading screen (also on the fastapi template). Not covered: claiming on a real GitHub repository, Windows, narrow screens.

---

## 2026-12-19 — Shared server opens GitHub URLs only `bug fix`

**Who:** bbbguji · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `fix/github-only-deploy` · **Related:** DECISIONS.md 2026-12-19

1. 「部署前再做最後的檢查……檢查網站上會不會有任何資安漏洞」→ AI ran the demo repository with a real Haiku key and found that the URL box also opens a folder on the server, e.g. another visitor's private clone under `repos/`, without GitHub checking access.
2. 「先修再部署」→ `IMPACTMAP_GITHUB_ONLY=1` (set only on the server) refuses folder paths; local use is unchanged.
3. 「隊友有找到問題，說明問題並做出修正」(kiki0518's review) → README's `.env` example lists the flag and says when to set it.

**Checked:** 197 tests pass (1 new; it fails without the fix). On the page, `repos/RightWay1212__tools-ai-text-to-chart` opened the timeline before the fix and shows an error after.

---

## 2026-12-20 — PLAN.md on its own branch, dates from GitHub issues, dragging my task's days `feature`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-branch-sync` · **Related:** DECISIONS.md 2026-12-20

1. 「/grill-me add new feature: when rendering Timeline, it could get the target time & start time from GitHub issue; if the issue has been closed, use the closed date as the end; if not, use the target time; the default end time is 3 or 4 days after open. Make the new task able to edit open/close date by dragging the left and right.」→ AI asked 9 questions (where a target date can live on GitHub, which end wins, who may drag what); all its recommendations accepted.
2. 「Each time we run the timeline, check that PLAN.md has all the GitHub issue changes. PLAN.md exists on one branch of the user's repo (only this file on it) and is committed whenever it changes.」→ 15 more questions: the plan branch replaces the claim comment as the place for dates; sync rules, write path, failure handling.
3. 「start building; also if user A adds a new task, user B watching the same timeline should also update.」→ planned tasks are drawn on the timeline, and pages poll the plan branch.

**Kept / changed:** the rules (GitHub decides facts, people decide dates; only my own task can be dragged; dates saved on Claim) are decisions from the Q&A. The AI added drawing plan tasks nobody started, so that a teammate's new task is visible at all, and marking them when they plan my files.
**Checked:** 212 tests pass (15 new: sync rules, a commit that loses to a teammate's and is redone, nothing written without permission, a local plan branch that leaves the checkout alone, dates and handles on the timeline). Not covered yet: dragging in a real browser and committing to a real GitHub repository.

---

## 2026-12-20 — Save a new feature to the plan `feature`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-branch-sync` · **Related:** DECISIONS.md 2026-12-20 (A new feature can be saved to the plan)

1. 「整理一下我還需要做什麼」(sync: A adds a task, B's timeline draws it at once) → AI found that only Claim wrote to PLAN.md; a New feature stayed in A's session. It offered (a) write it to PLAN.md, or (b) open an issue and claim it.
2. 「這邊先幫我實作完成」→ AI picked (a) (`plan_sync.add_tasks` already existed, nothing posted on GitHub): a **Save to plan** button and dialog on the timeline.

**Kept / changed:** the AI found that the success message disappeared at once, because live.watch() reruns the page when the plan branch moves; it now stays for 10 seconds.
**Checked:** 214 tests pass (2 new: a saved feature is in PLAN.md with its files and shows on a second session's timeline; a claimed issue has no Save to plan). Not checked yet: two browsers on a real GitHub repository.

---

## 2026-12-20 — Notifications for claimed tasks `bug fix`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-branch-sync` · **Related:** DECISIONS.md 2026-12-20 (A task without a Branch line uses its issue's branch)

1. 「我想確認現在如果要 demo 通知的形式 是會在頁面上也會呈現嗎？」→ AI read the code: the page toast and the merge comment both need a Branch line in PLAN.md, which Claim and Save to plan never write, and a claim wrote no Files; so neither would fire in the demo.
2. 「好，幫我做正式修」→ plan.link_branches() links such tasks to their issue's branch (name or "Closes #N"); notify passes the PR description; Claim's files go into PLAN.md through the sync.

**Kept / changed:** the AI also linked tasks on the Plan view, where the claimed branch would otherwise be listed as unplanned work.
**Checked:** 218 tests pass (4 new: a claimed issue's branch starts, merges and notifies the teammate on the same file; "Closes #1" links a branch with any name; a merged branch wins and a named one is never taken; claim files follow the claim). The two scenario tests fail with linking turned off. Not checked: a real merge on GitHub.

---

## 2026-12-20 — Poll GitHub's branches with git ls-remote `feature`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-branch-sync` · **Related:** DECISIONS.md 2026-12-20 (git ls-remote every 5 seconds)

1. 「不能更頻繁的輪詢嗎？」→ AI explained the API limit (5,000 an hour per token, shared by the user's tabs) and proposed `git ls-remote` (no API request) every 5 seconds, fetching only on a change; ETag requests as the other option.
2. 「好，改成 ls-remote 每 5 秒」→ github.remote_heads() and live.POLL_SECONDS = 5; repo_scan.git() got a timeout.

**Kept / changed:** the AI added the timeout and `GIT_TERMINAL_PROMPT=0` so a slow network or a private repository without a token cannot hang the page, and polls only `--heads` (a repository's `refs/pull/*` keeps every closed PR).
**Checked:** 221 tests pass (3 new: a change in GitHub's branches fetches once; remote_heads sends the token as environment only and never waits for a password; git gives up after its timeout). One real `ls-remote` of the public example repository took 0.56 s without a token. Not checked: two browsers on the deployed app.

---

## 2026-12-20 — "What to do next" summary after an analysis `new feature`

**Who:** vv-chang · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/next-steps-summary` · **Related:** DECISIONS.md 2026-12-20

1. 「我現在要開發一個新的feature功能，主要是在分析完時，要有一個統整的內容，讓user知道下一步要做什麼」→ AI proposed rule-based steps from git facts and asked who writes them and where.
2. Answers: AI writes the summary; show it on Timeline and Analyze, right under the analysis, easy to read at a glance → `impactmap/next_steps.py` (facts from git, AI wording checked against them, rules as fallback), panel in `app.py`, CSS in `layout.py`.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 207 tests pass (10 new). A conftest fixture answers any summary call made without a fake client, so UI tests that set a placeholder key stay offline. Not run yet: the real model on this prompt (no eval cases for it).

---

## 2026-12-20 — Remember the GitHub token in the browser `feature`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/remember-token` · **Related:** DECISIONS.md 2026-12-20 (A GitHub token can be remembered in the browser)

1. 「可以解釋一下現在 deploy 的方法嗎？構思有沒有辦法使用 localStorage 來存 GitHub Access Key」→ AI explained the token flow and proposed an opt-in v2 component reading and writing localStorage; it also found that a `GITHUB_TOKEN` secret on Streamlit Cloud would be used for every visitor.
2. 「我不知道這樣有沒有辦法使用 localStorage 來存 key」(the org's OAuth approval for Streamlit Cloud) → AI explained that the approval only lets Streamlit deploy from the repository; localStorage is in the visitor's browser and unaffected.
3. 「那我們先來繼續做下一個 task」→ built: token_store component, Remember checkbox, forget on untick or when GitHub refuses the saved token, and `GITHUB_TOKEN` ignored on a shared server.
4. 「delete this: Optional for public repos. Required for private repos…」→ the help text under the token box is removed from the start page (README's GitHub token section still says when a token is needed and what not to do on a shared computer).

**Kept / changed:** the AI first drew the component on every page, which made it the first component and broke a test that took the timeline as the first one; it now appears only on the start page and for the one run that saves or forgets. A token kept after HOME used to be dropped when the token box was left empty; it is now used.
**Checked:** 216 tests pass (5 new: the start page asks the browser; saved only when ticked; a saved token is used and unticking forgets it; a refused saved token is forgotten; a shared server ignores `GITHUB_TOKEN`). Not checked: localStorage in a real browser (no browser automation here).

---

## 2026-12-20 — Next needed a second click; a refused saved token stayed saved `fix`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/remember-token` (PR #48, review by bbbguji) · **Related:** DECISIONS.md 2026-12-20 (remember the token)

1. 「為什麼現在在初始畫面按 next 會先閃一下 要按第二下才會真的開始？」→ AI drove the page in headless Chrome: about 0.5 s after Next, token_store.js answered `loaded` again when Streamlit redrew it, and that rerun stopped the Next run before a slow repository (first clone) opened. Fixed: `load` answers once per page.
2. 「help me check the comment on #48 PR」→ the review's blocking item was that bug. Checked in Chrome: a refused typed token now shows its error after one click. Also found that a refused *saved* token showed "forgotten" but stayed in local storage (the forget waited for a rerun that an error never starts): now told to the browser in the same run. README: the Remember paragraph moved below the "What needs it" table.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 216 tests pass (one test now expects the forget in the same run). In headless Chrome (mock mode): one click on Next opens an uncached GitHub URL (before: stayed on the start page); a refused typed token shows "GitHub refused the token"; a refused saved token is shown as forgotten and is gone from local storage; Remember still saves the token on Next.
## 2026-12-20 — Documentation placeholders are not hidden `bug fix`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `fix/redact-placeholders` · **Related:** DECISIONS.md 2026-12-20 (Documentation placeholders are not hidden)

1. 「Hid 2 secret-looking value(s) in README.md… 這個代表什麼？」→ AI ran safety.redact on our README: the two hits were `OPENAI_API_KEY=your-openai-api-key` and `ANTHROPIC_API_KEY=your-anthropic-api-key`, placeholders, not secrets. It suggested leaving it until after the demo, because the change alters what is sent to the model and needs prompt suite runs.
2. 「先開 PR」→ placeholder words are left by the `NAME=value` rule; a draft PR until the prompt suite has run.

**Kept / changed:** the AI's first rule also let `examplesecret99` through (a test caught it); placeholders are now whole words joined by `-`/`_`, without digits.
**Checked:** 225 tests pass (13 new cases: 9 placeholders left, 4 real-looking values still hidden). Our README now hides 0 values. Prompt suite (claude-haiku-5-5), two runs each: before 20, 17 passed (replay recall 0.65, 0.61; precision 0.79, 0.76); after 18, 19 (0.61, 0.67; 0.72, 0.76): within run-to-run noise. In the eval repository only `deployment.md` is redacted differently. Results: `evals/results/redact-*`.
## 2026-12-20 — PR #46 review: write only on Save and Claim, Windows fixes `fix`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/plan-branch-sync` (PR #46, review by bbbguji) · **Related:** DECISIONS.md 2026-12-20 (opening a repository never writes to it)

1. 「help me check PR#46 comment」→ AI checked the four points against the code; all four held. Asked whether opening the page should keep writing to the repository.
2. 「write only on Save and Claim, fix all four」→ `git()` sends and reads bytes; `ls-remote` with `-c credential.helper=`; the page syncs with write=False; `plan_sync.sync_edit()` and `then()` let Save to plan and Claim commit the sync with their own edit; a Claim always commits, with its new claim, so the section and files reach PLAN.md.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 241 tests pass (6 new: git input is bytes and the local plan is named `PLAN.md` exactly; a save commits the sync in the same commit; the page syncs in memory only; opening a GitHub repository with a token writes nothing; no warning without a token; a claim saves the sync and its section with files). The UI tests and the bytes test fail on the old code. `ls-remote` with no credential helper still lists a public repository's branches. Not run on Windows.

## 2026-12-20 — Timeline as the only view `refactor`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/timeline-only` · **Related:** DECISIONS.md 2026-12-20 (the Timeline is the only view)

1. 「I want to check that is Timeline already combine all the function that Plan and Analyze have? if so, delete Plan/Analyze tab, and also the tab on header since there's only Timeline」→ AI compared the views and listed what only Plan/Analyze had: After, when each file can start, tasks for other people (several at once, custom branch), model choice, Also me, the git graph.
2. 「這三個是我覺得比較需要留下來的，可以詳細解釋一下嗎？」(After, when to start, tasks for others) → AI explained each and proposed an order: Branch, then Owner and After in Save to plan, then "When you can start" as rule text, then move the model choice and Also me and delete the views.
3. 「好，照這個順序開始」→ implemented in that order; planning_page, team_diagram, model_picker and the git-graph code removed.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 214 tests pass (new: Save to plan writes Branch and After; my task says when it can start and starts then; Claim saves After; a saved task's Branch starts it in the merge notification; model choice and Also me in their new places). Not checked: the page in a real browser.

---

## 2026-12-20 — Claim dialog laid out like A5 `ui`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/timeline-only` · **Related:** DECISIONS.md 2026-12-20 (the Claim dialog picks files from a folder tree)

1. 「use A5 as ref to change the layout of claim issue. I hope there's tab/recommendation for the searching file part」→ AI rebuilt the dialog in two columns after `UI_ref/A5`, with a folder tree of checkboxes, suggested files (worth checking, importers, same folder) and a searchable Add a file box.
2. 「use A5_1 as edit file list ref」→ the checklist became one function used by both dialogs; Edit file list got a Why popover per file, Reset to the original guess and Save N files; the old affected-files table was removed.
3. 「the layout of claim issue didn't follow the UI_ref, check it and modify it」→ AI opened the dialog in headless Chrome and compared it with A5: the page CSS (`st.html(layout.CSS)` and `set_page_config`) had been deleted by mistake with the old table in step 2, so nothing was styled; restored, with a test. Then A5's header (small label, cyan #N), column divider, ruled checklist rows with a folder band, plain monospace paths, wrapping suggestions and a right-aligned footer.
4. 「the claim issue dialog still don't follow the layout in UI_ref fix it」→ rules from edge to edge of the dialog, columns about 2:1, folders collapse, suggestions moved into the Add a file search (first, marked), the comment preview in short as in A5. (The user had been running the main folder, which is on another branch.)

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 218 tests pass (4 new: grouping, suggestions, typed paths, and the Claim dialog: uncheck, add a suggestion and a searched file, folder box, only checked files posted; the Edit file list test now unchecks and searches files; the page CSS is on every page). Checked in headless Chrome against A5 and A5_1 (mock mode, real repository, nothing posted). Not checked: the look in a real browser next to A5.

---

## 2026-12-20 — Remove "Also me" `refactor`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/timeline-only` · **Related:** DECISIONS.md 2026-12-20 ("Also me" is removed)

1. 「delete the "Also me" function」→ AI removed the toolbar popover, its picker and the email list from app.py, `identity.suggestions()` / `describe()` and their tests, and the README text; kept `identity.is_me()` (login and noreply) and the CLI's `--exclude-email`.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 213 tests pass (6 Also me tests removed).

---

## 2026-12-20 — Hover cards, details panel, Save to plan suggestions `ui`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/timeline-only` · **Related:** DECISIONS.md 2026-12-20 (hover card and details panel; Save to plan suggests a title and description)

1. 「help me change the UI just for clicking/hover issue, use UI_ref: D1-D3, H1-H2」→ AI added `impactmap/details.py` (one set of facts for both), a floating hover card in `timeline_board.js` in place of the plain tooltip, and the Details dialog as a panel on the right; Predict files for an assigned issue with no files. Checked against the refs in headless Chrome on the RightWay repository.
2. 「跳出來的 dialog (claim issue/edit file list)都應該要在畫面中垂直置中」→ every dialog centered with auto margins (a taller one still starts at the top and scrolls).
3. 「save to plan 應該要給一個 processing 後 suggest 的 title 並且把原本的敘述整理成 description」, dates should be picked, remove the "no end date yet" note, After should start with the tasks that conflict, does After notify? → `task_text.py` (new prompt, rules fallback), description as `> ` lines in PLAN.md, a date range, After from tasks sharing my files. Answer: yes, the merge comment @-mentions a task's owner when a task in its After merges, if that task has a Branch, the PR is merged with a merge commit and the repository has the notify workflow.
4. 「Owner (GitHub login) 改成 author 應該要讓人可以選擇的 會有目前 user 的 recommendation」→ an Author selectbox, me first.
5. A KeyError in the Claim dialog's folder checkbox → its callback no longer reads its own key (not reproduced; likely a rerun in between cleared it).
6. 「這邊的圖例可以刪掉不用顯示」→ the legend of card kinds removed.
7. 「幫我 rebase, commit push」→ rebased onto main (#46, #47, #48): Claim and Save to plan keep #46's single commit with the sync; this branch's Claim layout and After kept.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 250 tests pass (new: `test_details.py`, `test_task_text.py`, a folder unchecks all, Save to plan's description and author). Browser (mock mode, nothing posted): hover, panel, D3 Predict files, centered dialogs, Claim folders after the rebase. Not checked: the title/description prompt with a real model.

---

## 2026-12-20 — PR #49 review fixes `fix`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `feat/timeline-only` · **Related:** PR #49 review by bbbguji

1. 「help me read the PR comment of #49 and fix it」→ AI restored the five `predictor.predict()` tests deleted with the old views (`test_bad_claude_output_falls_back`, `test_claude_off_topic`, `test_mock_does_not_call_provider`, `test_missing_key_fallback`, `test_openai_request_uses_selected_model`; only the model-picker UI test stays removed), took `impactmap/planning_page.py` out of T1 and T2 in PLAN.md, said in DECISIONS that the Also me popover was removed later that day, and fixed the spacing of `MERGE_PR_RE`.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** 257 tests pass.

---

## 2026-12-23 — PR template: "Not tested, and why" `summary`

**Who:** kiki0518 · **Tool / model:** Claude Code, Claude Opus 5.5 · branch `docs/pr-template-not-tested` · **Related:** issue #29 (suggested by vv-chang in the review of #16)

1. 「剩下的 issue 能把他解掉嗎? #29：開一個 docs PR 改掉；#18：以「#27 已完成，剩下的情況列為已知限制」結案」→ AI added a `Not tested, and why:` line under "How I checked it" in `.github/PULL_REQUEST_TEMPLATE.md` and named it in `draft.md` next to the other required checks; closed #18 with a comment.

**Kept / changed:** _(author: fill in after reading every changed line)_
**Checked:** docs only, no tests run.

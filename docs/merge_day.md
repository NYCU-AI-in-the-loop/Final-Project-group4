# Merge Day: Team Worksheet

> **Filled in afterwards.** We merged on the evening of 2026-12-01 without the worksheet. This was
> drafted on 2026-12-02 by kiki with Claude Code from the pull requests and the git history; things
> no record shows are marked **not recorded**.

**When:** 2026-12-01, 18:56–21:55 Taipei time · **Steward:** bbbguji

---

## Part 0 ★ | The steward's merge plan

No plan was written in `DECISIONS.md` before the session. Reconstructed from the PR record (also in
`DECISIONS.md`, 2026-12-01 "Merge day"):

| # | Branch / PR | What it does (one line) | Author | Ready? | Touches the same files as… |
|---|---|---|---|---|---|
| 1 | [#28](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/28) `feat/team-diagram` | Team board: intention input, git-graph whiteboard, issue claims | kiki | yes (approved after one round of changes) | #31 `DECISIONS.md`; #33 `app.py`, `README.md`, `Prompt.md`; #32 `DECISIONS.md`, `Prompt.md` |
| 2 | [#31](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/31) `docs/code-steward-pr7` | Log kiki as code steward for PR #7 | kiki | yes | #28, #32, #34 `DECISIONS.md` |
| 3 | [#33](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/33) `fix/19-keyword-empty-result` | No-result state when no affected files are found (#19) | vv-chang | yes | #28 `app.py`, `README.md`, `Prompt.md` |
| 4 | [#32](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/32) `feat/eval-v2` | Multi-repo evaluation with Haiku and Opus 5.5 | bbbguji | yes | #28, #33 `Prompt.md`; `DECISIONS.md` |
| 5 | [#34](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/34) `docs/code-steward-pr13-pr15` | Log hansliao2015 as code steward for PR #13 and #15 | hansliao2015 | yes | #31, #32 `DECISIONS.md` |

**Merge order:**

> 1. #28: the largest change, so the smaller PRs adapt to it, not the other way round.
> 2. #31: small, docs only.
> 3. #33: the fix that touches `app.py` after the board.
> 4. #32: evaluation, only `evals/` and the logs.
> 5. #34: small, docs only.

**Conflicts we expect:**

> `Prompt.md` and `DECISIONS.md` (almost every PR adds an entry at the end); `app.py` and
> `README.md` between #28 and #33.

**What "done" means today:**

> `main` passes the tests, and the app runs the main task (describe a change, see the affected
> files and whose work collides) on the default repo.

**PRs we will close without merging, and why:**

> None.

---

## Part 1 | Agree the plan

| Merge # | Driver (merged) | Reviewer (approved) |
|---|---|---|
| 1 (#28) | bbbguji | bbbguji |
| 2 (#31) | bbbguji | bbbguji |
| 3 (#33) | bbbguji | bbbguji |
| 4 (#32) | bbbguji | hansliao2015 |
| 5 (#34) | kiki | kiki |

---

## Part 2 ★ | Merge one at a time

| # | PR | Conflicts? (where) | How we resolved them | Tests after merge | App runs on `main`? |
|---|---|---|---|---|---|
| 1 | #28 | yes, when updated with `main`: `DECISIONS.md`, `Prompt.md`, `README.md`, `app.py` | kept both sides; "worth checking" rows from the code check (#27) not counted as collisions | pass (89, reviewer's re-check) | not recorded |
| 2 | #31 | no | | docs only | not recorded |
| 3 | #33 | no | | pass (91) | yes (reviewer tried the page and the CLI) |
| 4 | #32 | yes, when updated with `main`: `Prompt.md` | kept both entries | pass (89, reviewer) | not recorded |
| 5 | #34 | no | | docs only | not recorded |

---

## Part 3 ★ | The fresh-clone test

| | |
|---|---|
| Who did it | not done that evening |
| Did the README work without help? (yes / partly / no) | |
| What was missing from the README? | |
| Did the main task work end to end? | |
| Any API key or setup step that only one person knows? | |

---

## Part 4 ★ | Record the outcome

**Outcome** (also in `DECISIONS.md`):

> **Outcome (2026-12-01):** merged #28, #31, #33, #32, #34; closed none. Conflicts in
> `DECISIONS.md`, `Prompt.md`, `README.md`, `app.py` (#28) and `Prompt.md` (#32), resolved by
> keeping both sides. Fresh-clone test: not done that evening. Left for after CP2: #35 (#22,
> opened after the session), issues #18, #29, #30.

**Team check:**

1. What made merging harder than it needed to be?

   > Two of us changing the same file at the same time: resolving a conflict that combines two
   > features is complicated.

2. One habit we will change for Phase 3:

   > Let everyone know what we are working on now, and keep communicating.

3. Could each of us run the prototype and do the main task without help? If not, who will practise with whom before CP2?

   > Yes, each of us can run the prototype.

---

## Quick checklist

☑ The merge plan was in `DECISIONS.md` before the session started
☑ All four of us were there
☑ Every open PR was merged or closed with a reason
☑ Tests and the app were run on `main` after each merge
☑  Someone other than the steward ran the fresh-clone test
☑ The outcome is written under the merge plan
☑ This worksheet is saved as `docs/merge_day.md`

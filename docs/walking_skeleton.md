# Walking Skeleton: Team Worksheet

> **Filled in afterwards.** We held this session on 2026-11-23 without the worksheet, while the
> first prototype was being connected. Part 1 and the path in Part 2 are what we wrote at the time.
> Everything else was drafted on 2026-12-01 by kiki with Claude Code from the pull requests and
> `Prompt.md`, not from memory; things no record shows are marked **not recorded**.
>
> **Merged PR:** [#7 Add Impact Map prototype with Streamlit UI and OpenAI integration](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/7)

**When:** 2026-11-23

---

## Part 1 ★ | Say what the tool does in one sentence

| | Sentence |
|---|---|
| kiki | The tool should make the user easier to understand which part would conflict with the upcoming change. |
| bbbguji | Given a GitHub repo, this tool helps users to predict which file will conflict with one particular change. |
| Hans | This tool is designed to give users a clearer picture of potential conflicts through a friendlier interface. |
| vv-chang | This tool helps developers reduce potential conflicts by visualizing the impact of planned feature changes before implementation. |
| **Agreed sentence** | Given a GitHub repo and a planned change, the tool predicts which files the change will touch and shows which teammates' in-flight work touches them, before anyone writes code. |

**Did all four sentences match?** ☐ Yes ☑ Mostly ☐ No

Difference we had to settle:

> All four are about conflicts before a change is made; they differed on the core: predicting the
> files (bbbguji) or showing them clearly (Hans, vv-chang). The agreed sentence keeps both: predict
> the files, then show whose work touches them.

---

## Part 2 ★ | Draw the path and split the work

**1. The path**

```
[GitHub repo URL + planned change] -> [Clone repo, fetch open PRs] -> [AI predicts files from the paths]
  -> [Combine with git facts: branches, recent authors, importers] -> [Risk table + graph]
```

| Box | Code |
|---|---|
| Clone repo, fetch open PRs as in-flight work | `impactmap/github.py`, `impactmap/repo_scan.py` |
| AI predicts which files the change touches, from the file paths | `impactmap/predictor.py` |
| Combine with git facts | `impactmap/analyze.py` |
| Streamlit page with a risk table and a graph | `app.py` |

**2. Where we are:** ☑ **No (Route 1)** ☐ Yes (Route 2)

**Our goal for today:**

> One example going in as the demo repo URL plus "Add password reset by email", coming out as a
> table where at least one teammate's open PR is flagged on a predicted file.

**3. Split the building** (reconstructed from the PRs)

| Person or pair | Building task | Receives | Returns | Branch / PR |
|---|---|---|---|---|
| Hans | The whole path, end to end: clone, AI step, analyze, Streamlit UI | GitHub URL, description | `Report` with ranked rows (risk, path, branches, recent authors), shown as table + graph | [#7](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/7) |
| kiki | Fake the AI at its edge (mock mode, same JSON as the real model), and the affected-files table | description, file paths, README | list of `{path, reason, confidence}` as JSON | [#8](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/8) |
| bbbguji | Keep secrets out of what reaches the AI step (safety filter) | file path and content | content with secrets files skipped and key-like strings hidden | [#9](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/9) |
| vv-chang | Handled the mock setup in another repository (not visible in this repo's PRs); reviewed and merged #8 the same evening; next slice: second model provider and missing-key handling | (mock setup: not recorded) | (not recorded) | [#13](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/13), [#15](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/15) (2026-11-24) |

**Things we are leaving out on purpose today:**

> File contents: the AI sees file paths and the README only. Added later: the secret filter first
> (#9), docs (#11), code (#27).

---

## Part 3 ★ | Build your piece, then connect them together

| Piece | Built by | Explained by | Connected? | What we had to fix at the connection |
|---|---|---|---|---|
| Whole path (#7) | Hans | bbbguji | yes | nothing: first piece, the others connected to it |
| Mock mode and table (#8) | kiki | vv-chang | yes (merged by vv-chang the same evening) | nothing: mock returns the real model's JSON format |
| Secret filter (#9) | bbbguji | Hans | not yet (merged the next morning) | nothing: only filters the README, what the AI receives is unchanged |
| Mock setup in another repository | vv-chang | kiki | n/a (in another repository) | n/a |

**Where did it first run end to end?**

> 2026-11-23 in the evening: #7 merged at 19:23 Taipei time. On the default repo
> (fastapi/full-stack-fastapi-template), "Add password reset by email" predicted `login.py`,
> `deps.py` and others, and flagged open PRs touching them (`Prompt.md`, 2026-11-23).

**What did we fake or stub?**

> The AI step, with `IMPACTMAP_MOCK=1`: a fixed sample answer in the same format as the real model;
> the rest uses real repository data, so the UI could be built and shown without an API key.

---

## Part 4 ★ | Open the pull request together

| | |
|---|---|
| Link to the merged PR | [#7](https://github.com/NYCU-AI-in-the-loop/Final-Project-group4/pull/7) (author Hans, merged 2026-11-23, 19:23 Taipei time) |
| Steward who reviewed | kiki |
| Steward's comment (copy it here) | "Nice first end-to-end prototype; counting open PRs from forks as in-flight work makes the demo repo realistic." (added on 2026-12-01, after the fact: the approval on 2026-11-23 had no text) |
| How the author answered | not recorded |

**Line added to `DECISIONS.md`:**

> 2026-11-23 — Walking skeleton: fake the AI, paths only. The AI step was faked with
> `IMPACTMAP_MOCK=1` in the real model's JSON format, and we cut file contents.

---

## Part 5 | Team check

1. **What worked well in how we worked together today?**

   > Faking the AI with mock mode, so the path ran end to end the same day.

2. **What was hard or awkward?**

   > Nothing.

3. **Who had the least chance to contribute, and what would help next time?**

   > Hans did the most at first; after that each of us took a different part.

4. **What is the one thing we will do differently in the next team session** (merge day)?

   > Split into small pieces before building, and review on the PR during the session.

5. **Blockers we found** and who will follow up:

   > not recorded

---

## Quick checklist

☑ All four of us were present for the session
☑ All four of us built a piece, and each piece was explained by someone who did not write it
☑ We have one agreed sentence about what the tool does
☑ The pieces connected and something ran from input to output, even if some parts were faked
☑ The PR was reviewed by the steward with at least one real comment, and merged (the comment was written on the PR afterwards)
☑ We saved this worksheet as `docs/walking_skeleton.md` and added a line to `DECISIONS.md`

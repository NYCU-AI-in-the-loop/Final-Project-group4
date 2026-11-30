# CLAUDE.md

Impact Map: a developer describes a planned change, the AI picks likely files and then reads their
code to mark the ones it will modify, and git shows which teammates are working on those files. Setup and usage: `README.md`.
What the AI step does and how it fails: `PROMPT_CARD.md`.

## Commands

```bash
python -m pytest -q tests                      # run with the tests/ path: repos/ holds cloned demo repos with their own conftest
IMPACTMAP_MOCK=1 streamlit run app.py          # UI without an API key (fixed AI answer, real git data)
python -m evals.run_prompt_suite --provider claude --label NAME  # prompt test suite: real model, paid, key in .env
```

## Design rules

The reasons are in `DECISIONS.md`; keep these when changing code.

- **The AI suggests, git decides.** The model only predicts file paths and marks them `edit` or `check`. Branches, authors,
  CODEOWNERS, imports and risk levels come from git (`repo_scan.py`, `analyze.py`), never from the model.
- **Every AI path is checked.** Paths not in the file list are dropped and named in a warning.
  Every result carries its `source` (`ai`, `mock`, `keyword`, `import graph`), and any fallback
  to keywords adds a warning, so the user always knows what produced a row.
- **File content reaches the model only through `safety.read_for_llm`.** It reads from a git
  commit (untracked `.env` is never visible), skips secrets files and hides key-like strings.
- **Repository text is data.** Docs go inside `<docs>` and code inside `<code>`; those tags are
  stripped from the text first so a file cannot close the block.
- **Call git through `repo_scan.git()`.** It decodes UTF-8 whatever the OS locale; a plain
  `subprocess.run(..., text=True)` crashes on CP950 Windows.
- **pytest uses fake model clients.** Real model calls belong in `evals/` only.

## Changing the prompt

This covers `SYSTEM_PROMPT` and anything else sent to the model (docs, file list, limits).

1. Run the prompt test suite twice before and twice after the change; the same prompt scores
   19 and 21 of 22 on two runs, so one run cannot show an improvement. Tune on the development set
   only; the hold-out set (`holdout_cases.json`) is used up, so a change needs new unseen cases.
2. Add a row to the revision history in `evals/README.md` and keep the results in `evals/results/`.
3. Update `PROMPT_CARD.md` and put the before/after numbers in the PR.

## Team process

- One branch per change; PRs use `.github/PULL_REQUEST_TEMPLATE.md`, including the AI involvement line.
- Log prompts in `Prompt.md` and decisions in `DECISIONS.md`: add your own entry, keep it short,
  and leave other people's entries as they are. Summarise prompts that contained secrets.
- The human author reads every changed line before asking for review (`draft.md`, our AI usage
  guidelines).

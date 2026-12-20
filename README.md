# Final-Project-group4

## Impact Map (Group 4 prototype)

Before you start, see who is touching the same code. Say what you want to do in one box, either
a change (**"Add password reset by email"**) or an issue (**"I'm working on #12"**), and press
Analyze. The **Who is working on what** board (a git graph with one card per teammate's unmerged
branch, open PR, or claimed issue) then marks what collides with you:

- **red**: work that edits the same files as you; **amber**: work that edits files that *import*
  yours (no merge conflict, but your change may break it); everything else is dimmed.
- Below the board, each collision is listed with whom to talk to, followed by your files.

For "#12", the files come from its branch or claim comment if it has one (no AI call); otherwise
the AI predicts them from the issue. If someone else already has #12 (branch, PR, claim or
assignment), their card is shown in red as "#12 is already taken by X". The AI picks likely files from the file list, then reads their
code and keeps as "predicted" the ones the change will modify; the rest are listed as "worth
checking" and do not count as collisions. If #12 is not claimed yet, **Claim #12** lets you edit the file
list, see overlaps, and read the exact comment before it is posted to the issue (and you are
assigned); other people's Impact Map then show it as a planned card. On your own claim,
**Update claim #12** edits that comment instead of posting another. A free-text change is a
private card that only you see until **Save to plan** adds it to `PLAN.md` as a new task (`T7`), with
your files and days. With nothing entered, the board just shows who works where.

The board is a canvas: drag to move, scroll or use the zoom control, ⛶ for full screen. Cards show
only the branch name and issue number; hover for title, author, files and collisions, click for
details, double-click to open on GitHub.

Branches are linked to issues by the PR's `Closes #N` / `Fixes #N`, otherwise by the branch name
(`issue-30`, `30-add-export`).

### The plan branch and the timeline's dates

`PLAN.md` lives on its own branch, `impactmap/plan`, which holds only that file, so every change to
the plan is a commit there (`git log impactmap/plan`). The first time someone saves to the plan, the
branch is made from the base branch's `PLAN.md`. The Timeline, the Plan view and the merge notification
all read it from there.

Each time the app reads the open issues (when the repository opens, then on every fetch), it brings
`PLAN.md` in step with GitHub, in memory only: opening a repository never writes to it. The sync is
committed together with the next **Save to plan** or **Claim**, in one commit (`Sync PLAN.md: add
#12, close #9, add T7`):

- an assigned or claimed issue gets a section `## #12 — <title>`, starting on its claim's day (else
  today) and ending on its milestone's due date (else no End: the bar lasts 4 days);
- a `#12` section's title and Owner follow GitHub; its Start and End are only changed by people;
- a closed issue gets `**Closed:** <day>`, removed again if it is reopened;
- a task people wrote that names `**Issue:** #12` only gets the Closed line.

A bar on the timeline ends on its issue's closed day (an open branch whose issue is closed), else
on its End in `PLAN.md`, else 4 days after it started; a passed End is said on the bar. Tasks in
`PLAN.md` that nobody has started are drawn as "Planned task" bars, so a task one person adds
shows up for everyone: every open page checks GitHub's branches every 5 seconds (`git ls-remote`,
which costs no API request and needs no token for a public repository) and fetches when one moved.

After **Add Task**, drag either end of your own bar to change its days (whole days, from today).
They stay in your browser until **Claim #12** saves them as #12's Start and End in `PLAN.md`, or
**Save to plan** saves a free-text task with them (without dragging, it gets no End). New tasks on the
Plan view are saved straight to the plan branch.

Writing needs a token with **Contents: Read and write** (see below). Without one, or with
`IMPACTMAP_PLAN_WRITE=0`, nothing is committed and the page shows the synced plan anyway; only a
Save to plan or Claim that could not be saved says so. A local path commits to its local `impactmap/plan` branch
(without checking it out) only when you save tasks (Save to plan, or the Plan view).

Your own work is left out of the warnings. Your GitHub login is the GitHub token's account (no token:
no login, so nothing is hidden by login). Git commits record a name and an email, not a GitHub
login, so only exact matches are hidden automatically: commits whose author name is your login, or
that use your GitHub noreply email (`login@users.noreply.github.com` or `123+login@…`). Pick your
other commit emails under **Also me** at the top of the results (likely ones are marked "maybe you",
never pre-selected), or type one in and press Enter. The table and the board update without a new
AI call. A line above the list says what is hidden right now. The base branch is `IMPACTMAP_BASE`
or the repository's default branch; recent authors are those of the last 90 days.

### Setup and run

```bash
uv venv && source .venv/bin/activate && uv pip install -r requirements.txt
# Edit the existing .env; for a new checkout only: cp .env.example .env
streamlit run app.py              # UI
python -m impactmap.cli "Add password reset by email" [--repo URL_or_path] [--me login] [--exclude-email EMAIL]   # CLI
python -m pytest -q tests         # tests
python -m evals.run_prompt_suite --label my-run   # prompt test suite (real model, see evals/README.md)
```

Default repo: https://github.com/fastapi/full-stack-fastapi-template (Python backend + TS frontend,
many open PRs from different authors). A GitHub URL is cloned into `repos/` and each **open PR**
is fetched as `pr/<number>` and treated as a teammate's in-flight work; open issues and their
claim comments are read from the GitHub API too (see [GitHub token](#github-token)). For a local
path, run `git fetch` there first so teammates' branches are visible (no issues are shown then).
The UI requires at least one configured model API key for non-mock analysis. The CLI
retains keyword fallback when its selected provider has no key; API failures also fall
back to clearly labeled keyword matching.
Keyword matching only compares words of the description (3+ letters) with file paths: it reads no
docs or code, so a change such as "Add password reset by email" can match no file at all. When
no file is found, the UI and CLI say so and list next steps (reword with words from file or
folder names, add an API key, check the repository) instead of showing an empty impact map.
Run with `IMPACTMAP_MOCK=1` (e.g. `IMPACTMAP_MOCK=1 streamlit run app.py`, or put it in `.env`) to see
the results page without an API key: the AI step returns a fixed sample, everything else uses real repository data.

### Merge notifications

When a pull request is merged, a GitHub Action (`.github/workflows/notify-on-merge.yml`) comments
on it and @-mentions the owners of `PLAN.md` tasks that were waiting for it: tasks that change the
same files, or that list it under **After**. Each line says which files can start now and which
still wait for someone else. Who waited comes from `PLAN.md` and git, the same steps the Plan view
shows, never from the AI. Nothing is posted when nobody waited; a re-run does not post twice. The
Action uses the token GitHub gives it, so nothing goes in `.env`. Pull requests from forks get a
read-only token and are not commented on.

A task's branch is its **Branch** line in `PLAN.md`. A task from **Claim #12** or **Save to plan** has
none; it gets #12's branch instead: one named like `12-add-export` or `issue-12`, or a pull request
that says `Closes #12`. A claim's files are written to its `#12` section as **Files**, so a teammate
who plans the same files is told when it merges. Open pages also show a toast ("alice merged #12 …")
within about 5 seconds (the merge moves the base branch). Only merge commits are recognised: a
squash or rebase merge is not seen as a merge.

Preview the comment locally without posting it (the event file needs `number`, `merged`,
`base.ref` and `head.ref` of the pull request):

```bash
python demo/act.py merge T2
python -m impactmap.notify --repo repos/bookshop --event event.json --dry-run
```

### Risk levels

- high: a predicted file is changed in someone else's unmerged branch
- medium: predicted file recently edited by others / listed in CODEOWNERS, or an importing file is in someone's branch
- low: otherwise

### Code

- `impactmap/repo_scan.py`: git facts: files, recent authors, CODEOWNERS, unmerged branches, import graph (Python, JS/TS)
- `impactmap/predictor.py`: AI step (OpenAI / Claude, JSON output): pick files from paths, then a code check; keyword fallback, input checks
- `impactmap/analyze.py`: combines both into a ranked report
- `impactmap/github.py`: clone a GitHub URL and fetch open PR heads; read issues and claim comments,
  link branches to issues, post/update a claim comment
- `impactmap/claims.py`: claim comment format (`<!-- impactmap:v1 {...} -->`), build and parse
- `impactmap/diagram.py`: cards (who works on what) and their positions on the git graph
- `impactmap/team_diagram.py` / `team_diagram.js`: draws the diagram with Cytoscape.js (loaded from jsDelivr)
- `impactmap/context.py`: repo docs for the AI (README/AGENTS.md/CLAUDE.md... at the root and one level down, cleaned and size-capped)
- `impactmap/safety.py`: keeps secrets out of what is sent to the AI (skips `.env`/key files, hides key-like strings)
- `impactmap/model_picker.py` / `model_picker.js`: model dropdown with individually disabled options
- `impactmap/notify.py` and `.github/workflows/notify-on-merge.yml`: the merge comment for teammates who waited
- `app.py` Streamlit UI, `impactmap/cli.py` CLI
- `PROMPT_CARD.md`: what the AI step does, how it is prompted, how it fails; `CLAUDE.md`: rules for AI coding agents in this repo


### OpenAI / Claude selection

Edit `.env` at the project root (beside `app.py`). Preserve any existing keys:

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-6-luna
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=claude-haiku-5-5
IMPACTMAP_MOCK=0
IMPACTMAP_GITHUB_ONLY=0
IMPACTMAP_PLAN_WRITE=1
GITHUB_TOKEN=
```

Set `IMPACTMAP_GITHUB_ONLY=1` when the app runs on a shared server (e.g. Streamlit Cloud secrets).
The start page then opens GitHub URLs only, never a folder on the server, which would skip GitHub's
access check, and `GITHUB_TOKEN` is ignored: every visitor would act as its owner. Visitors type
their own token on the start page. Leave it at `0` on your own machine to open local clones.

Create OpenAI keys at https://platform.openai.com/api-keys and Claude keys in
https://platform.claude.com/ under API Keys. The provider you use needs API access/credits.
Fill both keys to switch between providers, or only the key for the provider you use.
Never commit `.env` (already gitignored).

### GitHub token

`GITHUB_TOKEN` in `.env` lets the app call the GitHub API as you. What needs it:

| Feature | Without a token | With a token |
|---|---|---|
| Read open PRs, issues and claim comments of a **public** repo | Works, but only 60 requests per hour; each issue with comments costs one request, so you hit the limit quickly | 5,000 requests per hour |
| Read a **private** repo (e.g. our team repo if it is private) | Not possible | Works |
| Plan view fetches from GitHub again while it is open | When a branch on GitHub moves, else every 5 minutes; each fetch costs several requests, so several tabs or using the Analysis view at the same time can hit the limit | When a branch moves, else every minute |
| Know which work is yours (left out of the warnings) | Only through emails picked under **Also me** | The token's login |
| **Claim #12** (post the claim comment, assign yourself) | Not possible | Needs "Issues: Read and write" |
| Commit `PLAN.md` to the `impactmap/plan` branch (sync with issues, saved tasks and dates) | Not possible: the synced plan is shown, not saved | Needs "Contents: Read and write" |
| See a teammate's new task, branch or merge within about 5 seconds | Works for a public repo (`git ls-remote` is not an API request) | Also for a private repo |

A token typed on the start page is used for that browser session only. Tick **Remember this token
in this browser** to keep it in the browser's local storage (`impactmap.github_token`) for the next
visit: the start page then says "Using the token saved in this browser". Untick it and press Next to
forget it; a saved token GitHub no longer accepts is forgotten by itself. The server never stores
it. Anything else running on the page could read local storage, so do not tick it on a shared
computer, and prefer a fine-grained token with an expiry.

To create one: GitHub → Settings → Developer settings → Personal access tokens →
**Fine-grained tokens** → Generate new token. Pick the repository's owner (an organization may have
to approve it), "Only select repositories" with the repo you use, and these repository permissions:
**Issues: Read and write**, **Contents: Read and write** (to commit `PLAN.md` on the plan branch),
**Pull requests: Read-only** (Metadata: Read-only is added automatically). Set an expiry, copy the `github_pat_...` value into `.env`, and restart Streamlit.
Revoke it on the same page if it leaks.

The token is only for the API. Cloning a private repo uses your normal git credentials (SSH key or
HTTPS credential helper), which the app does not manage.

The UI requires Streamlit 1.67 or newer, including its v2 custom-component API for
the model dropdown. Install dependencies with `uv pip install -r requirements.txt`, then restart
`streamlit run app.py` after editing `.env`. Existing shell environment variables take
precedence over `.env`; update/unset those if settings appear unchanged.

Select **Model** next to **Analyze**. Selection alone makes no API request. Analyze
uses that selection, and results retain the provider/model that produced them.
`AI_PROVIDER` sets the preferred initial selection. If that provider has no key, the UI
initially selects the other configured provider. Invalid or blank `AI_PROVIDER` values
show a warning and default to OpenAI, subject to the same key-availability check.
The selected provider's model environment variable overrides its default.

Only one API key is required. Missing, empty, and whitespace-only values count as unset;
keys can come from `.env` or the shell environment. The UI behaves as follows:

| Configured keys | Model dropdown | Analyze |
| --- | --- | --- |
| OpenAI only | OpenAI selected; `Claude (Missing API key)` disabled | Enabled |
| Claude only | Claude selected; `OpenAI (Missing API key)` disabled | Enabled |
| Both | Both selectable | Enabled |
| Neither | Both options disabled; `Missing API key` placeholder | Disabled |

When neither key is configured, a warning explains how to set either key in `.env`,
even if loading the repository fails. With one key configured, only the unavailable
option carries the missing-key notice. A configured key means a nonblank value; this
check does not verify API credentials or credits. A server-side check also prevents
analysis if the selected provider's key is missing at submission time.

CLI options override environment settings:

```bash
python -m impactmap.cli "Add password reset" --provider claude
python -m impactmap.cli "Add password reset" --provider openai --model gpt-6-luna
```

`IMPACTMAP_MOCK=1` disables the model selector and uses fixed sample predictions;
it keeps Analyze enabled even without keys, hides missing-key notices, and makes no model API calls. Set it to `0` for real AI. Git/PR conflict analysis,
CODEOWNERS, recent editors, dependencies, tables and graphs work with either provider.

Each analysis makes two model calls. The first picks up to 15 files from the paths and docs.
The second (code check) sends the code of those files, at most 8,000 characters each and 50,000 in
total, after `impactmap/safety.py` has skipped secrets files and hidden key-like strings; the AI
marks each file as one the change will modify or one worth checking. If the second call fails, the
first answer is kept with a warning.

Requests have a 60,000-character input ceiling, 4,096 output-token limit, 45-second
SDK timeout and at most one SDK retry. Claude uses low adaptive reasoning; the default
OpenAI model uses no reasoning. Truncated/invalid responses and API failures fall back
to clearly labeled keyword matching, never to another provider or more expensive model.
Model availability depends on your account. Automated tests use simulated API responses and do not incur API charges.

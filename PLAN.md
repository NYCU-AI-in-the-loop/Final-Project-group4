# Plan

The code tasks in this repository, from the CP3 work split. The Plan view of Impact Map draws its
timeline from this file on the base branch; status (in progress, done) comes from git, so it is
never written here. Only tasks that change this repository's code belong here: the poster and the
demo project are tracked elsewhere.

One section per task. Owner (a GitHub login), Start and End are required; Branch, After, Files and
Issue are optional. Other lines in a section are notes and are ignored. Not scheduled yet:
deployment, security check.

## T1 — 專案任務建立：timeline 與新增任務
**Owner:** hansliao2015
**Start:** 2026-12-13
**End:** 2026-12-15
**Branch:** feat/planning-page
**Files:** `impactmap/plan.py`, `impactmap/planning_page.py`, `app.py`

## T2 — 分析完後建立通知與未來專案
**Owner:** kiki0518
**Start:** 2026-12-13
**End:** 2026-12-17
**Files:** `app.py`, `impactmap/planning_page.py`, `impactmap/notify.py`, `.github/workflows/notify-on-merge.yml`

Two branches: `feat/plan-from-analysis` (Plan this task button), then `feat/merge-notifications`.

## #18 — Main task runs end to end: Read key file contents when loading a repo
**Owner:** kiki0518
**Start:** 2026-12-20

## #29 — PR template: add a "Not tested, and why" line
**Owner:** kiki0518
**Start:** 2026-12-20

## #30 — Move the "excluded from warnings" note on the login field into a tooltip
**Owner:** kiki0518
**Start:** 2026-12-20

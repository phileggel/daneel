---
name: run-entry
description: Runs one task end to end under the loop, to its merge on green. The task is the first ready Queued item of the Project (no argument), an issue the owner names (#123), or a plain request typed in chat.
argument-hint: "[#123 | a request]"
allowed-tools:
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/merge.py *)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/merge.py)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/watch-pr.py *)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/watch-pr.py)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/grades.py *)
  - Bash(git status --short)
  - Bash(git branch --show-current)
  - Bash(git pull --ff-only)
  - Bash(git checkout -b *)
  - Bash(git add *)
  - Bash(git commit -m *)
  - Bash(git commit --fixup *)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/push.py *)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/push.py)
  - Bash(git pull --rebase origin main)
  - Bash(git -c sequence.editor=true -c core.editor=true rebase --interactive --autosquash --keep-base origin/main)
  - Bash(git -c sequence.editor=true -c core.editor=true rebase --continue)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/checks.py)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py next)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pin-check.py)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py start *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py slice *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue.py *)
  - Bash(gh pr list *)
  - Bash(gh pr checkout *)
  - Bash(gh pr create *)
  - Bash(gh run rerun *)
  - Bash(gh run view *)
  - Bash(gh issue comment *)
  - Bash(gh issue edit *)
  - Bash(gh pr comment *)
  - Bash(gh pr edit *)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*-check.py *)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py rules *)
---

# Skill — `run-entry`

Rules: the loop
(`${CLAUDE_SKILL_DIR}/../../loop.md`), `flow`'s method (`${CLAUDE_SKILL_DIR}/../../method.md`) and the project's
rules document.

Settings (`.claude/daneel.json`): the Project is `plan-batch.owner` and `.number`; under
`run-entry`, each optional:

- `recipes` — `just` recipes by role: `harness` (default `harness`),
  `push_harness` (default none; `harness` runs once more before the first push).
- `record_paths` — the files whose move of `main` leaves the checks standing (default
  `["docs/adr/"]`; an entry ending in `/` is a folder of `.md` files).

## Step 0 — Preconditions and mode

- `git status --short` is empty, `git branch --show-current` is `main`, and `main` is
  fresh (`git pull --ff-only`). Otherwise stop and report.
- Outside a batch, `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pin-check.py`. Exit 1: a plugin is not the version the
  project pins; stop and report. Exit 2: say why and go on.
- **No argument**: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py next` names the item
  that resumes (In progress or In review, without `needs-owner`, with an open PR); else
  it lists the Queued items in row order: take the first ready. Exit 1, here
  as below: refused, the reason printed; stop and report.
- **Issue**, named (`#123`) or taken: read by `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue.py 123`
  alone; one with an open PR resumes.
- **Resume**: `gh pr list --state open --json number,headRefName` has its branch
  (`<type>/123-<slug>`); `gh pr checkout <number>`, then Step 8 from the watch, without the scan; a Dependabot PR does not resume.
- **A Dependabot PR** (queued or named): loop § Dependabot PRs, not
  Steps 1 to 10; `python3 ${CLAUDE_SKILL_DIR}/scripts/merge.py` on its branch.
- **Plain request**: no issue; its Done when goes in the opening brief.
- **Decision scan and Ready** (method § 2), for an issue, before the branch exists; a task's
  Observation is its Done when. Each open question
  alone, its answer written on the issue.

## Step 1 — The gates

Before any branch exists and the item moves (loop § 2), in this order:

1. What the user sees changes and `Design` is not `validated`: `/app:design-proposal <id>`.
   `Design` is `validated`, with `design-proposal.repo` and `.views` set:
   `/app:design-proposal <id> promote` (it pushes nothing when done or when the issue has no proposal).
2. The spec changes, or `spec-proposal.repo` is set: `/app:spec-proposal <id>`.
3. The issue has no `## Software design` comment: `/app:software-design <id>`, which says
   when the ticket is not concerned.

Under `/app:run-batch` they ran at its start. On a no, stop.

## Step 2 — Opening brief, branch, task list

- Opening brief: **Task** — one line · **Scope** — commit type, layers · **Design** — none / validated
  / needed · **Touching** — the paths.
- `git checkout -b <type>/123-<slug>` (`<type>/<slug>` for a plain request); the item's Status becomes In progress
  (`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py start 123`).
- Read those layers' rules (loop § 4).
- `TaskCreate` one task per step (none under `/app:run-batch`).

## Step 3 — Acceptance first

- Every Done-when clause becomes a failing test, confirmed red, unless no test can prove it (loop § 1). A clause the agent cannot run: method § 1 (an
  E2E scenario when it needs the real window).

## Step 4 — Implement

Smallest change to green (loop § 4).

## Step 5 — Harness

`just {harness}` until green, `just {push_harness}` before the first push (the project's allow list covers both); a gate file is never loosened.

Then `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/checks.py`. Exit 1: fix each line, never squeeze lines. Exit 2: it did not run; fix what it names.

Then `/app:visual-proof`, after each change to a `.tsx` or `.css`, a reviewer's or CI's
fix included.

## Step 6 — Reviewers

Launch together exactly the lanes `bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh files | bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh --since main` prints
(lane `x` is `app:reviewer-x`, except `spec`, `adr`: `app:x-reviewer`), and `app:spec-checker` once when the branch touches or names a
spec, or adds or changes a `#[tauri::command]`. `app:spec-checker` gets the ticket's Spec IDs, if any. Grading and re-reviewing fixes: loop § 5.

## Step 7 — Commit

One commit (the commit rules): `git add <path>`, `git commit -m <title>`.

## Step 8 — PR and checks

- Every push: `python3 ${CLAUDE_SKILL_DIR}/scripts/push.py` (exit 1: PR open, `main` moved; 2: not pushed; 3: `checks.py` failed; do as it prints). The body (loop § 1, The PR):
  `python3 ${CLAUDE_SKILL_DIR}/scripts/grades.py <file>` until exit 0; `gh pr create --body-file <file>`.
- `python3 ${CLAUDE_SKILL_DIR}/scripts/watch-pr.py` in background: exit 0 green, 1 a
  check failed, 2 GitHub unreachable, 3 timed out, 4 not open, 5 GitHub never reached the
  local commit, 6 only lanes the usage limit stopped.
- Every lane's newest comment, red or green, each 🔵 `watch-pr.py` prints included, is
  graded in a PR comment (loop § 5), a 🔴/🟡 quoting its `TO GRADE` words, before the push
  of its `fixup!`s, or the merge.
- A lane with no verdict, its comment `no report` or stopped by the usage
  limit: re-run it alone: `gh run view <run id> --json jobs`
  (its job id), `gh run rerun --job <job id>`, watch again. At the limit: a wake-up
  at the reset time it names (outside Rule 2), none given: ask the owner.
- Any other red: method § 4 (the log first). Fix with `git commit --fixup <sha>`, push, watch again.

## Step 9 — Closure

- **The source docs still match the code** (spec, ADR, architecture doc), a spec by `/app:spec-proposal` only; the PR body says which, or "docs: none needed".
- What the task met and did not fix is folded, filed or dropped (loop § 5); a task issue the work resolved is `Closes #NN` too.
- A slice split off the item, once its issue is filed, is Queued right after it (method § 2):
  `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py slice <the slice's number> 123`.
- **A rule or an ADR created or removed** (loop § 2):
  `python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py rules --since origin/main --out {page}`,
  `{page}` a scratchpad file, shows it and lists what waits; ask the owner. Yes: a
  comment on the issue (a plain request: the PR), then a PR body line per key listed:
  the key, `validated`, that `#NN`. No: out of the branch. `merge.py` refuses otherwise.

A closure commit is a `fixup!`.

## Step 10 — Merge

Once green, `python3 ${CLAUDE_SKILL_DIR}/scripts/merge.py`, then the closing brief.

## Rules

1. The project's core rules and Step 5 hold, and the batch is never edited except by a slice (method § 2, § 4).
2. Method § 4's wall-clock budget per task; over it, open question and stop.

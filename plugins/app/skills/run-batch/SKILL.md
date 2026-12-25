---
name: run-batch
description: Runs a whole batch in chat — every Queued item of the Project through /app:run-entry, one after the other, then the batch's end (its tag), /flow:flow-audit, then the closing brief. Chains the existing skills and decides nothing new. Use when the owner says to run the batch.
allowed-tools:
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/release/scripts/release.py --preview)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/batch-end.sh)
  - Bash(gh issue create --label batch-audit *)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/dead-code.py)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py *)
  - Bash(git fetch -q origin main)
  - Bash(git status --short --branch)
  - Bash(git branch --list)
  - Bash(git stash list)
  - Bash(git worktree list)
  - Bash(git status --short)
  - Bash(git pull --ff-only)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pin-check.py)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py batch)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py back *)
---

# Skill — `run-batch`

A batch from its Queued items to its closing brief (`flow`'s method, `${CLAUDE_SKILL_DIR}/../../method.md`, § 5; the
loop, `${CLAUDE_SKILL_DIR}/../../loop.md`, § 1 and § 8). Settings (`.claude/daneel.json`): the Project is `plan-batch.owner` and
`.number`; `dead-code.keep` (item name to the reason it stays) and `.cargo` (arguments for
`cargo check`) are the sweep's `dead-code.py`'s.

## Step 0 — Preconditions

`git status --short` is empty and `main` is fresh (`git pull --ff-only`);
otherwise stop and report.

`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pin-check.py`. Exit 1: the installed plugins are
not the version the project pins; stop and report its lines. Exit 2: it could not
check; say why and go on.

## Step 1 — Read the batch and show it

`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py batch`: the batch's items in row order, each
with its Status (exit 1: refused, the reason printed; stop and report).
`TaskCreate` one task per item not Done, in order, then "Batch end", "Flow audit" and
"Closing brief".
Mark each task `in_progress` when it starts, `completed` once merged; `/app:run-entry`
creates none under it.

## Step 2 — Ask first

For every remaining item, before any starts (method § 2), in this order:

1. `/app:design-proposal` for each item that changes what the user sees and is not
   `validated`. None asks before one page shows every `{out}`:
   `python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py mocks --out {page} {out}`.
2. `/app:spec-proposal` for each item whose Spec is `needed`. None asks before one page
   shows every `{draft}`:
   `python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py diff --first {scenarios} --for 123,124 --out {page} {draft}`.
3. `/app:software-design` once, with every remaining item.
4. What the decision scan leaves open, one question at a time.

Write each answer on its issue. An item not validated there goes back to Ready
(`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py back 123`) and is skipped.

## Step 3 — Run the items

For each remaining ready item, in order: `/app:run-entry #123` (the next may be
prepared while one waits, loop § 7).

Stop, and say where, when `/app:run-entry` stops by its own rules (method § 4). An item not ready is named and skipped.

## Step 4 — End the batch

When every item has been run, skipped or stopped on (method § 5):
the batch sweep (loop § Batch sweep) and the project's batch-end checks, their
findings listed. Then, on the final `main`:

    bash ${CLAUDE_SKILL_DIR}/scripts/batch-end.sh

Exit 1: say why; no batch tag: skip to the release.

Then write the sweep's record to `{record}`, a scratchpad file;
`<date>` the tag's:

    gh issue create --label batch-audit --title "Batch <date>" --body-file {record}

Then `/flow:flow-audit` and its page, `{page}` a scratchpad file, `<start>` the
audit's (exit 1: say why; Step 5 unchanged):

    python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py report --out {page} --rules <start> --audit logs/flow-audit.md logs/flow-audit.json

Then the release due:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/release/scripts/release.py --preview

Exit 0: one is due, its version and changelog printed. Exit 3: none.

Then the repository, one call each:

    git fetch -q origin main
    git status --short --branch
    git branch --list
    git stash list
    git worktree list

Clean is: nothing uncommitted or untracked, `main` checked out and even with
`origin/main`, no branch but `main`, no stash, no worktree but the main one. Repair nothing.

## Step 5 — The owner's answers, then the closing brief, last

Show the checks' list and ask once which lines to file (method § 5). Then the audit's
open questions and the yes for its proposed task, one at a time; that yes creates it,
labelled `flow` and `owner-asked` (method § 2). Then the page's part 4, the rules and
ADRs the batch changed: each change the owner refuses is filed, `owner-asked`, to put
the text back.

The run says last: what shipped (each issue with
its PR), what a user notices (the `feat` and `fix` titles, or "nothing"), what
was filed during the run, what was left — skipped, stopped or not ready — with why, the
flow audit's verdict, the repository's checks (each ✅ or what it found), and the release
that is due (its version, its `feat` and `fix` titles) or "none".

## Rules

1. It chains; it decides nothing. A choice a step does not settle goes to the owner.
2. Never add to or reorder the batch, never cut or publish a release, never skip an item
   silently.
3. One batch per invocation.

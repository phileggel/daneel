---
name: run-batch
description: Runs a whole batch in chat — every Queued item of the Project through /app:run-entry, one after the other, then the batch's end (a release cut to its draft, or a batch tag), /flow:flow-audit, then the closing brief. Chains the existing skills and decides nothing new. Use when the owner says to run the batch.
allowed-tools:
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/release.py)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/release.py *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/batch-end.sh)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py *)
  - Bash(git fetch -q origin main)
  - Bash(git status --short --branch)
  - Bash(git branch --list)
  - Bash(git stash list)
  - Bash(git worktree list)
  - Bash(git status --short)
  - Bash(git pull --ff-only)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py batch)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py back *)
---

# Skill — `run-batch`

A batch from its Queued items to its closing brief (`flow`'s method, `${CLAUDE_SKILL_DIR}/../../method.md`, § 5; the
loop, `${CLAUDE_SKILL_DIR}/../../loop.md`, § 1 and § 8). Settings (`.claude/daneel.json`): the Project is `plan-batch.owner` and
`.number`; under `run-batch`, all optional:

- `release_check` — a recipe run before a release's hand-over (`just {release_check}`, on the project's allow list);
- `version_files` — the files carrying the version, the first read for the current one
  (default `["package.json"]`): `package.json`, `package-lock.json` (its two places),
  other `*.json` with a top-level `"version"` (`tauri.conf.json`), a `Cargo.toml` (its
  `[package]` version; its `Cargo.lock` follows);
- `changelog` — where the release writes its section (default `CHANGELOG.md`);
- `release_workflow` — the workflow a `v*` tag starts, making the draft release (its
  file name, `release.yml`); unset, `release.py` makes the draft itself.

## Step 0 — Preconditions

`git status --short` is empty and `main` is fresh (`git pull --ff-only`);
otherwise stop and report.

## Step 1 — Read the batch and show it

`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py batch`: the batch's items in row order, each
with its Status (exit 1: refused, the reason printed; stop and report).
`TaskCreate` one task per item not Done, in order, then "Batch end", "Flow audit" and
"Closing brief".
Mark each task `in_progress` when it starts, `completed` once merged; `/app:run-entry`
creates none under it.

## Step 2 — Ask first

For every remaining item, before any starts (method § 2):
`/app:design-proposal` for each that changes what the user sees and is not `validated`,
none asking before one page shows every `{out}`
(`python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py mocks --out {page} {out}`);
then `/app:spec-proposal` for each whose Spec is `needed`, none asking before one page shows every `{draft}`
(`python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py diff --first {scenarios} --out {page} {draft}`);
then what the decision scan leaves open, one question at a time.
Write each answer on its issue. An item not validated there goes back to Ready
(`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py back 123`) and is skipped.

## Step 3 — Run the items

For each remaining ready item, in order: `/app:run-entry #123` (the next may be
prepared while one waits, loop § 7).

Stop, and say where, when `/app:run-entry` stops by its own rules (an open question, the
same gate red three times, the three-hour budget). An item not ready is named and skipped.

## Step 4 — End the batch

When every item has been run, skipped or stopped on (method § 5):
the release sweep (loop § Release sweep) and the project's batch-end checks, their
findings folded or filed. Then, on the final `main`:

    python3 ${CLAUDE_SKILL_DIR}/scripts/release.py --preview

- **Exit 0, a `feat` or `fix` is in the batch:** `just {release_check}` when set, then
  `/app:dep-audit`.
  - No known vulnerability in what ships:

        python3 ${CLAUDE_SKILL_DIR}/scripts/release.py

    in the background: it lands the version and changelog through a green PR,
    tags `v<version>` and leaves the draft release; it never publishes. Stopped, it says
    what to do; `--draft v<version>` redoes the draft alone once the tag is pushed.
  - A known vulnerability in what ships goes to the owner, in chat. A `bug` worked before
    the batch ends: `/app:dep-audit` again, then `release.py` as above. The release held
    (method § 5): `bash ${CLAUDE_SKILL_DIR}/scripts/batch-end.sh`, and the closing brief
    names the vulnerability's issue.
- **Exit 3, no `feat` or `fix`:** `bash ${CLAUDE_SKILL_DIR}/scripts/batch-end.sh` tags
  the fresh `main` `batch/<UTC date>`.

Then `/flow:flow-audit` once the tag is pushed and, for a release, the
draft made (method § 5). Then check the repository is clean, each command its own call:

    git fetch -q origin main
    git status --short --branch
    git branch --list
    git stash list
    git worktree list

Clean is: nothing uncommitted or untracked, `main` checked out and even with
`origin/main`, no branch but `main`, no stash, no worktree but the main one. Nothing is
fixed.

## Step 5 — The closing brief, last

The run says last: what shipped (each issue with
its PR), what a user notices (the `feat` and `fix` titles, or "nothing"), what
was filed during the run, what was left — skipped, stopped or not ready — with why, the
dependency audit's verdict, the flow audit's verdict, the repository's checks (each ✅ or
what it found), and for a release "everything is
made except the publishing: <the draft>, <the runs>".

## Rules

1. It chains; it decides nothing. A choice a step does not settle goes to the owner.
2. Never add to or reorder the batch, never publish a release, never skip an item
   silently.
3. One batch per invocation: it ends with the closing brief.

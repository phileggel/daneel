---
name: release
description: Cuts a release of the project up to its draft, on the owner's word — the project's release check, /app:dep-audit, then the version, the changelog, the `v*` tag and the draft release. Never publishes. Use when the owner asks for a release.
allowed-tools:
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/release.py)
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/release.py *)
  - Bash(git status --short)
  - Bash(git pull --ff-only)
  - Bash(git fetch -q origin main)
  - Bash(git status --short --branch)
  - Bash(git branch --list)
---

# Skill — `release`

A release from a fresh `main` to its draft (`flow`'s method, `${CLAUDE_SKILL_DIR}/../../method.md`, § 5).
When to release is the owner's: no batch cuts one, and nothing here names a day.
Settings (`.claude/daneel.json`), under `release`, all optional:

- `release_check` — a recipe run before the release is cut (`just {release_check}`, on the project's allow list);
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

## Step 1 — What is due

    python3 ${CLAUDE_SKILL_DIR}/scripts/release.py --preview

Exit 3: no `feat` or `fix` since the last release; say so and stop. Exit 0: show the
owner the version and its changelog.

## Step 2 — Check what ships

`just {release_check}` when set, then `/app:dep-audit`. A known vulnerability in what
ships goes to the owner, in chat, and the release stops there: the owner holds it, or
its `bug` issue is worked first (`/app:run-entry`) and this skill runs again.

## Step 3 — Cut it

    python3 ${CLAUDE_SKILL_DIR}/scripts/release.py

in the background: it lands the version and changelog through a green PR, tags
`v<version>` and leaves the draft release; it never publishes. Exit 1: it stopped, and
says what to do; `--draft v<version>` redoes the draft alone once the tag is pushed.

## Step 4 — The brief, last

Check the repository is clean, each command its own call:

    git fetch -q origin main
    git status --short --branch
    git branch --list

Clean is: nothing uncommitted or untracked, `main` checked out and even with
`origin/main`, no branch but `main`. Nothing is fixed.

Then say: the version, what a user notices (the `feat` and `fix` titles), the release
check's and the dependency audit's verdicts, and "everything is made except the
publishing: <the draft>, <the runs>".

## Rules

1. Never publish a release: the owner does.
2. One release per invocation: it ends with the brief.

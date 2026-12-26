---
name: init
description: Sets a project up for daneel's flow, adding only what it lacks. Never overwrites. Use when a project adopts the flow, and again when its rules or daneel's version move: a re-run re-aligns it.
disable-model-invocation: true
allowed-tools:
  - Bash(gh repo view --json nameWithOwner)
  - Bash(gh label list *)
  - Bash(gh project list *)
  - Bash(gh project field-list *)
  - Bash(gh api graphql -F query=@${CLAUDE_SKILL_DIR}/workflows.graphql *)
  - Bash(git tag -l *)
  - Bash(gh project create *)
  - Bash(gh label create *)
---

# Skill — `init`

The checklist is `${CLAUDE_SKILL_DIR}/../../method.md` § What the project provides. The
project keeps its own part only.

## Step 1 — Look

From the project's checkout, read:

- `.claude/daneel.json`, `CLAUDE.md`, `.github/ISSUE_TEMPLATE/`, `scripts/usage_log.py`;
- `gh repo view --json nameWithOwner`; `gh label list --limit 200 --json name`;
- `gh project list --owner <owner> --format json`; its Project's
  `gh project field-list <number> --owner <owner> --format json` and
  `gh api graphql -F query=@${CLAUDE_SKILL_DIR}/workflows.graphql -F owner=<owner> -F number=<number>`;
- the tags (`git tag -l 'v*' 'batch/*'`) and `.github/workflows/`.

Each item: present, missing, or different (another colour or description). A label the checklist does not name is the project's:
leave it.

## Step 2 — Ask

One question per call, only about what is missing or needs the owner's choice:

- **The Project**: an existing one (which), or new.
- **Batch ends**: `batch/<date>` tags; a release: `v*`; the workflow run on every push
  (`flow-audit.round_workflow`).
- **Backlog**: its healthy size (`backlog.target`, a weight, method § 3), or none.
- **Commit types**, where they differ from the default.
- **Personal data**: can an issue hold a user's real data? If so, the checkbox wording.
- **Usage log**: measure the project's scripts?

The default first; Step 3 starts once every answer is in.

## Step 3 — Add

Only what is missing, replacing no file, field or label:

1. **Project**: `gh project create` if asked, then its workflows read (Step 1); the
   Status values missing, and a `Batch` text field if absent.
2. **Labels**: `gh label create <name> --description <…> --color <…>` for each missing flow
   label; a present one stays.
3. **Issue forms**: each of `${CLAUDE_SKILL_DIR}/templates/ISSUE_TEMPLATE/*.yml` absent from
   `.github/ISSUE_TEMPLATE/`, with `{{project}}` as `<owner>/<number>` and the privacy
   wording; without personal data, the privacy checkbox is left out.
4. **`.claude/daneel.json`**: the keys answered, merged into the file — a key already set
   stays.
5. **`.gitignore`**: `logs/`.
6. **Usage log**, if asked: `templates/usage_log.py` and `templates/usage-log.sh` into
   `scripts/` when absent.
7. **CLAUDE.md**, when it does not name the flow: "This project runs daneel's
   flow (`flow@daneel`); its method is the plugin's `method.md`, and this file and the
   project's documents hold only what is this project's own."

Then one PR on its own branch (`chore: set up daneel's flow`);
its body lists what was made.

## Report

What was present, what was added, what the owner declined; the record of the run.
For the owner: each checklist workflow that is off, its Status, at `<url>/workflows`.

## Re-run on a set-up project

Step 1 also reads the pin (`extraKnownMarketplaces.daneel.source.ref` in
`.claude/settings.json`) and the sections of `${CLAUDE_PLUGIN_ROOT}/CHANGELOG.md` newer
than the pinned version.

Step 2 adds three questions:

- a `daneel.json` path that no longer exists or no longer says what its reader asks, or a
  form or label drifted from the template;
- a default the project's docs now contradict with no key set;
- the "To take it" lines between the pins, one checklist.

Step 3 adds what is missing (labels, forms, keys). It names for the owner, each with its
new value: a drifted form or label, the pin, and any change to the project's rules
documents, settings or CI.

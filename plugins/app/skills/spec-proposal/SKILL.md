---
name: spec-proposal
description: The spec gate, required before a task adds or changes a business rule — drafts the spec change with its examples, has `app:spec-reviewer` read it and shows the owner the examples; nothing is built before the owner's yes. Invoked as `/app:spec-proposal <id>` (an issue number, or a slug for a chat request).
argument-hint: "[123 | slug]"
allowed-tools:
  - Bash(gh issue view *)
  - Bash(gh issue comment *)
  - Bash(gh issue edit *)
  - Bash(gh repo clone *)
  - Bash(git -C * pull --ff-only)
  - Bash(git -C * diff)
  - Bash(git check-ignore *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/publish.sh *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-check.py lint *)
---

# Skill — `spec-proposal`

The loop's spec gate (`${CLAUDE_SKILL_DIR}/../../loop.md` § 2).

`{folder}` is the spec folder: that of the first path of `review.rules.spec` in
`.claude/daneel.json` (default `docs/spec`). Its README holds the conventions.
`{examples}` is the heading it gives the section of a spec's examples (default `Examples`).

Setting, optional: `spec-proposal.repo`, a repository (`owner/name`) holding only the
spec. With it, `{folder}` is a clone of it, which git ignores and the
agent never edits; without it, `{folder}` is the project's.

## Step 1 — With `repo`: the spec at hand, and protected

- `{folder}` missing: `gh repo clone {repo} {folder}`; else `git -C {folder} pull --ff-only`.
- `git check-ignore -q {folder}` exits 0, and `.claude/settings.json` denies the folder's
  edits (`"Edit(/{folder}/**)"` under `permissions.deny`). One missing: name it for the
  owner to add, and stop.
- The spec's words are private data (loop § 4): a PR, a commit or a test name cites a
  rule by its ID, never its text.

## Step 2 — Read the task

`gh issue view <id> --json title,body,comments`, or the chat request. List what it asks
for (its Done-when clauses, its requests) and the rules it adds or changes; with `repo`,
not those its `validated` Spec names. None: say so; the task goes on.

## Step 3 — Draft

In `{draft}`, as the README says: with `repo`, a clone in the scratchpad
(`gh repo clone {repo} {draft}`, or `git -C {draft} pull --ff-only` on an existing one);
without, `{folder}`, on `main`, before any branch.

With the rules, their examples, which the owner reviews in the rules' place: rows of the
table `| ID | Situation | Result |` under `## {examples}`, as
`| ORD-021b | A file of 51 lines | Refused: "50 lines at most" |`.

- The ID is the rule's, then a letter. An example proves one point, in the user's words,
  with invented data and the real result (the value, the message).
- A cell is one line of 12 words at most, with no "given", "when", "then" and no
  explanation. A situation that needs more is two examples.
- At least one example for each thing the task asks for, and for each added or changed
  rule that holds a behaviour a user sees or a choice (a limit, an alternative left out,
  a fallback). `{added}` lists the IDs of those the task does not ask for.
- The examples lead: a rule that contradicts one is fixed, never the example.

A change with steps between several parts, with states, or that touches several modules
gets a diagram too, no other: a file of Mermaid text (`.mmd`) where the README says
(default `diagrams/`, beside the specs), linked from the spec. It shows the shape of the
change, not each rule.

## Step 4 — Review

`app:spec-reviewer` on each drafted file, given its path in `{draft}`, the task, the IDs
the change adds or changes and `{added}`. Fix its 🔴 and run it again until none is left;
what the draft leaves open is a question.

## Step 5 — Ask, then land

With `repo`, `git -C {draft} diff` goes on the ticket, one comment
(`gh issue comment {id} --body-file <file>`).

Open the examples:
`python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py diff --first {examples} --added {added} --out {page} {draft}`,
`{added}` separated by commas, `{page}` a scratchpad file (exit 1: say why and stop),
except in a batch, where `/app:run-batch` opens all before any ask.

The owner names the examples that are wrong. For each, derive the rules again and run
Step 4 again; ask again only when another example changes. Then each question alone, then
the yes. On a no, write what the owner wants on the issue and stop. On a yes:

- with `repo`: `bash ${CLAUDE_SKILL_DIR}/scripts/publish.sh {repo} {draft} {id}` commits
  the change, pushes the spec repository's `main` and prints the sha (exit 1: refused,
  the reason printed; say it and stop). Then `git -C {folder} pull --ff-only`, and in the
  ticket's body, otherwise kept, Spec becomes `validated`, the rule IDs and the sha
  (`gh issue edit {id} --body-file <file>`).
- without: the change stays uncommitted, and goes as it is into the task's commit.

## Rules

1. No spec changes without the owner's yes to the examples of its change;
   `app:spec-reviewer` answers for the rules saying what they show. A rule found missing
   later comes back here.
2. With `repo`, the agent edits `{draft}` only: no spec file reaches the project's
   repository.

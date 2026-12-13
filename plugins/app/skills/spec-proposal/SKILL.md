---
name: spec-proposal
description: The spec gate, required before a task adds or changes a business rule — drafts the spec change with its scenarios, has `app:spec-reviewer` read it and shows the owner the scenarios; nothing is built before the owner's yes. Invoked as `/app:spec-proposal <id>` (an issue number, or a slug for a chat request).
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
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-check.py scenarios *)
---

# Skill — `spec-proposal`

The loop's spec gate (`${CLAUDE_SKILL_DIR}/../../loop.md` § 2).

`{folder}` is the spec folder: that of the first path of `review.rules.spec` in
`.claude/daneel.json` (default `docs/spec`). Its README holds the conventions.
`{scenarios}` is the heading it gives the section of a spec's scenarios (default `Scenarios`).

Setting, optional: `spec-proposal.repo`, a repository (`owner/name`) holding only the
spec. With it, `{folder}` is a clone of it, which git ignores and the
agent never edits; without, `{folder}` is the project's.

## Step 1 — With `repo`: the spec at hand, and protected

- `{folder}` missing: `gh repo clone {repo} {folder}`; else `git -C {folder} pull --ff-only`.
- `git check-ignore -q {folder}` exits 0, and `.claude/settings.json` denies the folder's
  edits (`"Edit(/{folder}/**)"` under `permissions.deny`). One missing: name it for the
  owner to add, and stop.
- The spec's words are private data (loop § 4): a PR, a commit or a test name cites a
  rule by its ID, never its text.

## Step 2 — Read the task

`gh issue view <id> --json title,body,comments`, or the chat request. List what it asks
for (its Done-when clauses, its requests) and the rules and scenarios it adds or changes; with `repo`,
not those its `validated` Spec names. None: say so; the task goes on.

## Step 3 — Draft

In `{draft}`, as the README says: with `repo`, a clone in the scratchpad
(`gh repo clone {repo} {draft}`, or `git -C {draft} pull --ff-only` on an existing one);
without, `{folder}`, on `main`, before any branch.

With the rules, the scenarios, which the owner reviews in their place: rows
`| ID | Scenario | What the owner sees | Rules |` under `## {scenarios}` of the spec where
the owner sees them (a view's, else the core's), as

    | ORD-S1 | **A late cancel**<br><br>1. Ana orders a book.<br>2. It ships.<br>Note: the order is `Shipped`.<br>3. Ana cancels. | `Too late to cancel.`<br>The **order** is still `Shipped`. | ORD-010, ORD-020 |

- The ID is the spec's trigram, `-S`, a number. A scenario is a situation from start to
  end, drawn from the change's specs read together, with invented data; a person is a
  first name, no two alike.
- It says what becomes of the data, and the mock what the screen displays: a case whose
  result is a list of displayed elements goes to the mock or a test.
- A person reads it at once: full sentences, one action per step, one idea per line, no
  shorthand, no name from the code; a `Note: …` line only where what is seen on the way
  helps. Two results to judge are two scenarios.
- Write every situation the owner judges (a loss of data first, the usual case, an
  ambiguity, a failure, a limit, a fallback), with no number in mind, never one per
  rule; merge two only when they show the same thing, never to reduce the count. None:
  say why in a line (nothing changes for a user, or `ORD-S2` already shows it). Each
  request of the task, and each choice a user would see, is in one, never in a rule alone.
- A rule is written only when it gives a test that its scenarios and the mock do not: a
  complete list, a limit, a computation, an order, a refusal none plays. A scenario that
  says everything has an empty Rules cell.
- The scenarios lead: a rule contradicting one is fixed, never the scenario.

Then `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-check.py lint <file>` on each drafted
file: fix each line it prints about a scenario.

A change with steps between parts, states, or several modules gets a diagram too, no
other: a Mermaid file (`.mmd`) where the README says (default `diagrams/`), linked from
the spec, showing the change's shape, not each rule.

## Step 4 — Review

`app:spec-reviewer` on each drafted file, given its path in `{draft}`, the task, the IDs
the change adds or changes. Fix its 🔴, merge each scenario it finds reading as a rule
or told by another, drop each outside the task or replaying the mock, and run it again
until none is left; note each scenario merged or dropped, and why. Then
`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-check.py scenarios <each drafted file>`: a
split it proposes is a question, like what the draft leaves open.

## Step 5 — Ask, then land

With `repo`, `git -C {draft} diff` goes on the ticket, one comment
(`gh issue comment {id} --body-file <file>`).

Open the scenarios:
`python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py diff --first {scenarios} --out {page} {draft}`,
`{page}` a scratchpad file (exit 1: say why and stop),
except in a batch, where `/app:run-batch` opens all before any ask.

Say how many scenarios the first draft held and, with its reason, each one merged or
dropped since. Ask which scenarios are wrong and which real situation is missing; a
missing one becomes a scenario. For each, derive the rules again and run Step 4 again; ask again only when
another scenario changes. Then each question alone, then
the yes. On a no, write what the owner wants on the issue and stop. On a yes:

- with `repo`: `bash ${CLAUDE_SKILL_DIR}/scripts/publish.sh {repo} {draft} {id}` commits
  the change, pushes the spec repository's `main` and prints the sha (exit 1: refused,
  the reason printed; say it and stop). Then `git -C {folder} pull --ff-only`, and in the
  ticket's body, otherwise kept, Spec becomes `validated`, the rule IDs and the sha
  (`gh issue edit {id} --body-file <file>`).
- without: the change goes uncommitted into the task's commit.

## Rules

1. No spec changes without the owner's yes to the scenarios of its change;
   `app:spec-reviewer` answers for the rules. A rule or a scenario found missing later
   comes back here.
2. With `repo`, the agent edits `{draft}` only: no spec file reaches the project's
   repository.

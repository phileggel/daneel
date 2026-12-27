---
name: spec-proposal
description: The spec gate, required before a task adds or changes a business rule — drafts the spec change with its scenarios, has `app:spec-reviewer` read it and shows the owner the scenarios; nothing is built before the owner's yes. Invoked as `/app:spec-proposal <id>`.
argument-hint: "[123 | slug]"
allowed-tools:
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue.py *)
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
`.claude/daneel.json` (default `docs/spec`).
`{scenarios}` is the heading its README gives the section of a spec's scenarios (default `Scenarios`).

Setting, optional: `spec-proposal.repo`, a repository (`owner/name`) holding only the
spec. With it, `{folder}` is its clone, git-ignored, never edited by
the agent; without, `{folder}` is the project's.

## Step 1 — With `repo`: the spec at hand

- `{folder}` missing: `gh repo clone {repo} {folder}`; else `git -C {folder} pull --ff-only`.
- `git check-ignore -q {folder}` exits 0, and `.claude/settings.json` denies the folder's
  edits (`"Edit(/{folder}/**)"` under `permissions.deny`). One missing: name it for the
  owner to add, and stop.
- The spec's words are private data (loop § 4): a PR, commit or test name cites a rule's
  ID, never its text.

## Step 2 — Read the task

`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue.py <id>` (exit 1: stop), or the chat request. List what it asks
for and the rules and scenarios it adds or changes; with `repo`,
not those its `validated` Spec names. None: say so; the task goes on.

## Step 3 — Draft

In `{draft}`, as the README says: with `repo`, a clone in the scratchpad
(`gh repo clone {repo} {draft}`, or `git -C {draft} pull --ff-only` once cloned);
without, `{folder}`, on `main`, before any branch.

Write the scenarios with the rules: the owner reviews the scenarios alone.
They are rows `| ID | Scenario | What the owner sees | Rules |` under `## {scenarios}`, in
the spec of the view that shows them, else in the core's, as

    | ORD-S1 | **A late cancel**<br><br>1. Ana orders a book.<br>2. It ships.<br>Note: the order is `Shipped`.<br>3. Ana cancels. | `Too late to cancel.`<br>The **order** is still `Shipped`. | ORD-010, ORD-020 |

- The ID is the spec's trigram, `-S`, a number. A scenario is a situation from start to
  end, drawn from the change's specs read together, with invented data; a person is a
  first name, no two alike.
- A scenario says what becomes of the data; the mock says what the screen displays. A
  case whose result is a list of displayed elements goes to the mock or a test.
- A person reads it at once: full sentences, one action per step, one idea per line, no
  shorthand, no name from the code; a `Note: …` line only where what is seen on the way
  helps. Two results to judge are two scenarios.
- Write every situation the owner judges (a loss of data first, the usual case, an
  ambiguity, a failure, a limit, a fallback), with no number in mind, never one per
  rule; merge two only when they show the same thing. None:
  say why. Each request of the task, and each choice a user would see, is in one, never in a rule alone.
- A rule is written only when it gives a test that its scenarios and the mock do not: a
  complete list, a limit, a computation, an order, a refusal no scenario plays.

Then `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-check.py lint <file> --readme <the draft's README>`
on each drafted file: fix its lines about a scenario; its `To read` line: read
each rule, change or leave it.

A change with steps between parts, states, or several modules gets a diagram, no other: a
Mermaid file (`.mmd`) where the README says (default `diagrams/`), linked from the spec,
showing the change's shape.

## Step 4 — Review

`app:spec-reviewer` on each drafted file, given its path in `{draft}`, the task, the IDs
the change adds or changes, the validated mocks (found as
`${CLAUDE_SKILL_DIR}/../visual-proof/SKILL.md` Step 2 says). Fix its 🔴, except a gap (a
step or result no screen shows), asked in Step 5; merge each scenario it finds reading as
a rule or told by another, drop each outside the task or replaying the mock, and run it
again until no other is left. Then `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-check.py
scenarios <each drafted file>`: a split it proposes is an open question.

## Step 5 — Ask, then land

With `repo`, `git -C {draft} diff` goes on the ticket (`gh issue comment {id} --body-file <file>`).

Open the scenarios:
`python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py diff --first {scenarios} --for {id} --out {page} {draft}`,
`{page}` a scratchpad file (exit 1: say why and stop),
except in a batch: `/app:run-batch` opens all first.

Say how many scenarios the first draft held and, with its reason, each one merged or
dropped since. Ask which scenarios are wrong and which real situation is missing; it
becomes a scenario. For each scenario changed or added, derive its rules and rerun Step 4;
ask again only when another scenario changes. Then each gap (the screen changes, or it
goes) and each open question, alone; for a changed screen, `/app:design-proposal {id}`,
then Step 4 with its mock; then the yes. On a no, write what the owner wants on the issue
and stop. On a yes:

- with `repo`: `bash ${CLAUDE_SKILL_DIR}/scripts/publish.sh {repo} {draft} {id}` commits
  the change, pushes the spec repository's `main` and prints the sha (exit 1: say why and stop). Then `git -C {folder} pull --ff-only`, and the
  ticket's body, otherwise unchanged, gets Spec `validated`, the rule and scenario IDs, the sha
  (`gh issue edit {id} --body-file <file>`).
- without: the change goes uncommitted into the task's commit.

## In the task

A rule that contradicts a validated scenario or the mock, or lacks what one shows, is
corrected to what it shows, with no question: Steps 3 and 4 on the rule alone (without
`repo`, on the task's branch), the reviewer given its source, then it lands as on a yes;
with `repo`, its ID and sha join the ticket's Spec. The PR names the rule and its source.
A gap, or any other change, waits for the owner's yes.

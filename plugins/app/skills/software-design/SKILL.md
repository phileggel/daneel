---
name: software-design
description: The software design gate, required before a feature, a refactor that splits a file, or a task that changes a file over its ceiling — shows the owner where the code goes (the paths that receive it, their sizes and themes, what is created), with no code to read; what is settled is a comment on the issue. Invoked as `/app:software-design <id> [<id> ...]`. Nothing is built before.
argument-hint: "123 [124 ...]"
allowed-tools:
  - Bash(gh issue view *)
  - Bash(gh issue comment *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/outline.py *)
---

# Skill — `software-design`

The loop's software design gate (`${CLAUDE_SKILL_DIR}/../../loop.md` § 2). The owner
decides how the software is cut. The agent brings paths, sizes and themes, never code to
read. The code is the only record: nothing here is written in the repository.

## Step 1 — Read the tickets

For each number given: `gh issue view <id> --json title,body,labels,comments`. One whose
comments hold a `## Software design` heading passed already: say so and leave it.

## Step 2 — Place each ticket

Find the paths the ticket will change or create: from its text, the project's
architecture document, a search for the names it uses. Then, on each folder that
receives code and on each file it marks `over`:

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/outline.py <path>

Read a file `over` by its outline and by the lines a question needs, never whole.

The gate concerns a ticket that is a `feature`, one that is a refactor splitting a
file, and any other with a path to change that is `over`. Name every other ticket in one
line as not concerned, and leave it.

## Step 3 — Write its lines

Per ticket, only what applies:

- **Receives** — each path that gets code, with its lines and its ceiling.
- **Creates** — each new file or folder, or `nothing`.
- **Themes** — for a file `over`, its items grouped by subject, each theme with its
  lines. The grouping is a proposal, read from the outline's names.
- **Options** — where there is a choice (a new folder or one that exists, which theme
  leaves a file and for which path), each option with what it costs.

## Step 4 — Show, then ask

One message for every ticket given: first those that create a folder or change a file
`over`, their lines in full; then the others, one line each. No code and no diff.

Then ask which tickets the owner wants to discuss. On each, one question at a time,
until the owner settles its lines. The others stand as shown.

## Step 5 — Record

For each ticket, a scratchpad file posted with `gh issue comment <id> --body-file <file>`:
the heading `## Software design`, then what was settled, one line each, written so that
the pull request can be checked against it:

    Receives: <path>
    Creates: <path>
    Split: <theme> → <path>

Without an issue, the lines go in the pull request's body. A ticket the owner does not
settle: write what the owner wants on its issue and stop. Nothing of it is built, and
`/app:run-batch` sends it back to Ready.

## Rules

1. Paths, sizes and themes only: the owner reads no code.
2. The agent proposes a place or a theme; the owner decides it.
3. Nothing is written in the repository.

---
name: software-design
description: The software design gate, required before a task that changes how the code is cut (Step 2 says which) — shows the owner where the code goes (the paths that receive it, their sizes and themes, what is created), with no code to read; what is settled is a comment on the issue. Invoked as `/app:software-design <id> [<id> ...]`. Nothing is built before.
argument-hint: "123 [124 ...]"
allowed-tools:
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue.py *)
  - Bash(gh issue comment *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/outline.py *)
  - Bash(python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py *)
---

# Skill — `software-design`

The loop's software design gate (`${CLAUDE_SKILL_DIR}/../../loop.md` § 2). The owner
decides how the software is cut. The agent brings paths, sizes and themes, never code to
read. The code is the only record in the repository.

## Step 1 — Read the tickets

For each number given: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue.py <id>`
(exit 1: stop). One whose
comments hold a `## Software design` heading passed already: say so and leave it.

## Step 2 — Place each ticket

Find the paths the ticket will change or create: from its text, the project's
architecture document, a search for the names it uses. A folder is created only when
none holds the subject. Then, on each folder that receives code and on each file it marks
`over`:

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/outline.py <path>

Read a file `over` by its outline and by the lines a question needs, never whole.

The gate concerns a ticket that creates a source folder, splits a file, changes a file
`over`, or takes an `api.rs` or an error enum over its ceiling. Name every other ticket in
one line as not concerned: the PR body says where its code goes.

## Step 3 — Write its trees

`{design}` (scratchpad), each ticket concerned:

    {"tickets": [{"id": 123, "says": "one sentence", "folders": ["src/orders"],
      "trees": [{"name": "After",
        "changed": {"src/orders/list.tsx": [180, "the filter leaves"]},
        "added": {"src/orders/filter.tsx": [90, "the filter"]}}]}]}

- `folders`: each existing folder that receives code; for one to create, the folder above it.
- `[lines, words]`: lines expected; 0, the file goes. A split
  follows subjects, read from the outline's names.
- `trees`: one; where there is a choice, one per answer, named by it. A choice the
  rules settle, or with one option you would not defend, is none: `says` tells it.

## Step 4 — Show, then ask

Before the first question, open the page (`{page}`, a scratchpad file) and give its path:

    python3 ${CLAUDE_PLUGIN_ROOT}/proposal-view/proposal-view.py design --out {page} {design}

Exit 1: correct what it names.

Ask, one question at a time: each `api.rs` or error enum left longer and over its ceiling
(BE-39 forbids its split: is the context cut now?); each choice, with each answer's
cost; which other tickets to discuss: one not picked is settled as shown.

## Step 5 — Record

For each ticket, a scratchpad file posted with `gh issue comment <id> --body-file <file>`:
the heading `## Software design`, then what was settled, one line each, for the pull
request to be checked against:

    Receives: <path>
    Creates: <path>
    Split: <theme> → <path>

A ticket the owner does not settle: write what the owner wants on its issue and stop.
Nothing of it is built, and `/app:run-batch` sends it back to Ready.

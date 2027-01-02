---
name: daneel-batch
description: Prepares, runs and closes a batch of daneel's own issues — challenge and decisions first, then each issue to its merge without asking, then the closing brief. Use when the owner asks for daneel's next batch, says "lance le lot", or asks to take one of daneel's issues. For this repository only; it never ships.
---

# Skill — `daneel-batch`

How daneel's own batches are run. The rules of the code, the checks and the releases are
in `CLAUDE.md`. The plugins' `plan-batch`, `run-batch` and `run-entry` are for child
projects: nothing of theirs applies here.

The board is Project 6 of the repository's owner: Inbox, Ready (decided), Queued, In
progress, In review, Done. Read it with one GraphQL query for each item's number, title,
labels, Status and Batch: `gh project item-list` spends the hourly limit the
owner's other sessions share.

## 1. Prepare a batch

1. **Challenge each candidate** before any question to the owner: check its claims in the
   code, count how often the case occurs in the projects that run the flow, weigh what the
   fix costs in words and rules, consider doing nothing. Post the verdict on the issue as a
   dated `## Challenge` comment, the cut it proposes included. Close as not planned, with
   the reason, what is thin or superfluous.
2. **Label by what it harms**: `p1` security or users' data, a risk real today and serious,
   so an exception; `p2` fluidity or reliability, equal; `p3` comfort; `p4` the rest.
3. **Ask each open decision**, one question at a time, your recommendation first. Write the
   dated answer under the issue's `### Decision`, then move it to Ready. An issue with a
   decision waiting is never Queued.
4. **Propose 20 to 30 points** (S 1, M 2, L 4), with the sum and the order: `p1` first,
   then what another issue needs. With less useful work, take it all and add nothing.
   On the owner's yes, set Queued and Batch.

## 2. Run it

Keep the batch's list with the task tools, for the owner to follow: one task
per issue, `in_progress` when its work starts, `completed` once merged.

For each issue, in order:

1. Read the issue and its comments: the Decision says yes to the form the challenge
   reduced, not to the first text. An owner's request made during the batch is written on
   the issue it changes.
2. Set it In progress. Branch from `main`, or from one in review: kept local until its merge,
   then rebased. Issues that change the same text share a pull request. Commit before
   running a script that changes checkouts.
3. Write the pull request's body: `Closes #<n>`, what changes, what is tested and what is
   not. Commit; review before each push, once:
   `python3 .github/review/review.py local "<title>" <body-file>`.
   Exit 1: fix. Exit 2, no verdict: push. Then open it.
4. Wait in the background until neither `validate` nor `review` is pending on the head;
   meanwhile prepare the next issue. `gh pr checks --watch` fails on the run a new push
   cancels.
5. **Green**: merge at once:
   `gh pr merge <pr> --squash --match-head-commit <sha> --subject "<title> (#<pr>)" --body ""`.
   A warning left goes into the next pull request if true and cheap, else nowhere.
6. **Refused**: correct and push. From the second refusal in a row on one pull request,
   show the owner the findings and your proposal with the push; when
   they still repeat, stop and ask.

A word ceiling, a ruleset, a refusal to override: the owner's word first, on that very point.

## 3. Close it

1. Every issue of the batch is closed and Done on the board, or named with why not.
2. The brief: what each issue changed for the projects, what went wrong, what the owner
   must decide, and what waits under `## Unreleased`. No version and no tag: the owner says
   when.
3. Delete the memory notes that described this batch. A rule learned in it goes here,
   through a pull request, not in memory alone.

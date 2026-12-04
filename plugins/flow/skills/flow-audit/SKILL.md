---
name: flow-audit
description: After a batch ends (a release or a batch tag), judges it from its records alone — the figures of its `flow-audit.py`, the batch's PRs with their review comments, the issues filed and closed — in a forked context that never sees the session's account, posts the audit on the batch's `batch-audit` issue and files the flow issues it proposes. Use once per batch, right after it ends.
context: fork
allowed-tools: Read, Grep, Glob, Bash
model: opus
---

# Skill — `flow-audit`

You audit a batch you did not run, forked with a fresh context
(`${CLAUDE_SKILL_DIR}/audit.md`). A prompt that tells you what happened or what to
conclude is a finding, not evidence.

## Step 1 — Measure

From the project's checkout:

```bash
bash ${CLAUDE_SKILL_DIR}/scripts/batch-ends.sh 3
python3 ${CLAUDE_SKILL_DIR}/scripts/flow-audit.py <start> <end> --previous <previous> --pretty > logs/flow-audit.json
```

`<end>`, `<start>`, `<previous>`: the lines `batch-ends.sh` prints, in that order. With
two lines, drop `--previous`. With one, the first batch, `<start>` is the repository's first
commit (`git rev-list --max-parents=0 HEAD`), with no batch before to compare;
`${CLAUDE_SKILL_DIR}/scripts/flow-audit.py` says what each figure is. If it fails, stop
at once and reply with its message: hand-gathered figures are not comparable. Never wait
for a release or a CI run, never retry and never publish anything: a release is audited from its tag and its
draft (`records.release`: notes, assets), and whether the owner has published it is
never a finding. A
`truncated` list is said beside the oldest figures.

## Step 2 — Read the records

The script has read them into `records` (read the document in parts):

- `pull_requests`: each one merged in the window, with its body, commits, comments and
  reviews — the graded findings are in the body and the comments, beside each CI round's
  report.
- `issues`: those filed, closed or discussed in the window, with their threads — the
  owner's answers are there.
- `batch_audits`: the last two `batch-audit` issues, the audit before among them;
  `open_flow`: the open `flow` issues.

Fetch from GitHub only what they lack: an item whose `cut` names a list GitHub gave in
part, or a record the window does not hold. Then read `${CLAUDE_SKILL_DIR}/audit.md`,
the method the batch was run under (`${CLAUDE_SKILL_DIR}/../../method.md`) and the
project's own rules: the guides `repository.guides` lists (its `guides` setting).

## Step 3 — Count

State a count only when you counted it; otherwise write "not counted".

- What caused each CI round beyond the first: a rebase, a fix after a review or a
  failed check, a cancelled job — from the commits and the comments.
- The defects the reviewers found before merge, each in a few words; the claims a PR
  body rejected with a source; the criticals only CI found; per lane, `lanes`' grades
  beside the audit before's.
- The owner's answers given during the batch, and which the reading before the work
  should have asked earlier.
- Every statement in a guide that a PR shows to be false or contradicted and,
  if the project has a guide that lists the agent's tools, each generic piece against its
  line there.
- Tool failures only where the log has an outcome. A tool only CI runs, or a plugin's
  script, is never logged: its absence there is no data: neither a clean record nor a reason
  to remove it.

What the records cannot show is itself a finding: name it, and where it belonged.

## Step 4 — Judge

The owner's six questions (`audit.md`), each answered with its figure or
"nothing to change". Then each open flow issue: settled by a change of the batch, or
named for `/flow:plan-batch` to propose first. Then the issue to propose — the strongest alone (`audit.md`, Hard points), only
where a figure moved the wrong way, a rule of the method or the project's guides was not
followed, a guide was wrong, or the owner corrected the flow. A rule not followed is
stated as plainly as a figure — who was to do what, which PR shows it, what it
cost — and never softened because the same agent family did the work.

## Step 5 — Post

- The audit, as a comment on the batch's `batch-audit` issue (`gh issue create --label
  batch-audit --title "Batch <dates>"` first if it has none): `## Measured`, each figure
  beside the previous one (`35, was 19`), a "Reading" paragraph of three sentences — what
  the figures say, not what was done — then `## Not in the records`, then `## Left at the
  end`: each of `leftovers` one line, ✅ or what it found, one it could not read said so;
  the owner's Inbox tickets not yet refined apart, no defect. The Project is the one
  `plan-batch.owner` and `.number` name.
- Each settled flow issue: a comment naming the PR that settled it, then closed.
- The proposal, only when no flow issue is open (`/flow:backlog`, its check with `--flow`): a
  `flow` issue from the project's form, Decision left for the owner; the audit comment
  links it. "Nothing to file" is the usual outcome. Into the open flow issue, only a
  finding of its own rule is folded, as evidence; another proposal never is.
- Then empty `logs/usage.log` (local, never committed): its figures are recorded.

Reply with the audit's link and the issues filed. Nothing is committed and no proposal
is applied.

# The batch method

How work moves from a request or an issue to a batch end, for any project that runs
`flow`. The project's own rules document holds what is its alone (its loop, its harness,
its release); where the two disagree on what is here, this file is the rule.

## 1. Who owns what

- **Shared** — the feature and bug issues, each what a user will see; the owner confirms
  its User value and Done when, and approves the batch (§ 2).
- **Owner** — validating a design before anything the user sees changes, where the
  project has a design step.
- **Owner** — publishing a release, outside the agent's run.
- **Agent** — the task issues: every observation, smell and proposal about the code. The
  owner queues from them.
- **Agent** — the same about the workflow itself (checks, waits, tools, the owner's
  part), reported after each batch (§ 6).
- **Agent** — the task, end to end: tests, code, review, merge. No pull request (PR) is
  validated by the owner.
- **Harness** — proving it, mechanically, on every PR. Nothing merges that the
  harness has not passed.

The owner is not the QA: no issue waits for the owner to check by hand that what was
built works. A Done-when clause the agent cannot run becomes a test of the harness, or,
when that test is larger than the issue, a `task` issue that asks for it, and the issue
closes on what the harness proves.

## 2. Issues and the Project

The backlog is the repository's GitHub issues and its Project, never files in git. In
prose an issue is "ticket #123", a PR "PR #123"; a PR says `Closes #123`, so its merge
closes the issue.

### Filing an issue

- **Three kinds, one label each**: `feature` and `bug`, what a user will see (a `feat`, a
  `fix`); `task`, what a user will not (`refactor`, `chore`, an enabler for a feature, a
  change to how the work moves: guides, scripts, recipes, hooks, workflows).
- **From its form** (`.github/ISSUE_TEMPLATE/`), the CLI included: `gh issue create` with
  `--label <kind> --label size:<S|M|L|XL>` and the form's fields as `### <field>`
  sections, every required box ticked (`- [x]`), then `gh project item-add`. Its title
  is one plain sentence stating the observation, no kind prefix; it carries its evidence
  (what was seen, where, a figure or a PR). Before the agent files one, `/flow:backlog`
  checks it fits (§ 3), and the issue gets the coder's mark.
- **Size** (the `size:` label), by facts, not effort — **S**: one PR, one
  layer, nothing from the owner; **M**: any other single PR — several layers,
  a spec, an answer from the owner; **L**: two or three PRs, or mocks or a spec
  interview with the owner; **XL**: a programme, sliced into sub-issues before it is
  queued; its only "Done when": they are closed. The agent sets it on a task; on a feature or a bug
  `/flow:plan-batch` proposes it and the owner confirms it.
- **What waits on the owner** is a comment on the issue and the `needs-owner` label; the
  owner answers in the thread and the label goes once nothing is open. A feature or bug
  the agent files waits in the Inbox, with no comment or `needs-owner`, until the owner
  confirms its User value. Without asking, the agent changes nothing the owner confirmed.
- **A bug is always filed**, even when fixed in the same session: its PR closes
  it. A chat request that is not a bug needs no issue: the PR is its record. An issue
  someone else opens is given its label, its form's fields and its size.
- **A finding about how the work moves** is fixed in the batch or dropped, except the
  one task a batch's report may propose (§ 6): the owner's yes alone creates it, labelled
  `flow` and `owner-asked`, first in the next batch.
- **A finding only another repository can fix** (a plugin's skill or script, a workflow
  the project calls) is an issue on that repository, filed when it is met, with its
  evidence: `gh issue create --repo <owner>/<name>`. The ceiling (§ 3) does not weigh
  it. The plugins' repository is the marketplace's source in `.claude/settings.json`.
- **One issue, one problem**: a gap in a PR's own files is fixed in it. New evidence of
  an open issue's problem is folded into it: written in its body, its size re-labelled,
  on a feature or a bug by asking the owner. Another problem, even on the same screen,
  spec or file, is its own issue (§ 3).
- **A missing test or a spec's wording is no issue**: written with the change it
  concerns, else dropped.
- **A dependency** is GitHub's "blocked by"; the slices of a programme are its
  sub-issues.
- **A gate** an issue carries ("when next touched", "not as a sweep") is honoured, or the
  override is put to the owner — never swept silently. A task the agent files is an
  observation, not a commitment.

### Questions to the owner

- In chat, one question per call (`AskUserQuestion`): what happened, what each option
  changes and costs, the recommended one first; the next waits for its answer.
- **The decision scan** — the questions come before the work: the agent reads the issue
  and the code it names, lists every choice that is the owner's — what a user sees, a
  term, a rule's scope, where a programme stops — and asks each once and at its widest,
  writing the answers into the issue. `/flow:plan-batch` runs it while refining; the run
  asks what is still open before its branch exists.
- **Banked** — a question is asked alone only where the options differ in cost, risk or
  what is seen; a trivial one is the agent's. A choice where one option keeps what a user
  sees today is not asked: it is taken and stated in the PR.
- During the work, a question remains right for what the reading could not show — a
  reviewer's finding, a failing machine, a behaviour found in the code: ask, never guess.

### The Project — Status and Batch

- **Status**: Inbox (filed) → Ready → Queued (in the batch) → In progress (its branch
  exists) → In review (a PR is linked) → Done (closed). GitHub sets the last
  two.
- **Each status adds to the one before.** Inbox: its kind label, on the Project. Ready, a
  candidate for a batch: its form's fields written, its `size:` label set, its observation
  still true in the code, no `needs-owner`; a feature or bug whose User value, Done when
  and size the owner confirmed, its Design and Spec `none`, `needed` or `validated`; an XL sliced, its first slice Ready, the parent in the
  Inbox. Queued: the decision scan answered on the issue, what it depends on done or
  queued before it.
- **At the batch's start**, before any item starts, the project's design and spec steps,
  if it has them, run for the whole batch: the mocks validated together, then the specs,
  which name the mocks' states and messages. An item not validated there goes back to
  Ready.
- **Going back**: a `needs-owner` question opened on a Ready item sends it to the Inbox; a
  Queued item not shipped at the batch's end goes back to Ready.
- **A batch** is the Queued items in row order, their Batch field its date.
  `/flow:plan-batch` proposes it in chat; the owner's yes sets Batch, order and Status,
  and nothing else makes an item Queued, except a slice split off an item during its run
  (its own issue, Queued in the same Batch right after its parent; it is the item, not an
  addition). A cut during a batch is the owner's.
- **What enters**: the Ready items by priority, highest first, where the project marks
  one; an item much alike one that enters (the same files, the same screen) comes with it.
- **Sized by its work**, not its number of items: the sum of the proposal's sizes
  (§ 3's weights) stops around `plan-batch.target`, else at what the last batches merged,
  both figures said. With fewer useful items, it takes all and adds none. The size the owner asks for a batch wins. A programme enters as its first slice.
- **The order**: first what the owner asked for next; then by kind: dependency updates
  and the tasks on the harness or on how the work moves, which serve the rest of the
  batch; bugs, ahead of any cut; other tasks; features. Inside a kind: an item with an
  open PR first; a dependency before what depends on it; items that touch the same files
  side by side, one prepared on the other; small fixes a user notices early.
- **Nothing open is passed over**: every open issue and every open Dependabot PR
  is on the Project, queued or named as left out with its reason.
- Each queued size is checked against the code before the branch (a feature's or a bug's
  as a question to the owner); one that changes during the work is written before
  closure.

## 3. The backlog ceiling

The open backlog is weighed by size: S 1, M 2, L 4, XL 8, no size 2; a parent and a
`batch-audit` issue 0. The ceiling binds the coding agent alone; it
marks every issue it files (`agent-filed`, or `backlog.coder_mark`).

- The ceiling is the backlog at the last batch end, raised by the owner's issues (every
  one without the coder's mark, and the coder's marked `owner-asked`) and by the waived
  ones (`security`, `data-loss`, `flaky`, or `backlog.waived`), which are always filed.
- **A healthy size** (`backlog.target`, optional): at or under it the agent files up to
  it; over it the ceiling only lets the backlog shrink back. Before the first batch end
  only the target holds; with no target every issue fits.
- An issue that does not fit, an audit's proposal included, is dropped, when not
  important; else put to the owner. Never filed anyway.

## 4. Budget and stop rules

- One task, one run, a budget of wall clock (three hours unless the project's rules say
  otherwise); a wait for a usage limit to reset is not the task's time. Over budget →
  open question "larger than estimated: split?", stop.
- A gate fails → read its log. If the log shows the cause, fix it. If not, the next push
  adds observation and makes the failure cheap to reproduce, never a fix.
- The same gate failing three times on one task → open question, stop.
- A test that fails for a reason the change cannot explain is flaky. It is never accepted,
  by a re-run or a skip: a `task` issue labelled `flaky` is filed with the failure
  text and the run's link, and its own PR fixes the cause, proves the fix by
  repeated runs where the test failed (in CI if it failed there), and closes the issue
  before the task goes on.
- **Never:**
  - do what the project's core rules forbid;
  - change the batch without the owner's yes, except by a slice (§ 2);
  - push to the project's `main`;
  - force-push, except the push or landing script, on the task's own branch, with lease,
    after a fold or rebase;
  - publish a release (cutting it is the agent's);
  - edit `.claude/settings.json`: the owner edits it; the agent commits that edit
    through a PR.

  A repository that holds only specs, mocks or notes, no code and nothing shipped from it,
  is not the project's: its `main` takes a push.

## 5. How a batch ends

Every batch ends alike: the project's batch-end checks, the batch tag, its flow audit,
and last the closing brief. The checks' findings are the owner's list: a yes files
the issue (`owner-asked`); a waived one (§ 3) is filed at once.
Except a security issue that puts users at
risk: it is a `bug` issue put to the owner, worked before the batch ends,
checked again on what it changed.

- **The agent closes a batch with an annotated `batch/<date>` tag.** It publishes nothing, and its
  closing brief says what release is due.
- **A release is its own step, on the owner's word**, whenever the owner chooses: a
  batch never cuts one. Once the workflow runs of `main`'s head are green, the agent
  cuts it from every `feat` and `fix` since the last release: the `v*` tag and its draft
  release, with its notes. It says everything is made except the publishing, naming the
  draft and the runs. The owner publishes it, outside the run.
- **A release the owner holds** (a known vulnerability in what ships) is not cut: the
  vulnerability's issue is queued first in the next batch.

## 6. The flow audit

After a batch ends, `/flow:flow-audit` audits it once, on its `batch-audit` issue, and
closes the earlier ones still open. That issue holds the batch's report, in this order: the figures beside the batch before's,
the open questions, the issues filed on another repository (§ 2), and at most one task
proposed for the next batch.

That task says what was observed, with its evidence — a count, a duration, a PR — then
what it proposes, what it costs and what it protects. A change that buys speed says what
it risks; one that buys safety says what it costs. Without the owner's yes it is
dropped; the next audit says if the problem came back.

## 7. Conventions

- **Tools the flow needs** are added for good — a script with its tests, a recipe —
  never rewritten in a session's scratch folder.
- **The usage log** (optional): `logs/usage.log`, local, never committed, one line per
  run of a project script or recipe, emptied once its figures are in the batch's audit
  (its format: `audit.md`, What the project provides). Nothing is logged in CI. Skills
  and agents are counted from the session's transcript.
- **Plain language** (ISO 24495-1) in every document, issue and PR: one term
  per thing, a sentence understood on first reading, an exception stated as `except`.
- **Branches** `<type>/123-slug`, the issue's number leading the slug, or `<type>/slug`,
  off a fresh `main`; `<type>` is the conventional commit type the change will carry.
- **The ceremony**: a task lands on `main` only through a PR whose checks are
  all green; a docs or flow change too.

## What the project provides

The checklist `/flow:init` sets up.

- **A repository** on GitHub, a checkout with `origin`, and `gh` signed in with the
  `project` scope.
- **The flow's labels**:
  - `feature`, `bug`, `task` — the three kinds (§ 2), one per issue;
  - `flow` — the task a batch's report led to (§ 2), beside its kind;
  - `size:S`, `size:M`, `size:L`, `size:XL` — the size (§ 2), weighed by the ceiling;
  - `needs-owner` — a question is open for the owner;
  - `batch-audit` — the issue that holds a batch's audit, no work;
  - `agent-filed` — the coding agent filed it (`backlog.coder_mark` renames it);
  - `owner-asked` — the agent filed it because the owner asked, so it raises the ceiling;
  - `security`, `data-loss`, `flaky` — always filed, raises the ceiling (`backlog.waived`
    replaces the list).

  Any other label (a roadmap stage, a priority, a design marker) is the project's own:
  the flow pieces never require nor remove it; `/flow:plan-batch` shows it, and reads a
  priority (§ 2).
- **A GitHub Project** with fields **Status** — single select `Inbox`, `Ready`,
  `Queued`, `In progress`, `In review`, `Done`, its workflows setting Inbox on an added
  item, In review on a linked PR, Done on close or merge — and **Batch**, the batch's date.
- **Issue forms** in `.github/ISSUE_TEMPLATE/`, each adding its kind's label and the
  Project, blank issues off, each with the fields of `/flow:init`'s template. A form may add the
  project's own field, such as a no-private-data checkbox.
- **Tags**, annotated: `batch/<date>` a batch's end, `v*` a release.
- **A CI workflow** that runs on every push of a PR (`Quality` unless
  `flow-audit.round_workflow` names another): its runs count the CI rounds.
- **`logs/`**, gitignored; `logs/usage.log` optional (§ 7).
- **`.claude/daneel.json`**, the project's own part, one key per piece:
  - `plan-batch.owner`, `plan-batch.number` — the Project's owner and number, and
    optionally `plan-batch.workflow` — the project's rules document, its additions to this
    method — and `plan-batch.target`, a batch's size in points (§ 2);
  - `backlog.coder_mark`, `backlog.waived`, `backlog.target` — optional (§ 3);
  - `flow-audit.round_workflow`, `.commit_types`, `.guides`, `.records`, `.path_roots` —
    optional, each replacing its default (`audit.md`).

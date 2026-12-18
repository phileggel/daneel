# The loop — the apps' method

`${CLAUDE_PLUGIN_ROOT}` is the folder holding this file.

How a task moves through a Tauri + React app that runs `app` beside `flow`. The batch
around it is `flow`'s method, `${CLAUDE_PLUGIN_ROOT}/method.md`. The project's rules
document names what is its own: its harness checks, its rules documents and IDs, where its
mocks live, its release steps.

## 1. One run, one task

A task — a Queued item (`/app:run-entry` with no argument), an issue the owner names, or a chat
request (its record is the PR body) — lands on `main` through a PR
with every check green, merged by run-entry's `merge.py`.

1. **Pick and brief.** The questions come first (the method's decision scan), with two
   readings the code an issue changes does not show:
   - for an issue that changes what an interface can do, the sentences that list what it
     can do (the strings, the specs, the `README.md`): one that would say less than what
     is allowed is a question;
   - for every record the issue writes, the ADRs that name it: a Done when that stands
     against one is a question.
2. **The gates** (§ 2), before any branch exists. Then the
   opening brief states Task, Scope, Design, Touching; the branch is made and the item
   moves to In progress.
3. **Acceptance first.** Each Done-when clause becomes a failing test in the layers the
   project's test rules ask for (Rust for logic, E2E for what a user does); one no test
   can prove, as a guide's wording, is closed by its diff. Test names carry the issue number or
   the spec rule. Each scenario the task's spec change adds or changes (§ 2) becomes one,
   its name carrying the scenario's ID. A new or changed command updates its contract.
   Confirm red.
   A fault met in production: the input that shows it is asked for before any fix is
   designed — a log says what failed, not why — and a failing test that reproduces it is
   the fix's acceptance test; when the input holds private data, the agent says what it
   needs from it and how little.
4. **Implement** to green, the right way (§ 4).
5. **Self-check:** the scoped recipes while working, then the project's harness recipe
   (§ 3). A run is judged by its exit code, never by a line picked out of its output.
6. **Self-review:** the reviewer lanes the diff needs (§ 5), again on the fixes until no
   🔴 remains.
7. **Evidence:** `/app:visual-proof` for every changed component.
8. **PR**, opened for the record, not for approval. Body under 20 lines: `Closes #123`,
   the task, each Done-when clause with the test that proves it and where it was seen red
   (or why it could not be), findings that changed something, issues filed, screenshots.
   The commit title is the changelog line.
9. **Closure**, in the same PR before it merges: what the task met and did not fix is
   folded or filed; the architecture document if a module appeared. A coverage floor is
   the owner's: the agent never moves it.
10. **Merge:** run-entry's `watch-pr.py` waits for the checks; each lane's newest comment,
    green or not, is read and its findings graded (§ 5); then `merge.py`, which folds
    `fixup!` commits. The closing brief says what changed for the user, what the project
    gained, and the coverage measured beside each floor.

## 2. Design proposal

Before any change to what the user sees — a new screen, a moved or added control, a
changed layout or wording pattern — the agent renders mocks of the target state with the
real components and tokens (`/app:design-proposal`): `{id}-{light|dark}-{state}.png` plus
a note, posted on the issue; an issue whose design needs a mock carries
`mock`. Nothing is built before the owner's yes. The mocks show invented data only and
never reach `main`; the PR's visual proofs are the record.

A change to a spec has the same gate, `/app:spec-proposal`, before any branch exists. The
owner accepts the change's scenarios: whole situations and what the user sees. A rule is
written only for what the scenarios and the mock leave open, and `app:spec-reviewer`
answers for the rules. Where two disagree, the scenario and the mock win over the rule,
the rule over the code: what is wrong is changed at the gate first, never aligned on the
code. With `spec-proposal.repo`, the ticket's Spec then `validated`. Nothing else changes
a spec: a missing rule or scenario returns to the gate.

How the software is cut has its gate too, `/app:software-design`: for a feature, a
refactor that splits a file, or a task that changes a file over its ceiling, the owner
sees where the code goes (the paths that receive it, their sizes and themes, what is
created) and reads no code. What is settled is a comment on the issue; the code is its
only record. While coding, a folder that comment does not name is not created: the task
stops and the agent asks. A file over its ceiling that it does not name, as in a task run
outside a batch: `size-check.py`'s failure says how to go on.

The gates run for the whole batch at its start (`/app:run-batch` Step 2): the mocks, the
specs, then the software design.

## 3. The harness

The harness recipe (`just {harness}`, `run-entry.recipes.harness`) runs it locally,
scoped to the layers the branch touched. The same checks are required on every PR
(`required-checks.json` at the root) and CI runs on every push to `main`. The
git hooks run only fast checks for the same scope; nothing is run by hand before a commit
or a push. Every app's harness holds at least:

- lint, format, types and build;
- architecture rules, today's debt frozen in `arch-allowlist.json`, which only shrinks;
- unit and integration tests, with coverage for the layers touched;
- coverage floors (`coverage-gates.json`), logic code only, set by the owner alone; a
  file leaves the measure only when generated or holding no logic, never to reach a
  number;
- E2E on the real app, every PR that touches code;
- the reviewers (`review.yml`), one check per lane the diff touches, any 🔴 failing;
- commit hygiene: a conventional title, no trailer;
- dependency advisories (`security-audit.yml`), weekly;
- the merge guard: run-entry's `merge.py`, every required check green and every CI 🔴
  and 🟡 graded.

## 4. The right way to code

Before a test or a line of code, read together the common rules of each layer the task
touches, in `${CLAUDE_PLUGIN_ROOT}/rules/`: `backend.md` and `tests.md` for Rust,
`frontend.md` and `tests.md` for `src/`, `e2e.md` for an E2E test. Then the project's
code rules (`review.rules`), which win where they differ.

- **Logic in Rust, the frontend renders** (FE-5). Logic that lands in the frontend is a
  harness failure, not a style remark.
- **Gold layouts** for new code (the code rules' gold rules); bit by bit for existing code (§ 6).
- **Ubiquitous language** in every identifier (`review.glossary`).
- **No private data** in logs, commits, fixtures or PR text.
- **Surgical:** touch the file set the task needs; boyscout inside it, never beyond.
- **Read the gold first.** Before changing a pattern with a named reference, read it; it
  wins over the design in mind.
- **Check the ADRs before writing "cannot".** Before stating that something cannot be
  done, grep the ADRs: a solved constraint is recorded there.
- **A moved or removed symbol** is searched by its bare name and by every re-export, not its
  canonical path alone.

## 5. Reviewers and the triage policy

Before the PR, run exactly the lanes this plugin's scripts print:

    bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh files | bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh

and again on every fix before its push, until no 🔴 remains: a file edited in answer
to a finding goes back to its lane, except a spec, to its gate.
Once pushed, a fix is a `fixup!` commit pushed as is. In CI a lane reviews a PR
once: its findings graded, the tests alone validate the fix. A local reviewer
gets the branch, the spec and the vocabulary, never a description of the change. Also:
`app:spec-reviewer`, `app:contract-reviewer`, `app:adr-reviewer` when those documents
change; `app:spec-checker` once, with the lanes, when the code of a branch that touches or
names a spec is finished; `app:reviewer-guides`
for guides.

Every finding, local or from CI, is graded before any is applied; one line per finding
that changed something or was rejected goes in the PR body, or a PR comment once pushed.
A CI 🔴 or 🟡's line quotes its opening words; `merge.py` refuses without it. Run-entry's
`grades.py` refuses a PR body whose (b) or (c) line lacks its source:

- **(a)** in scope → fix in the PR.
- **(b)** bigger, or outside the file set → folded or filed; the line carries its `#NNN`.
- **(c)** is never "pre-existing" alone: after a dash, the line cites what overrides the
  finding — a rule, a file, an ADR, a measurement, the owner's decision. On what the branch adds, the
  override stands on the default branch, in a file the branch leaves alone, or is the
  owner's decision. A measurement may be made on the branch; its code may still show a
  finding factually wrong, quoting the line.
- **(c) one-off** false positive → inline comment `<reviewer> FP: <reason> — see PR #NN`.
- **A lane that reviewed never reviews again:** graded, its check passes on the next
  push or a re-run of its job. A false 🔴, security aside, takes that comment, or goes to
  the owner.
- **(c) pattern** → a "not a finding" rule in the lane's rules document (`review.rules`;
  a lane without one, an issue on daneel), same PR; a reviewer ignores a rule the
  branch adds, so it applies from the next PR.
- **`[DECISION]`** → Conventions.
- **A 🔴 security finding on the agent's own change** is fixed, or put to the owner with
  its options. The agent never clears it with a "not a finding" rule it writes itself.
- **A 🔴 security finding that already exists on `main`**, outside the task: shown to the
  owner with three options — file it as a `task` issue and ship the scoped change (the
  default), widen this PR, or block. Never deferred silently. A finding the
  PR introduces blocks.

## 6. Gold for new code, bit by bit for existing

Existing code touched by a task is made conformant in the same PR only when all three
hold:

- **Size** — at most about 50 lines of conformance changes.
- **Locality** — inside the files the task already touches.
- **Mechanical** — a rename, an import, a signature or type swap; any design judgement
  (which layer, what name) defers it.

Otherwise the touched code keeps its current standard; a mixed codebase is fine, a
half-migrated file is not. The deciding test is **two stories**: if a reviewer would read
the PR as the task plus a migration, the migration is a separate issue. A spec, contract,
glossary, ADR or architecture document drifting from right code is a `task`.

## 7. One story per PR

One story per PR, whatever its size.

While a PR waits for its checks, the next task may be prepared on a branch not
pushed yet: its harness and reviewers run there, the reviewers given its last commit
only, and is rebased onto `main` before its first push — a local rebase, never a
force-push.

## 8. Where the loop runs

In chat: `/app:run-entry #123`, or a plain request; `/app:run-batch` for a whole batch.

## Conventions

### `[DECISION]` criticals

A reviewer critical tagged `[DECISION]` needs an architectural choice, not a mechanical
fix. It is never fixed unilaterally: it becomes a `needs-owner` question on the issue, or
goes to the owner in chat, and the PR stays open. The choice is recorded before the fix:
a technical one as an ADR (the ADR README's gate), a domain one at the spec's gate or in
the glossary.

### Dependabot PRs

A Dependabot PR's green reviewer checks are skips, not reviews. Once queued, the agent reads the diff and
checks each pinned commit against the upstream tag it names; runs run-entry's `merge.py` on its
branch, so the rebase and push are the agent's and CI runs the reviewers for real; grades
that review (a warning is not merged past); and runs `merge.py` again once every check
is green.

### Batch sweep

Before a batch ends, run in `batch-sweep` mode the lanes this prints:

    git diff --name-only <tag>...HEAD | bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh

`<tag>` the last batch end (`git describe --tags --abbrev=0 --match 'v*' --match 'batch/*'`), plus
`reviewer-security`, which reads the whole command surface. With no batch end yet, the
first batch's sweep reads the whole repository, each lane told `first batch`
(`protocol.md` § Modes):

    git ls-files | bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh

Each lane's `## Files read` goes into the closing brief. Then the dead code:

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/dead-code.py

Exit 1: each line is a finding; a kept item is named in `dead-code.keep`, with why. Exit 2:
it could not run; say why.
What they find is folded or filed, not fixed in the batch, except in the method's user-risk
case; a finding not critical and older than the batch is filed and reported, not asked
(§ 5 keeps a 🔴 security finding for the owner). Items the owner adds after it get a
second sweep before the batch ends, on what merged since (`<tag>` the commit the first
read up to).

### Shell calls

Every shell call is one command that a line of the skill's `allowed-tools` or of the
project's allow list (`.claude/settings.json`) names, so it asks for no permission in
chat and a reviewer's session in CI does not refuse it:

- no `cd … &&`, no `&&`, `||`, `;` or `$(...)` chain, in a prompt as in a call (the allow
  list matches a literal prefix): `git -C <path>` reaches another directory, a multi-line
  edit goes through `python3 - <<'EOF'`, more logic into a script by name;
- a message or a body goes in a file (`gh pr create --body-file`), never on the command
  line;
- calls that depend on each other run one after another, never in one parallel batch:
  the first failure cancels the rest;
- an empty result is read as a result, not probed again with `echo` or `pwd`;
- a command the deny list refuses is never respelled to get past it;
- a command the list lacks is named to the owner, who adds it; the agent does not.

# The loop — the apps' method

`${CLAUDE_PLUGIN_ROOT}` is the folder holding this file.

How a task moves through a Tauri + React app that runs `app` beside `flow`. The batch
around it is `flow`'s method, `${CLAUDE_PLUGIN_ROOT}/method.md`. The project's rules
document names what is its own: its harness checks, its rules documents and IDs, where its
mocks live, its release steps.

## 1. One run, one task

A task — a Queued item, an issue the owner names, or a chat request (its record is the
PR body) — lands on `main` through a PR with every check green. `/app:run-entry` holds
its steps, in order, with their commands. Here, what the skill does not state:

- **The questions** come first (the method's decision scan), with two readings the code
  an issue changes does not show:
  - for an issue that changes what an interface can do, the sentences that list what it
    can do (the strings, the specs, the `README.md`): one that would say less than what
    is allowed is a question;
  - for every record the issue writes, the ADRs that name it: a Done when that stands
    against one is a question.
- **Acceptance.** A Done-when clause's failing test is in the layer the project's test
  rules ask for (Rust for logic, E2E for what a user does); a clause no test can prove,
  as a guide's wording, is closed by its diff. Test names carry the issue number or the
  spec rule. Each scenario the task's spec change adds or changes (§ 2) becomes a test,
  its name carrying the scenario's ID.
- **A fault met in production:** the input that shows it is asked for before any fix is
  designed, and a failing test that reproduces it is
  the fix's acceptance test; when the input holds private data, the agent says what it
  needs from it and how little.
- **Self-check:** the scoped recipes while working, then the harness (§ 3). A run is
  judged by its exit code, never by a line picked out of its output.
- **The PR** is opened for the record, not for approval. Body:
  `Closes #123`, the task, where its code went, each Done-when clause with its test's name
  in backticks and where it was `seen red` (or `no test — <why>`), findings that changed something, issues
  filed, screenshots. The commit title is the changelog line.
- **The closing brief** says what changed for the user, what the project gained, and
  the coverage measured beside each floor.

## 2. The gates

Before any change to what the user sees — a new screen, a moved or added control, a
changed layout or wording pattern — the agent renders mocks of the target state with the
real components and tokens (`/app:design-proposal`), posted on the issue; an issue whose
design needs a mock carries `mock`. Nothing is built before the owner's yes. The mocks show invented data only and
never reach `main`; the PR's visual proofs are the record.

A change to a spec has the same gate, `/app:spec-proposal`, before any branch exists. The
owner accepts the change's scenarios: whole situations and what the user sees. A rule is
written only for what the scenarios and the mock leave open, and `app:spec-reviewer`
answers for the rules. Where two disagree, the scenario and the mock win over the rule,
the rule over the code. With `spec-proposal.repo`, the ticket's Spec then `validated`.
In the task, a rule changes only to say what a validated scenario or the mock shows
(`/app:spec-proposal`), never to match the code; any other change returns to the gate.

How the software is cut has its gate, `/app:software-design`: for a task its Step 2
names, the owner sees where the code goes (the paths receiving it, their sizes and
themes, what is created) and reads no code. What is settled: a comment on the issue, the
code its only record.
While coding, a new source folder the comment does not name is asked first; a file over
its ceiling, only where `size-check.py` says to stop. A new file in a folder it names is
the agent's.

A rule of a rules document (`review.rules`, the spec's aside) and an ADR have their gate
too: one created or removed, a line added to what is not a finding included, lands only
on the owner's yes, given on its page (`/app:run-entry` Step 9). A rule's changed text
stops nothing: the batch's end shows it, before and after.

## 3. The harness

The harness recipe (`just {harness}`, `run-entry.recipes.harness`) runs it locally,
scoped to the layers the branch touched. The same checks are required on every PR
(`required-checks.json` at the root) and CI runs on every push to `main`. The
git hooks run only fast checks for the same scope: before a commit or a push, run by hand
only what `/app:run-entry` names. Every app's harness holds at least:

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
- the merge guard: run-entry's `merge.py`: required checks green, `main` not red, each
  CI 🔴/🟡 finding graded.

## 4. The right way to code

Before a test or a line of code, read together the common rules of each layer the task
touches, in `${CLAUDE_PLUGIN_ROOT}/rules/`: `backend.md` and `tests.md` for Rust,
`frontend.md` and `tests.md` for `src/`, `e2e.md` for an E2E test. Then the project's
code rules (`review.rules`), which win where they differ.

- **Logic in Rust, the frontend renders** (FE-5).
- **Gold layouts** for new code (the code rules' gold rules); bit by bit for existing (§ 6).
- **Ubiquitous language** in every identifier (`review.glossary`).
- **No private data** in logs, commits, fixtures or PR text.
- **Surgical:** touch the file set the task needs; boyscout inside it, never beyond.
- **Read the gold first**: a pattern's named reference wins over the design in mind.
- **Check the ADRs before writing "cannot"**: a solved constraint is recorded there.
- **A moved or removed symbol** is searched by its bare name and by every re-export, not its
  canonical path alone.

## 5. Reviewers and the triage policy

The lanes (`/app:run-entry` Step 6) run before the PR, and again on every fix before its
push, until no 🔴 remains: a file edited in answer to a finding goes back to its lane,
except a spec, to its gate.
A fix is a `fixup!` commit, which `push.py` folds, except on a pushed one-commit branch. In CI a lane reviews a PR
once: its findings graded, the tests alone validate the fix. A local reviewer
gets the branch, the spec and the vocabulary, never a description of the change.

Every finding, local or from CI, is graded before any is applied; one line per finding
that changed something or was rejected goes in the PR body, or a PR comment once pushed.
A CI 🔴 or 🟡's line quotes its opening words; `merge.py` refuses without it; a 🔵 blocks nothing. Run-entry's
`grades.py` refuses a PR body whose (b) or (c) line lacks its source:

- **(a)** in scope → fix in the PR.
- **(b)** bigger, or outside the file set → folded or filed (its `#NNN`), or
  `dropped — <why>`.
- **(c)** is never "pre-existing" alone: after a dash, the line cites what overrides the
  finding — a rule, a file, an ADR, a measurement, the owner's decision. On what the branch adds, the
  override stands on the default branch, in a file the branch leaves alone, or is the
  owner's decision. A measurement may be made on the branch; its code may still show a
  finding factually wrong, quoting the line.
- **(c) one-off** false positive → inline comment `<reviewer> FP: <reason> — see PR #NN`.
- **In CI**, once graded, a lane's check passes on the next push or a re-run of its job. A false
  🔴, security aside: its grade, then the re-run. A 🔵's fix, or the `FP` comment of a false
  finding, goes in only with another push.
- **(c) pattern** → a "not a finding" rule in the lane's rules document (`review.rules`;
  a lane without one, an issue on daneel), at its gate (§ 2); until the owner's yes,
  (c) one-off. A reviewer ignores a rule the branch adds, so it applies from the next PR.
- **`[DECISION]`** → the owner's (§ Conventions).
- **A 🔴 security finding on the agent's own change** is fixed, or put to the owner with
  its options. The agent never clears it with a "not a finding" rule it writes itself.
- **A 🔴 security finding that already exists on `main`**, outside the task: shown to the
  owner with three options — file it as a `task` issue and ship the scoped change (the
  default), widen this PR, or block. A finding the
  PR introduces blocks.

## 6. Gold for new code, bit by bit for existing

Existing code touched by a task is made conformant in the same PR only when all three
hold:

- **Size** — at most about 50 lines of conformance changes.
- **Locality** — inside the files the task already touches.
- **Mechanical** — a rename, an import, a signature or type swap; any design judgement
  defers it.

Else touched code keeps its current standard; a mixed codebase is fine, a
half-migrated file is not. The deciding test is **two stories**: if a reviewer would read
the PR as the task plus a migration, the migration is a separate issue.

A document that differs from the code is settled in the task, never filed: an
ADR, the glossary or a validated scenario wins; a
rule follows § 2; the architecture document follows the code.

## 7. One story per PR

Whatever its size.

While a PR waits for its checks, the next task may be prepared on a local branch: its
harness and reviewers run there, the reviewers on its last commit only. `push.py` holds
its first push beside an open PR; the agent never force-pushes.

## 8. Where the loop runs

In chat: `/app:run-entry #123`, or a plain request; `/app:run-batch` for a batch.

## Conventions

### `[DECISION]` criticals

A reviewer critical tagged `[DECISION]` needs an architectural choice, not a mechanical
fix. It is never fixed unilaterally: it becomes a `needs-owner` question on the issue, or
goes to the owner in chat, and the PR stays open. The choice is recorded before the fix:
a technical one as an ADR (§ 2's gate and the ADR README's), a domain one at the spec's
gate or in the glossary.

### Dependabot PRs

A Dependabot PR's green reviewer checks are skips, not reviews. Once queued, the agent reads the diff and
checks each pinned commit against the upstream tag it names; runs run-entry's `merge.py` on its
branch. When it rebases, its push runs the reviewers: grade that review (a warning is
not merged past), then `merge.py` again once green. When the branch is already current,
no lane runs: that reading is the review, and a fault it finds goes to the owner before
`merge.py`.

### Batch sweep

Before a batch ends, run in `batch-sweep` mode the lanes this prints:

    git diff --name-only <tag>...HEAD | bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh

`<tag>` the last batch end (`git describe --tags --abbrev=0 --match 'batch/*'`, else `--match 'v*'`), plus
`reviewer-security`, which reads the whole command surface. With neither, the
first batch's sweep reads the whole repository, each lane told `first batch`
(`protocol.md` § Modes):

    git ls-files | bash ${CLAUDE_PLUGIN_ROOT}/scripts/review-lanes.sh

Then the dead code:

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/dead-code.py

Exit 1: each line is a finding; a kept item is named in `dead-code.keep`, with why. Exit 2:
it could not run; say why.
What they find is listed for the owner, not fixed: each with evidence and a verdict
(file, fold, or drop and why), bugs first; no missing test or spec's wording. Except (method
§ 5): users at risk; a waived finding, filed at once. Listed with them: what the batch's
PRs left for the owner (finding or task), each with its PR. Each line is challenged first:
read where it points, run where cheap. Items the owner adds after the
sweep get a second, on what merged since (`<tag>` the commit the first
read up to).

The batch's `batch-audit` issue opens with the sweep's record: each lane run, its
`## Files read`, each finding with its place and its verdict, and `dead-code.py`'s exit.

### Shell calls

Every shell call is one command that a line of the skill's `allowed-tools` or of the
project's allow list (`.claude/settings.json`) names:

- no `cd … &&`, `&&`, `||`, `;` or `$(...)` chain, in a prompt as in a call (the allow
  list matches a literal prefix): `git -C <path>` reaches another directory, a multi-line
  edit goes through `python3 - <<'EOF'`, more logic into a script;
- a message or a body goes in a file (`gh pr create --body-file`), never on the command
  line;
- calls that depend on each other run one after another, never in one parallel batch:
  the first failure cancels the rest;
- a command the deny list refuses is never respelled to get past it;
- a command the list lacks is named to the owner, who adds it; the agent does not.

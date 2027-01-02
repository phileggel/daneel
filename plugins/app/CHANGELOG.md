# Changelog — app

What a project must act on when it takes a new version of this plugin.

## Unreleased

- `arch-check.py` decides BE-5, and `app:reviewer-backend` no longer judges it: a function, a
  type, a constant or a module that is `pub` and that no file outside the crate uses, neither a flow test
  nor `main.rs` nor a tool of `src-tauri/`. To take it: what the base branch has stays, a new one fails the
  check. Make it `pub(crate)`, its `pub use` too. `unreachable_pub` may stay: it sees a part
  of the same.
- The reviewers keep what the scripts do not see, and three checks see more. `arch-check.py`
  reads an assertion over several lines, and the `_err` forms (TE-12); it also reads the tests of
  a use case, which name no other use case (BE-3). `infra-check.py` asks an encoding of
  `read_text()` and `write_text()`. `app:reviewer-backend` judges BE-19 and TE-8 beyond what
  the script finds: a concrete adapter that is no repository, tests left in another file than
  their code's. To take it: what the base branch has stays, a new place fails the check. A flow that
  needs two use cases is tested in `src-tauri/tests/`.

- `app:reviewer-arch` is gone (#482). Its rules on contexts, the domain, writes and events go
  to `app:reviewer-backend`; the chain from a component to its gateway goes to
  `app:reviewer-frontend`; each checks the accepted ADRs, dead code and the English of its own files. To
  take it: remove `arch` from your review workflow's matrix, `reviewer-arch` from
  `required-checks.json` and from the branch's required checks, and `arch` from
  `review.rules` and `review.lanes` in `.claude/daneel.json` (`review.lanes.arch` is now an
  error). Move the documents `review.rules.arch` lists to `review.rules.backend` and
  `review.rules.frontend`.
- The document and migration reviewers leave more to their scripts (#488). `sql-check.py`:
  a new `name`, `created_at` or `status` that may be null. `spec-check.py lint`: a rule's title and scope (`--scopes`). `adr-check.py`:
  the title line, the sections, the numbering and the statuses (`--sections`, `--statuses`).
  `guides-check.py` is new: the path, the link or the `just` recipe that a guide names and
  the project does not have. To take it: nothing to do; the reviewer reads the spec and the
  ADR README and gives the script what they define.
- `security-check.py` is new, and `checks.py` runs it (#487): a call that runs text as code
  or HTML, a secret by its form, a committed `.env`, a capability that opens every program
  or every host. `arch-check.py` takes BE-7 (`deny_unknown_fields`), EE-3, EE-5, and what the
  code spells of EE-1 and EE-2. `app:reviewer-security`, `app:reviewer-backend` and
  `app:reviewer-e2e` no longer judge them. What the base branch has stays. To take it: call
  `actions/checks` from a job that is required. A key in a test fixture goes under
  `security-check.exempt` in `.claude/daneel.json`.
- `arch-check.py` decides more, and the reviewers no longer judge it (#486): a context
  without its three folders (BE-1); a use case that imports one context only (BE-3); an
  `allow(clippy::…)` with no reason (BE-40); an event the frontend emits (FE-15); a literal
  text between two tags (FE-17); a key that a language lacks, or that nothing uses (FE-18); a
  raw colour, or a `style` whose values never change (FE-22). What the base branch has stays.
  To take it: a page that is no part of the application, such as a showcase of the design
  system, goes under `arch-check.exempt` for FE-17; a project whose contexts have another
  layout puts them there for BE-1.
- `infra-check.py` is new, and `checks.py` runs it (#485): it decides what was mechanical in
  `app:reviewer-infra`, which no longer judges it. Its header lists the checks: actions at a
  commit, `timeout-minutes`, the checkout's token where an agent runs, `shell:` on Windows,
  required checks with no job, wide allow entries, compound shell in a prompt, script
  headers, `open()` with no encoding, one version, the bundle, wide capabilities. What the
  base branch has stays; a new place fails the check, where some were only a 🟡.
  To take it: call `actions/checks` from a job that is required; a project without it has no
  check of these in CI. An action the project lets go unpinned goes
  under `infra-check.unpinned` in `.claude/daneel.json`, no longer in its infra rules: the
  list replaces the default, so keep `actions/*` and `github/*` in it.
- No reviewer judges a rule that one of this plugin's scripts decides whole (#484): BE-2,
  BE-26, BE-33, BE-36, FE-6, FE-27, TE-12 and TE-16. Of a rule a script decides in
  part, the rule says which (`arch-check, for the import`) and the reviewer judges the rest.
  Before, a reviewer judged these rules until the project ran the script. To take it: call
  `actions/checks` from a job that is required; a project without it has no check of these
  rules in CI, except BE-26, which `app:reviewer-sql` still reports from `sql-check.py`.
- `arch-check.py` reads the whole of these rules (#484): a file outside a context that names
  a module inside it (BE-2); a test file with another name than its file's, or declared
  before code (TE-8); an `anyhow::Result` or an `anyhow::Error` that an `api.rs` returns (BE-8). To take it: a place of the base branch
  stays, a new one fails the check.
- A new common rule, FE-29 (#470): the button that sends a form stays active except while
  the form is being sent, and a refusal shows every field to correct at once, each under its
  field. BE-21 adds that a refusal of typed fields names every invalid one in one answer.
  To take it: list in your frontend rules the forms that do not follow yet; each follows
  when a task changes it. A rule of your own that says the same keeps only that list.
- `rules/frontend.md` and `rules/backend.md` say some sentences in fewer words, to make room
  for FE-29 (#470). No other rule changes. To take it: nothing.
- A rule of a spec says what must be true, never how the code does it (#465):
  `/app:spec-proposal` writes it so, and `app:spec-reviewer` reports a 🟡 on one that names a
  class, a function, a component or an event. It no longer asks for an event's name.
  To take it: nothing at once; an older rule is reworded when a task changes it.
- The batch sweep also lists what the batch's pull requests left for the owner, and the
  agent challenges each line before the owner sees it (#463). Before, a finding or a task left with
  "shown to the owner at the batch's end" was gathered by no step. To take it: nothing.
- The table rebuild that SQLite's documentation prescribes is no longer a finding of
  `app:reviewer-sql` (#466): `PRAGMA foreign_keys` off before the transaction and on after
  it, and a table created without `IF NOT EXISTS`, then renamed in the same transaction.
  `sql-check.py` now decides the 🔴 on statements outside the transaction of a
  `-- no-transaction` migration; before, the reviewer judged it. To take it: nothing.
- `arch-check.py` sees jiff's clock in `domain/` and `application/` (BE-33) (#462):
  `Zoned::now()`, `ZonedDateTime::now()` and `Timestamp::now()`.
  To take it: a file of the base branch that reads it keeps its place until it is paid, as
  any other; a new read fails the check.
- A CI lane that finds nothing posts no comment: it sets the label `reviewed:<lane>` on the
  pull request (#460). Before, GitHub sent the author a notification for each "No issues
  found". A report with a 🔴, 🟡, 🔵 or an older fault (ℹ️), and a lane that wrote no report,
  are posted as before. The clean report is printed in the job's log. Where the label cannot be set, the clean report is posted too.
  To take it: nothing in the workflow, whose `pull-requests: write` creates the label. Take
  `flow`'s next version with it: an older `flow-audit` does not count these reviews.

## app 0.32.0 — 2026-12-27

- The software design gate opens a page before its first question (#438):
  `proposal-view.py design` shows, per ticket, one sentence, then the folders as they are
  today and as they would be after, one tree per answer where there is a choice. A choice
  the rules settle, or with an option the agent does not defend, is no longer asked. A ticket the
  owner does not pick for discussion is settled as shown. To
  take it: allow `proposal-view.py` where a project's own list names each command.
- The batch sweep's record, which opens the `batch-audit` issue, names each finding with its
  place and its verdict (#443). Before, a count for each lane was enough, and nobody could
  check later what had been decided. To take it: nothing.
- After a CI review, the fix of a 🔵 and the `FP` comment of any false finding go in only with
  another push of the branch, and a fault the agent finds when reading a Dependabot pull
  request goes to the owner before `merge.py` (#435, #437). To take it: nothing.
- `watch-pr.py` prints each 🔵 of the lanes' reports when the checks end, green or red, and
  `/app:run-entry` answers them in the comment that grades the other findings (#437). Before,
  nothing showed a 🔵 to the agent, and it was merged unread. A 🔵 still stops no merge.
  To take it: nothing.
- A false 🔴 from CI, security aside, takes its grade and a re-run of its job, with no push
  (#435). The `FP` comment in the code goes in only when the branch has another push to make.
  Before, the loop asked for the comment each time, and its push ran every check again.
  To take it: nothing.
- `loop.md` says what reviews a Dependabot pull request whose branch is already current
  (#435): `merge.py` pushes nothing, no lane runs, and the agent's reading of the diff, each
  pinned commit checked against its upstream tag, is the review.
  To take it: nothing.
- `watch-pr.py`, and the note `merge.py` prints beside a refusal, read a lane's comment from
  the workflow's own login alone (#440). Before, a comment by any account that started with
  a lane's marker was read as that lane's report. No verdict changes: `merge.py` already
  decided from trusted comments only. `/app:run-entry` reads every issue it takes by
  `issue.py`, the one that `project.py next` gives included.
  To take it: nothing.
- The `security` lane also runs on what a change's added lines do (#431): file access, a
  process started, an environment variable read, a socket, `unsafe`, SQL built from text,
  browser storage, Tauri's file or shell plugin imported by the frontend, text run as code
  or HTML. Before, it ran on three kinds of path alone,
  and a service that writes files was read by `reviewer-security` only after the merge, at
  the batch sweep. `review-lanes.sh --since <ref>` reads the added lines; `/app:run-entry`
  and the `lanes` action pass it, and a call with paths alone gives what it gave.
  To take it: a project whose workflow calls `review-lanes.sh` itself, and not the `lanes`
  action, adds `--since "origin/$BASE"`. Expect a few more security reviews: on the last 60
  commits of `main` of two apps, read on 2026-12-27, the paths started the lane on 9 and 7,
  the added lines on 2 and 1 more.
- `/app:run-batch` and `/app:run-entry` also stop when their session loaded another version
  of `app` than the installed one (#436). `pin-check.py` moved to `flow` (#434); `app` keeps
  a link to it.
  To take it: when a skill stops for this, open a new session.
- `/app:run-entry`, `/app:software-design`, `/app:spec-proposal` and `/app:design-proposal`
  read an issue with `flow`'s new script, `issue.py`, and no longer with `gh issue view`
  (#439). A comment counts only from an account tied to the repository (its owner, a member
  of its organization, a collaborator). Before, any account could post a comment titled
  `## Software design`, and the software design gate was read as passed.
  To take it: take `flow` 0.18.0 with this one.
- The proposal view's README says what happens to a document named for the first time in
  `review.rules`: all its rules and all its lines of what is not a finding wait for the
  owner's yes as created, even where the file is old, except one moved from another rules
  document. The script already did so. To take it: nothing.

## app 0.31.0 — 2026-12-26

- The last batch end is the last `batch/<date>` tag, a release only where the project has
  no such tag (#363). The batch sweep (`loop.md`) now reads what merged since that tag:
  before, the sweep left out a fix made between the batch tag and a release. In a project
  that has a `batch/<date>` tag, `batch-end.sh` now tags a batch whose work a release
  already holds: before, it refused.
  To take it: a guide of the project that copies the sweep's `git describe` command takes
  the new one.
- The audit page's table of reviewers is titled "Reviewers in CI" (#364): it counts the
  reports posted on pull requests, not the reviews made before the push. To take it:
  nothing.
- Which tasks the software design gate concerns is written once, in Step 2 of
  `/app:software-design` (#366). `loop.md`, the skill's description and the README listed
  three cases of the four. To take it: a guide of the project that lists the cases points
  to the skill instead.
- A grade line answers one reviewer finding only (#371). Before, two findings whose first
  40 characters were the same, as on two files of one deep folder, were both passed by the
  line that graded one: `merge.py` and the review action's `lane-reviewed.py` could let the
  other merge ungraded. A comment that grades two findings on one line now leaves one
  ungraded, whether the two are of one lane or of two. To take it: nothing; loop § 5
  already asks one line per finding.
- On a branch that holds several commits beside its `fixup!` commits, `push.py` now folds
  them on a later push too, and pushes the branch with a lease on the head the remote
  held (#372). Before, `merge.py` folded them at the landing, and CI ran again on a tree it
  had passed. The fold is made only when the local branch holds the remote's head, and a
  push that is not made leaves the branch as it was. A fold that fails stops nothing:
  the branch is pushed as it is and `merge.py` folds it at the landing. A branch of one
  commit keeps its `fixup!` commits, which GitHub's squash takes. To take it: a guide of the project that
  says `push.py` never force-pushes says instead that the agent never does.
- The comment `/app:design-proposal` posts on the issue stacks the two images of an
  existing screen's state: per theme, the current one above the proposed one, each at the
  comment's full width (#370). Before, they sat side by side in a table, each at half the
  comment's width, too small to read for a wide screen. To take it: nothing.
- A file over its ceiling that the software design comment does not name is no longer
  asked first (`loop.md` § 2, #388). The loop said to ask; `size-check.py` says to make
  room before the change, and to stop and ask only for an `api.rs` or an error enum that
  must grow, or when no subject moves. The loop now follows the script. A new source
  folder the comment does not name is still asked first. To take it: a guide of the
  project that repeats the loop's sentence takes the new one.
- The `e2e` lane takes every TypeScript file under `e2e/`, the helpers with the tests
  (#391). `review-lanes.sh` fired it on `e2e/**/*.test.ts` alone, and `app:reviewer-e2e`
  listed its files by the same pattern: a pull request that changed only a helper was
  read by no lane, in CI or in the batch sweep. Both now take `e2e/**/*.ts`. To take it:
  nothing; a project that added its helpers' folder under `review.lanes.e2e` may remove
  that pattern.
- The contracts leave the plugin (#395): a contract had become a copy, written by hand, of
  what the code and its generated bindings already hold. Removed: the agent
  `app:contract-reviewer`, the `contract` lane of `review-lanes.sh`, `review-prompt.sh`
  and `review-tools.sh`, the role "contract README" of `/app:init`, and the contract in
  `/app:run-entry` (Steps 3, 6 and 9), `/app:visual-proof` and `loop.md`. `/app:run-entry`
  no longer asks for a contract before the code. `app:spec-checker` Step 3 now reads each
  command of the domain from the code: a rule asks for it, each refusal a rule states
  has its own error, each error returned answers a rule, and the command is called and
  tested. Given IDs, it also audits the commands the branch adds or changes.
  `/app:run-entry` Step 6 launches it when the branch adds or changes a
  `#[tauri::command]` too, not only when it touches or names a spec. Its report says
  "Command coverage" where it said "Contract coverage".
  `app:spec-reviewer` ends on "Ready for the code", and its category G is
  "Implementability".
  To take it: remove `review.rules.contract` from `.claude/daneel.json`, and
  `review.lanes.contract` if it is set (`review-lanes.sh` refuses it as an unknown lane).
  Remove `contract` from the lanes the review workflow lists: `review-prompt.sh` and
  `review-tools.sh` refuse that lane. A project's guide that names a contract, or
  `app:contract-reviewer`, drops those lines. A contract file the project keeps is read
  by no lane.
- A batch's tag takes the batch's name on the Project (#382). `batch-end.sh` named the tag
  from the UTC date of the batch's end: a batch planned one day and ended the next, or a
  second batch of a day, had one name on the board and another in its tag and its audit.
  The script now reads the name with `project.py batch --name` and tags `batch/<that
  name>`. It names the tag from the UTC date, as before, where the project sets no Project
  or no item holds a Batch. It tags nothing where a tag already holds that name, or
  where the Project is set and cannot be read; `/app:run-batch` Step 4 then says why and,
  where `main` holds no batch tag, opens no `batch-audit` issue. With no item Queued, `/app:run-batch` reads the batch of
  the first row that holds a Batch, where it read the Batch that sorts last. To take it: a batch under way ends under the name its
  items hold. Where a tag of an earlier batch holds that name, which the tags named from
  the date allowed, the script refuses: on the Project, the owner gives the batch's items a
  Batch no tag holds, and asks for the script again; the batch's audit follows its tag.
- The batch's report page shows the open issues whose slices are all closed (#383), a
  row of "Left at the end" that `flow` now measures. With an older `flow`, the row reads
  "not in the figures". To take it: nothing.
- `spec-check.py lint` lists the rules a spec change leaves alone that cite a rule it
  adds, changes or removes, in every spec of the folder (#385): `To read: rules the
  change leaves alone, each citing a rule it changes: ORD-040 (ORD-010).` Before, no step
  looked for them, and a rule that still said what the changed rule said before stayed
  in a validated spec. `/app:spec-proposal` Step 3 reads each rule of that line, then
  changes it or leaves it, and gives the lint the spec README (`--readme`), so a spec in
  a subfolder is read against the whole folder. `app:spec-reviewer` reads the rules of
  that line too, under its category E, at each review: a rule changed after Step 3 is
  covered. To take it: nothing.
- The batch's report page shows the runs that failed on `main` (#390), a
  row of its figures that `flow` now measures, each run by its workflow and its commit.
  With an older `flow`, the row reads "not in the figures". To take it: nothing.
- `app:spec-checker` knows what to do where no spec matches the domain of a command the
  branch adds or changes (#410): that command gets its Step 3 against every spec of the
  folder, beside what the agent reads for the specs that do match. Since #395 `/app:run-entry` launches it for such a command,
  and nothing said what to read then. To take it: nothing.
- `size-check.py` tells the agent to stop and ask the owner for an `api.rs` or an error
  enum that a change takes over its ceiling (#409), as BE-39 says: the line of a Rust
  file that passes its ceiling now says both cases. It said to split the file, whatever
  it was, and since #388 the loop asks about a file over its ceiling only where this
  script says to stop. To take it: nothing.
- The batch's report page shows the longest a pull request waited for its first CI round
  (#394), a row of its figures that `flow` now measures, with the pull request's number.
  With an older `flow`, the row reads "not in the figures". To take it: nothing.
- A rule or an ADR has its gate (#393). A task that creates or removes a rule of a rules
  document (`review.rules`, the spec's documents aside), adds a line to what is not a
  finding, or adds or removes an ADR file, shows it to the owner on a page
  (`proposal-view.py rules`, `/app:run-entry` Step 9) and lands only on the owner's
  yes: `merge.py` refuses the pull request until its body holds, for each one, a line
  with its key, `validated` and the `#NNN` whose comment records the yes. A "not a
  finding" rule that answers a pattern of false positives is no longer written on the
  agent's word: until the yes, the finding is graded as a one-off (`loop.md` § 5). A
  rule whose text changes stops nothing: the batch's report page ends with every rule
  and ADR the batch changed, before and after, and a change the owner refuses is filed
  to be put back (`/app:run-batch` Steps 4 and 5). The page reads a rule's ID with or
  without a hyphen (`BE-39`, `B44`), at the start of a paragraph or of a list's item. To
  take it: nothing, except in a project whose ADRs are not under `docs/adr`: it names
  its ADR README as the first document of `review.rules.adr`. A guide of the project
  that tells the agent to write a "not a finding" rule in the same pull request takes
  the new sentence.

## app 0.30.0 — 2026-12-22

- A scenario that the window cannot play is found at the spec gate (#347). Before, its
  rule was right and its test in the core was green, and no screen led to it.
  - `app:spec-reviewer` reports a step a person plays in the window that no screen of the
    code nor validated mock shows, and `/app:spec-proposal` puts it to the owner: the
    screen changes, or the step goes.
  - `app:spec-checker` reports a step that no screen of the code leads to (`❌ no screen`).
    Given IDs, it reads those scenarios, and those that name the rules. With
    `spec-proposal.repo`, the ticket's Spec holds the scenarios' IDs beside the rules'.
  - `app:spec-reviewer` no longer suggests a workflow diagram or an open questions
    section: `/app:spec-proposal` decides the first, and the ambiguity itself is reported.

  To take it: nothing.
- The software design gate asks only where there is something to decide (#352):
  - `/app:software-design` concerns a task that creates a source folder, splits a file,
    changes a file over its ceiling, or takes an `api.rs` or an error enum over its own.
    Before, every feature passed it. Any other task's code is placed by the agent, and the
    pull request says where. In a project with no file over its ceiling, only a new
    folder, a split, or such an `api.rs` or error enum is shown.
  - An `api.rs` or an error enum that must grow over its ceiling is asked at the gate
    (BE-39). Before, `size-check.py` stopped the task on it once the code was written.

  To take it: remove from the project's own workflow document any line that sends every
  feature to this gate.
- `push.py` folds the branch's `fixup!` commits on its first push, each into the commit it
  names (#351). Before, `merge.py` folded them at the landing, and CI ran again on a tree
  it had passed. The push is refused, and the branch left as it was, when a `fixup!` names
  no commit, when the fold conflicts or would change the files, or when it must fold with
  uncommitted changes. A later push folds nothing.

  To take it: before the first push, a fix to any commit of the branch is
  `git commit --fixup <sha>`. Remove from the project's commit rules any line that asks
  for `git commit --amend` there.
- In a task, what the owner validated is the reference: the mock for what is seen, the
  scenario for the rules (decided by the owner on 2026-12-22).
  - `/app:run-entry` runs `/app:visual-proof` in its harness step: with no question, every
    changed component, the states its code and the validated mock show, and again after a
    later fix. Each capture is
    compared with the mock, and a difference is fixed in the code, or put to the owner when
    the code cannot remove it. Before, the skill
    asked which component and which states, in the middle of a batch. Called alone, it
    still asks.
  - A rule that contradicts a validated scenario or the mock, or lacks what one shows, is
    corrected in the task to what it shows, by `/app:spec-proposal`, with no question; the
    pull request names the rule and what shows it. With `spec-proposal.repo`, it is pushed
    to the spec's repository at once, before the task's pull request merges. Before, every
    change to a rule waited for the owner. A validated scenario never changes in a task,
    and the code is never the reason of a change to a rule.

  To take it: remove from the project's visual-proof rules any line that has the agent
  ask which states to capture, and from its spec README any line that sends every change
  of a rule to the owner.
- The prompts are audited against Claude Opus 5.6 (2026-12-22, by reading: no eval was
  run), and what an agent could read two ways is settled:
  - `app:reviewer-sql` judges BE-27, a constraint that existing rows may break. Before,
    `app:reviewer-backend` sent the rule to that lane, whose prompt did not name it.
  - A document that differs from the code is settled in the task, never filed as a `task`
    for later (`loop.md` § 6): an ADR, the glossary or a validated scenario wins over
    the code, a contract is corrected, a rule returns to its gate, the architecture
    document follows the code.
  - Before a commit or a push, only what `/app:run-entry` names is run by hand. Before,
    `loop.md` § 3 said nothing was, against that skill's Step 5.
  - "A lane that reviewed never reviews again" is said of CI alone: before the PR, a lane
    runs again on each fix.
  - The body of a pull request and the CI proposals of `app:reviewer-infra` have no set
    length.

  To take it: remove from the project's own workflow document any rule that files a
  document's drift for later.
- `size-check.py` takes exemptions (#348). The key `size-check.exempt` in
  `.claude/daneel.json` maps a production file to the reason it has no ceiling: a list
  that grows with each feature and gains no logic, such as a command registry. Before,
  the only way out was `size-check.generated`, which covers frontend files only and keeps
  no reason; a Rust file had none. The base's exemptions apply, so a branch cannot exempt
  itself. The branch's own are checked: an exemption without its reason stops the check,
  and one that names no production file of the checkout fails, so a rename cannot leave
  it behind. The report lists each exempt file with its lines and its reason, and
  `outline.py` marks it `exempt`. A failure now ends with the way out: the agent proposes
  an exemption to the owner, and writes it only on the owner's yes, in a pull request of
  its own merged before the change. To take it: move to `exempt`, with its
  reason, each `generated` entry that names a file that is not generated.

## app 0.29.0 — 2026-12-20

- A pull request's body names each test it says was seen red (#325). `grades.py`, which
  `/app:run-entry` runs on the body before the pull request opens, now refuses:
  - an item that says `seen red` and names, in backticks, no test of the branch: the
    test's name as its file writes it, or the path of its test file. A test file is one
    the branch changes whose path says so (`tests/`, `a_test.py`, `A.test.tsx`,
    `a.spec.ts`) or whose text holds the word `test`;
  - a body of a `feat/…` or `fix/…` branch with no `seen red`, nor `no test — <why>`.

  Before, 25 of 53 merged `feat` and `fix` bodies of three projects did not say where a
  test was seen red (counted 2026-12-19). The script proves the named test is in the
  branch, not that it was red. To take it: nothing.
- `/app:run-entry` runs the checks of the common rules before every push, not only
  before the first (#324). `push.py` runs `checks.py` itself and does not push a branch
  the checks refuse (exit 3, with what to fix). Before, a `fixup!` pushed after the first
  push reached CI unchecked, and a fault the checks find cost a round of CI. A push takes
  about 2.5 seconds more on the largest project measured (2026-12-19). To take it:
  nothing.
- `/app:init` names the allow line of auto mode, as it names the deny lines (#297). It
  reads `permissions.allow` in the owner's own settings (`~/.claude/settings.json`),
  reports the line when it is absent, and gives it with this machine's own path to the
  plugin, its version folder written `*`. Before, only the README's table carried it.
  To take it: nothing.
- `/app:run-batch` opens the batch's `batch-audit` issue itself, right after the tag,
  with the sweep's record: each lane run, the files it read, and the exit of
  `dead-code.py` (#295). That record went to the closing brief, written after the
  audit, so no audit could say which lanes had run. `/flow:flow-audit` then posts on
  that issue. The report page lists the merged pull requests the audit found not Done
  on the Project. To take it: nothing.
- `batch-end.sh` can be refused at a batch's end in auto mode, and the README now names
  the allow line that prevents it (#297). A skill's `allowed-tools` holds until the
  owner's next message, so at a batch's end auto mode's own check decides, and it can
  refuse a script that pushes a tag. The line names the script for every version of the
  plugin, with the home folder written in full (`README.md` § The allow line of auto
  mode). To take it: where the agent runs in auto mode, the owner adds the line to the
  machine's settings (`~/.claude/settings.json`). A saved line that names one version
  can be removed.
- A finding that is true and gets no issue has its grade, and the batch sweep files
  nothing without the owner's yes (#335, with `flow`'s change of the same number).
  - `(b) <the finding> — dropped — <why>` is a grade `grades.py` accepts, beside the
    `#NNN` of an issue. Before, a (b) line needed a number, and the cheapest one was any
    open issue.
  - The batch sweep's findings are listed for the owner, bugs first, each with its
    evidence and the agent's verdict: file, or drop and why. A missing test or a spec's
    wording is not listed. `/app:run-batch` shows the list at its Step 5 and asks once
    which lines to file, before the audit's questions.
  - The report page's reviewers table names the (b) column "Folded, filed or dropped".

  To take it: nothing.
- The landing script no longer asks a grade for a 🔵 or ℹ️ line that names 🔴 or 🟡 in
  its sentence (#336). A reviewer that says why it lowered a rule's level writes both
  signs ("🔵 rather than 🟡 because …"); `merge.py` read that line as a 🟡 finding and
  refused the merge on a report whose findings were all graded. The first severity sign
  of a line now decides: 🔵 or ℹ️ first, no finding; 🔴 or 🟡 first, a finding, under
  any heading. An item under a 🔴 or 🟡 heading is a finding as before. To take it:
  nothing.
- `/app:run-entry` holds a branch's first push while another pull request is open (#294).
  The rule was written (`loop.md` § 7) and no step checked it: a branch pushed early is
  behind `main` once the other pull request lands, the landing script rebases it, and
  CI and its reviewers run a second time. Step 8 now pushes with `push.py`: it refuses
  the first push, names each open pull request and prints what to do. The agent lands
  its own first, then rebases locally (`git pull --rebase origin main`) and pushes. A
  pull request that is not the session's to land (the owner's, another session's, one
  that waits on the owner) holds nothing: the agent names it (`--beside <number>`) and
  says so in the pull request's body, without asking. Dependabot's hold nothing, and a
  later push of the same branch is never held. To take it: a project whose allow list
  names `git push -u origin HEAD` for `run-entry` may drop that line; nothing else.
- `adr-check.py` no longer reports a note in parentheses after an index row's status as
  a difference (#326). `Accepted (owner-asked)` in a row, over a file whose status is
  `Accepted`, printed a 🟡 at every review and every batch sweep; a note after a dash
  already passed. The status is now compared up to a dash or a parenthesis. A different
  status (`Accepted (owner-asked)` against `Superseded by ADR-002`) is still reported.
  To take it: nothing.
- The mocks page no longer outlines an element that another one covers (#330). In a
  state that shows a dialog over a list, `visual-proof-capture.mjs` recorded the place
  of the list's added rows, and the page drew their outlines over the dialog, around
  nothing. The capture now skips an element when another one is at its centre. In doubt
  it keeps the mark: a covered element that takes no pointer events (a disabled
  button), and one scrolled out of its container, are still marked. A selector whose
  every element is covered fails as one that finds nothing does, and the message says
  so. To take it: nothing.
- A batch's end opens a page of its report (#328): `proposal-view.py report`, a third
  kind of page. It shows, in this order: the report (the batch's figures beside the
  batch before's, the backlog, the issues created and closed, the pull requests, the
  reviewers by lane, the tools used, what is left at the end), the audit's open
  questions, then its tickets (those filed on another repository, and the one task
  proposed). Every figure is read from the document the audit's measure writes.
  `/app:run-batch` opens it after `/flow:flow-audit`, then asks the audit's open
  questions and the yes for the task it proposes, one at a time, before the closing
  brief. The page is static and is no record: the `batch-audit` issue is. To take it:
  `flow` from the release that writes `logs/flow-audit.md`; with an older `flow` the
  page is refused and the batch goes on. Nothing else.
- `merge.py` lands a Dependabot pull request that carries a `fixup!` (#296). It gave
  GitHub the folded commit's address as `--author-email`; GitHub takes only an address
  of the account that merges and answered "Invalid email address", so the pull request
  landed only once `main` had moved. A bot's commit is now squashed without the option,
  and GitHub gives the commit the pull request's author, the bot. To take it: nothing.

## app 0.28.0 — 2026-12-19

- `scripts/outline.py <path>` prints a folder's Rust and TypeScript files with their
  sizes and ceilings, or a file's items and functions with their lengths (#302), so that
  an agent says what a large file holds without reading it whole. It reads the
  `size-check` settings from the working tree and writes nothing. To take it: nothing.

- A third gate before the code, `/app:software-design` (#303): how the software is cut.
  For a feature, a refactor that splits a file, or a task that changes a file over its
  ceiling, the owner sees where the code goes: the paths that receive it, their sizes and
  themes (`outline.py`), what is created; no code to read. `/app:run-batch` runs it at the
  batch's start, after the mocks and the specs, once for every item; `/app:run-entry` runs
  it for an issue with no `## Software design` comment, and the skill says when a ticket
  is not concerned. What the owner settles is that comment on the issue; nothing is
  written in the repository. While coding, a file over its ceiling or a new folder the
  comment does not name stops the task: the agent asks. To take it: nothing; the owner
  gets one more message at a batch's start.

- A proposal page's title says whose page it is (#308): the project, the page's version
  from the second on, then `Mocks` and its proposals or `Spec` and its tickets, as in
  `acme · v2 · Mocks 870, 876`; it was `Mocks — 870, 876`. With several projects open, a
  browser tab names its project, and a corrected page is told from the one it replaces.
  `proposal-view.py diff` takes the tickets by a new option, `--for`, which
  `/app:spec-proposal` and `/app:run-batch` give it. To take it: nothing.

- The mocks page shows what a proposal adds and removes, and no longer its note (#307).
  What it adds is outlined in red on the proposed image; what it removes is outlined in
  red and crossed on the current one. `/app:design-proposal` names them to the capture by
  selector (`visual-proof-capture.mjs --added`, `--removed`), the capture writes where
  they sit in `<name>.marks.json` beside the images, and the page draws them over the
  images, which stay as captured. A change no selector names has no mark. The note stays
  on the issue. To take it: nothing; a mocks repository gets one small `.marks.json` per
  capture that marked something.

- Wording, in four docs (#312). `loop.md` § 2 is named "The gates", which it holds; its
  § 7 says the branch is what is rebased; its `[DECISION]` line says whose the choice is.
  `/app:run-batch` and `/app:release` say "Repair nothing" after their check of the
  repository, where "Nothing is fixed" read two ways. `/app:visual-proof` tells the agent
  what to do where it said "it asks". To take it: nothing.

- Each rule of a task's run has one home (#311). `/app:run-entry` holds the steps, in
  order, with their commands; `loop.md` § 1 keeps only the rules the skill does not state
  (the two readings before the work, acceptance, a fault met in production, the
  self-check, the PR's body, the closing brief) and no longer lists the ten steps. The
  reviewers' command and the list of document reviewers are in `/app:run-entry` Step 6
  alone, which now names `app:adr-reviewer`. The gates of `/app:run-entry` Step 1 and of
  `/app:run-batch` Step 2 are numbered lists, in their order. `loop.md` is 192 words
  shorter. To take it: nothing; a project's doc that cites "loop § 1, step N" names the
  rule instead ("loop § 1, Acceptance").

- `/app:spec-proposal` reads one way where a pronoun stood far from its noun (#311): the
  scenarios' rows and their spec, what a scenario says and what the mock says, "a refusal
  no scenario plays", which scenarios Step 5 derives the rules for, what the ticket's
  body gets. Its rule 1 keeps the owner's yes and names `loop.md` § 2 for the rest (the
  reviewer answers for the rules, a missing rule returns to the gate). To take it: nothing.

## app 0.27.1 — 2026-12-18

- `size-check.py` tells a change that made a file already over its ceiling longer how to
  make room without splitting the whole file (#298): in commits that only move code, the
  inline tests first (Rust), then one subject only, the one the new lines go in, whole,
  to a file named after it; no line gained by squeezing code or removing comments; stop
  and ask the owner when no subject moves without changing a caller outside the file. It
  answered `split it before adding to it (BE-37, BE-38)`, which sent a small fix to the
  whole split. No rule changes, and the failure for a file that passes its ceiling keeps
  its text. An `api.rs` or an error enum is still not split (BE-39): for a Rust file the
  failure says to stop there and ask the owner. To take it: nothing; a project's own note
  that says the same may go.

## app 0.27.0 — 2026-12-13

- `arch-check.py` fails, for BE-19, on a use case or a context's service that reaches a
  context's infrastructure by its module path (#287):
  `crate::context::orders::infrastructure::…`, in a `use`, grouped or not, as in the
  code. It saw only a type implementing a trait named `…Repository`, so a row type, a
  free function or a store behind a trait named otherwise got through. A `repository`
  module path is not read: the common layout has none. To take it: nothing; like every
  place of this script, one the base branch has may stay, and a project whose contexts
  still have a `repository` module keeps its own rule for it.

- The review lanes run on a pull request a bot opened, such as Dependabot's (#289).
  There the Claude action denies every command that starts with a shell or an
  interpreter, so the session's two helpers, run after `bash`, were refused and the lane
  ended with `no report`: the required check stayed red and `merge.py` could not land
  the pull request. The session now runs `branch.sh` and `review-path.sh` as programs,
  and `review-tools.sh` grants them so. A session whose commands were refused posts `did
  not run (commands refused)`, and `watch-pr.py` says it is a fault of the setup, not a
  lane to run again. To take it: pin the release in the workflow that calls the `review`
  action; a line of the action's `prompt` input that tells the session to run a helper
  after `bash` drops the `bash`. Still refused on such a pull request: a lane's
  `python3` script, and a command of the action's `tools` input that starts with a shell
  or an interpreter.

- `/app:run-batch` and `/app:run-entry` stop when the plugins installed for the project
  are not the version its settings pin (#290). A `ref` moved in `.claude/settings.json`
  installs nothing, and the machine's entry of the marketplace is shared by every
  project, so a session could run other rules than the ones CI checks, silently.
  `pin-check.py` compares each installed version with the one the `ref` holds on GitHub,
  and prints the commands to run. With no `ref`, nothing is checked. To take it: nothing
  to allow; when it stops, run from the project `claude plugin marketplace add
  <repo>#<ref> --scope project`, then `claude plugin update <plugin>@<marketplace>
  --scope project` for each plugin it names, and restart the session.

## app 0.26.0 — 2026-12-13

- The spec page shows under "To review" only the scenarios added, changed or removed
  (#280). It listed every scenario of each file with its status, the unchanged ones
  among those to read, even for a file where none had changed. A file's unchanged
  scenarios are now folded under a line that counts them, and a file with no scenario to
  review has no "To review" heading. To take it: nothing.

- `/app:spec-proposal` no longer leaves the agent a number of scenarios to stay under,
  and a scenario's form is the script's (#279). The agent still merged distinct
  situations to stay at 4 a file, and did not say so: two of them were losses of data.
  The skill now says to write with no number in mind and to merge two scenarios only
  when they show the same thing; `spec-check.py scenarios` counts the scenarios of the
  whole change, as information, and proposes the split with no number in its line; the
  agent tells the owner how many scenarios it had first and which it merged or dropped.
  The skill runs `spec-check.py lint` on its draft and fixes what it says of a scenario:
  a text of the screen is in code, not in quotation marks; what the owner sees names no
  step and has one object in bold a line, a line that is only a text of the screen
  aside. A scenario says what becomes of the data and leaves to the mock what the screen
  displays, in full sentences a person reads at once; `app:spec-reviewer` reports one
  that replays the mock, and a line that is not read at once. To take it: bring in line
  a spec README that gives a number of scenarios, or quotation marks for a text of the
  screen; no command to allow, the skill's own list covers the new one. A scenario
  written before is reported only when a change touches it.

## app 0.25.0 — 2026-12-13

- A release has its own skill, `/app:release`, and a batch never cuts one (#250). Each
  batch with a `feat` or a `fix` ended with a release, 8 to 36 minutes of build, and
  reached the users. `/app:run-batch` now always ends with the batch sweep, the
  `batch/<date>` tag and the flow audit, and its closing brief says what release is due.
  `/app:release`, on the owner's word, runs the project's release check and
  `/app:dep-audit`, then `release.py` up to the draft the owner publishes; a known
  vulnerability in what ships stops it there. The dependency audit no longer runs at a
  batch's end. The release sweep is the batch sweep (`batch-sweep` in a reviewer's
  prompt, `loop.md` § Batch sweep). To take it: in `.claude/daneel.json`, name the key
  `run-batch` `release`, its keys unchanged (`release.py` refuses the old name); write
  in the project's workflow document when a release is cut, such as once a week and for
  a hotfix, and say "batch sweep" there; take with it the `flow` version released the
  same day.

- FE-12 states what a view guarantees and leaves the cache where it gains (#246). It
  said that all backend data lives in one app-wide cache; read to the letter, every read
  went through it. Now: what a view shows of the backend's data follows the backend's
  events, except a form being filled in; a list that many views read lives in the
  app-wide cache, and a view keeps no copy of it; any other read may be the view's own,
  limited to what it shows. A project that caches every read still complies. No script
  reads this rule: `app:reviewer-frontend` does. To take it: nothing to move into or out
  of the cache; a view that reads the backend directly complies when it listens to the
  events of what it shows, and one that does not listen is fixed when a task changes it
  or by a ticket of the project.

- `/app:spec-proposal` no longer gives the number 4 to the agent that writes the
  scenarios (#255): read as a limit after the six kinds of scenario, it worked as a
  number to reach. A change has as many scenarios as it needs, and past 4 the owner says
  whether the task splits. The gate now works in three steps: the skill writes one
  scenario for each situation the owner judges, never one per rule, with no number;
  `app:spec-reviewer` also marks an added scenario that shows nothing the task asks for
  or changes, and the skill merges each scenario found reading as a rule or told by
  another and drops each found outside the task; only then, when `spec-check.py` still
  counts more than 4, the split is a question for the owner, who may keep the task
  whole. The script's line past 4 says so, and that no scenario is dropped to fit. To
  take it: nothing.

- `/app:design-proposal` no longer gives the note a number of lines (#257). It said
  "five lines at most" beside five kinds of line, and the agent filled the five: counted
  on 2026-12-12, 24 of 64 notes of three projects held a line that only said "none" or
  "nothing". The note now has only the lines that apply (what moves, is added, is
  removed, stays, an open point): a kind with nothing to say has no line. To take it:
  nothing.

- FE-11 lets a hook send a refusal to the snackbar itself (#252). The rule two projects
  came from allowed it, FE-11 had left it out, and their hooks do it: the text is `t()`
  of the presenter's key. A refusal shown under its field stays the hook's typed state.
  Unchanged: never dropped, never free text, never `error.code` in a component. To take
  it: a project that kept an exception to FE-11 for its snackbar removes it.

- `arch-check.py` sees a `ui/` component mocked through its folder (#251, TE-14). It
  read only a `vi.mock` of a module whose name starts with a capital; a mock of a folder
  of `src/ui/` that holds a component, or of its barrel, replaces every component it
  exports and passed. Such a mock is now a place; a mock of one file that is no
  component (`snackbar/toastService`) stays free, and it replaces that module for the
  code that imports the barrel too. The base branch keeps the mocks a project has. To
  take it: nothing to clear; a new test mocks the file it replaces, not the folder. A
  project's own check of the same rule can go.

- The loop no longer raises a coverage floor (#243). Step 9 raised a floor to half a
  point under what a run measured, which leads to tests written for the figure. A floor
  is now the owner's number: the agent moves it neither up nor down,
  `app:reviewer-infra` marks a floor a pull request moves, raised as well as lowered,
  and the closing brief gives the coverage measured beside each floor, so that a slide
  above the floor is seen. To take it: the owner sets each floor in
  `coverage-gates.json` where it should stay; a project's document that calls the floors
  a ratchet follows.

- `scripts/dead-code.py` lists a project's dead code once a batch, at the batch sweep
  (#239): the commands the backend registers and no production frontend code calls, and
  the Rust items the compiler finds with no production caller once the crate's modules
  are private. It is a report: each line is a finding of the sweep, and CI does not run
  it. Frontend exports and translation keys are not read. To take it: allow `python3
  ${CLAUDE_PLUGIN_ROOT}/scripts/dead-code.py` as the project allows the plugin's other
  scripts; after the first run, name in `dead-code.keep` of `.claude/daneel.json` each
  item only an integration test uses, with its reason; set `dead-code.cargo` where
  `cargo check --lib` needs arguments; the first run builds every dependency, about a
  minute.

- `proposal-view.py` writes its pages where the project says, and no longer reads as if
  a page had opened (#263). A browser installed as a snap reads neither `/tmp` nor a
  hidden folder of the home: the page of a gate was written in the scratchpad, the
  browser was asked, and nothing showed. The new setting `proposal-view.folder` of
  `.claude/daneel.json` names the folder the pages are written in, and the script's line
  now says that asked is all it knows and that the path is opened by hand when no page
  shows. To take it: on a machine whose browser cannot read the scratchpad, set
  `proposal-view.folder` to a folder it reads, outside the checkout
  (`~/Downloads/proposals`); the script deletes nothing there.

- `arch-check.py` no longer fails tests that only moved to their sibling file (#267). It
  compared places by path: a test module moved from `<file>.rs` to `<file>_tests.rs`, as
  TE-8 asks, showed each `unwrap()` inside an assertion as a new place (TE-12), and
  BE-37 forbids rewriting a test in the commit that moves it. A `<file>_tests.rs` now
  also keeps the places `<file>.rs` had on the base and no longer has. To take it:
  nothing; a branch that rewrote its assertions to pass may keep them.

- The README's lint lines say where they go and what Biome also reads (#269, § The lints
  the common rules name). The three lines of `lib.rs` compile above or under a `//!`
  comment and not under a `///` comment or an item; `noConsole` also reads the
  configuration files at the root. To take it: nothing for a project whose lints are on;
  one taking them gives a root configuration file that logs on purpose an entry of
  `overrides` in `biome.json`.

- The README gives the order to move a spec out of a project (#271, § A spec in its own
  repository): the pull request that removes the folder merges first, and the clone
  comes last, on an up-to-date `main`. A clone made before was overwritten without a
  word by the checkout of a `main` that still tracked the folder. To take it: nothing
  for a project whose spec has moved.

- `merge.py` lands a pull request of several commits that got a `fixup!` (#268). BE-37
  splits a file in a commit of its own, then the change; as soon as a fix was pushed,
  the script folded it and refused the two commits left, since GitHub squashes into one.
  It now pushes the folded branch, with lease, stops until CI has run on it, and at the
  next run lands the commits as they are, as it already did for a branch with no fixup.
  To take it: nothing; such a pull request costs one more round of CI and review, and
  `merge.py` is run again once it is green.

- The mocks page sets a wide screen's current and proposed images one under the other
  (#264). Side by side, each image had half the page, and a screen 1600 pixels wide was
  too small to read. Two images that both fit at their own width still stand side by
  side; each image now carries its own label, Current or Proposed. To take it: nothing.

## app 0.24.0 — 2026-12-12

- `arch-check.py` reads ids in `src/ui/` too, and a changed file is left with no missing
  `id` (#244). FE-19 asked a second check, of what each frontend test renders: run on
  three projects it failed 31 to 489 of their tests, and the base branch cannot keep such
  a count. In its place: a raw button, input, select, textarea, dialog or form, and a
  component that takes an `id`, has one in `ui/` as in feature code; and where the base
  kept a file's missing ids, a file the branch changes now fails on each. A file the
  branch does not change keeps those it has. `arch-check.py` also sees a raw element in
  feature code whose tag is written on several lines, which it missed: the base keeps
  those too. FE-19 names no `id-check`; the reviewer judges that two elements never share
  an `id`. To take it: exempt from FE-19 a page that is no part of the app, such as a
  gallery of its components (`arch-check.exempt`); expect a task to add the few ids of
  each file it changes.
- `plugins/app/README.md` gives the settings of the lints the common rules name (#247):
  three lines at the top of `src-tauri/src/lib.rs`, off under test, for `unwrap_used`,
  `expect_used`, `panic`, `print_stdout`, `print_stderr`, `too_many_lines` and
  `unreachable_pub`, and `noConsole` in `biome.json`. No script checks that a project has
  them: once on, the lint fails the build; until then the reviewer judges the rule. To
  take it: in a ticket of the project, add the lines of § The lints the common rules
  name, then fix or mark what they report (the section says how, and what three projects
  had on 2026-12-12).

## app 0.23.0 — 2026-12-12

- `visual-proof-capture.mjs` runs the whole capture (#201): it writes `preview.html`,
  starts the project's `node_modules/.bin/vite` with `--strictPort`, stops it, removes the
  preview files whatever happened, and with `--stage` stages the screenshots it wrote.
  `/app:visual-proof` and `/app:design-proposal` keep only the states and
  `src/__preview__/main.tsx`; by view, `design-proposal` writes one preview per view. A
  project needs Vite installed locally, and `vite_preview_port` free during a capture: a
  server already on it fails the capture instead of being captured. Allow entries for
  `npx vite`, `curl` and the preview files' `rm` are no longer needed by these skills.
- `rules/` holds the common rules of a Tauri app (#228): `backend.md`,
  `frontend.md`, `tests.md` and `e2e.md`, each rule with a stable ID. The lines
  below say who reads them and which scripts check them; for the rules themselves a
  project has nothing to do.
- Two scripts check the rules of `rules/` that need no judgement (#230, #232), and
  `scripts/checks.py` runs both. `size-check.py`: a Rust production file has 600 lines at
  most, a frontend one 300. `arch-check.py`, sixteen rules: no import between contexts,
  between use cases or between features; no `Result<_, String>` from a command; no sqlx
  and no concrete repository in a use case or a service; `commands.` in a gateway or a
  store only; a gateway that never throws; a presenter that imports neither React nor
  i18next; no literal text attribute; an `id` on every interactive element and no raw
  one in feature code; a submit button that names its form; no `ui/` component mocked in
  a test; no clock read in `domain/` or `application/`; a file's tests in its sibling
  `<file>_tests.rs`; no `unwrap()` inside an assertion; a block body for `beforeEach`.
  Each compares with the base branch: what it has may stay or shrink, never
  grow, and no list of today's places is kept. `/app:run-entry` runs `checks.py` after
  the harness recipe. To take it: add a job that calls `plugins/app/actions/checks` at
  the pinned commit of the review actions, after a checkout with `fetch-depth: 0`, and
  add the job's name to `required-checks.json` and to the ruleset; set
  `arch-check.components` to the project's `ui/` components that take an `id`; a project
  that keeps a unit of work's sqlx code in a file of its use cases exempts that file
  from BE-19 (`arch-check.exempt`); a project with its own architecture script removes
  from it the rules `arch-check.py` checks (`plugins/app/README.md` § The checks of the
  common rules).
- In `rules/`: FE-24 names Biome's `noConsole`, not an ESLint lint; TE-11 asks a test's
  name for a sentence of the behaviour it proves, the scenario's or the rule's ID first,
  and no longer `test_<subject>_<condition>_<outcome>`; FE-19 says feature code takes
  its interactive elements from `ui/`; FE-2, FE-15, EE-2, EE-3 and EE-5 name no script:
  no project breaks them today, so the reviewer judges them. FE-18 no longer asks a key
  for three segments, which no project wrote: a key says what its text is for, its first
  segment is the domain, its segments are in snake_case except a backend value, and one
  key has one meaning. To take it: a project whose i18n rules ask for
  `{domain}.{component}.{element}` aligns them, or keeps its own form there.
- The reviewers and the coding agent read the common rules (#234). `reviewer-arch`,
  `reviewer-backend`, `reviewer-frontend` and `reviewer-e2e` read `rules/` first, then
  the project's documents, which win; `/app:run-entry` has the coding agent read the
  rules of the layers its task touches. Three checks change with it: a file's tests go
  in a sibling `<file>_tests.rs` (TE-8), no longer inline; a test's name is a sentence
  (TE-11), no longer `test_<subject>_<condition>_<outcome>`; every interactive element
  has an id (FE-19), a route's single element included. To take it: the prompts no
  longer hold a project's conventions, so write in a document of `review.rules.frontend`
  each of these the project keeps: the raw colour classes it forbids, `*Legacy`
  components out of new code, `shadow-elevation-*` for shadows, tonal surfaces in place
  of borders, `rounded-xl` buttons, the modal's glass classes and its header, content
  and footer, the `secondary` / `primary` / `danger` variants of cancel, confirm and
  destructive, and as "not a finding" the `text-neutral-*` scale, the flat primary
  button and `required` left off a select that has a default. In the backend's and the
  E2E's documents: the `{UseCase}Task` sub-enum of an untagged error, the `BACKEND` log
  target, and the helpers' names (`setReactInputValue`, `isoToDisplayDate`, `DATES`).
- A spec writes a rule only for what its scenarios and the mock leave open (#236). A rule
  is kept when it gives a test its scenarios do not give: a complete list, a limit, a
  computation, an order, a refusal no scenario plays; `app:spec-reviewer` warns of one
  that gives none. A scenario that says everything has an empty Rules cell, which
  `spec-check.py lint` accepts; a last cell that holds text and no rule is still refused.
  A change has none to 4 scenarios added or changed, where it had 3 to 5: more and the
  task splits by behaviour, each part with its refusals and losses of data; none and the
  agent says why in a line. At the gate the agent asks which scenarios are wrong and
  which real situation is missing. Where two disagree, the scenario and the mock win
  over the rule, the rule over the code (`loop.md` § 2). Nothing is migrated: a spec
  loses its redundant rules as changes touch them. To take it: in the project's spec
  README, say that a rule is written only for what the scenarios and the mock leave
  open, and that a scenario's Rules cell may be empty.

## app 0.22.0 — 2026-12-12

- The spec gate shows scenarios in place of one-point examples (#222): 3 to 5 situations
  from start to end for a change, each with what the owner sees and, in a last column, the
  rules it shows, of any spec. `spec-proposal` drafts them in the spec where the owner sees
  them, `spec-reviewer` checks that each added or changed rule a user sees is in one,
  `spec-check.py lint` checks their form (a bold title, 20 words at most a line, rules
  that exist, 5 at most a change), and each scenario becomes a test named by its ID,
  which `spec-checker` looks for. The gate's page reads a scenario's ID (`ORD-S1`), shows
  its Rules column narrow, and folds whole a spec with no scenarios section. At a spec
  gate of 2026-12-11, 58 one-point examples read as the rules again; the same change as
  12 scenarios was read by the owner. To take it: in the spec README, replace the examples convention by the
  scenarios one (section `## Scenarios` by default; rows
  `| ID | Scenario | What the owner sees | Rules |`, the ID the spec's trigram, `-S` and a
  number; the scenario's title in bold, a blank line, then its numbered steps).
  `spec-check.py` no longer reads a row `ORD-010-E1`: remove those rows, or leave them as
  they are.
- The spec gate's page marks a new or changed example by a green bar at the left of its ID
  (#221), in place of a green fill under its text, and a changed word by an underline: on a
  page where most examples are new, the owner read most of the text on green. To take it:
  nothing.
- `/app:run-batch` names the command that sends an item back to Ready (#219),
  `project.py back 123`, and allows it: Step 2 said that an item whose mock or spec is
  not validated goes back to Ready and named no command, so the agent built
  `gh project item-edit` by hand and was asked for permission. To take it: take `flow`
  0.12.0, whose script has `back`; nothing else.

## app 0.21.0 — 2026-12-06

- `/app:run-entry` and `/app:run-batch` read and move the Project's items through
  `flow`'s script (#200), reached by `app`'s own link `scripts/project.py`: `next` names
  the item that resumes or the Queued ones, `start` sets In progress, `slice` queues a
  slice right after its parent, `batch` lists the batch. The four commands of a slice,
  and the ids looked up by hand in three lists, are gone. `start` adds an issue that is
  not on the Project; `slice` leaves alone a slice whose parent holds no Batch, and says
  so. The skills' `allowed-tools` name those subcommands and no longer the `gh project`
  commands or `gh api graphql`. To take it: take `flow` 0.11.0, which ships the script,
  with it; nothing else.

## app 0.20.0 — 2026-12-06

- The spec gate's page shows a file's examples as one table (#210): every example of the
  section `--first` names, changed or not, its columns aligned, with a status against
  `HEAD` (new, changed, unchanged, removed). A changed cell shows what it held, struck,
  above what it holds; a removed example is struck. Each changed example was a table of
  its own, whose columns did not line up from one row to the next. The rules stay
  folded under it.
- `proposal-view.py diff` has no `--added` any more, and the mark "added by the agent"
  is gone (#210): the owner found it brought nothing to the review, the status says what
  is new. `/app:spec-proposal` and `/app:run-batch` no longer list `{added}`, and
  `app:spec-reviewer` no longer reports an example the task does not ask for. To take
  it: nothing, except a project's own script or note that calls `proposal-view.py diff
  --added`, which is now a usage error (exit code 2).
- A diagram on the page reads at a glance (#210): a `\n` in a label is drawn as a line
  break, where a state diagram showed it as text; a label wraps at 440 pixels, not 200,
  and a sequence diagram's note at its participants, so a note is two to four lines, not
  six to nine. To take it: nothing.
- `app:spec-reviewer` no longer reports a rule with no scope where the project's spec
  README allows it (#211): in a spec that describes one layer alone, a scope on every
  rule says nothing. Unsaid, a scope is still required. An inaccurate scope stays a
  finding, and so does a screen clause in a rule with no frontend scope, whether its
  scope is another or none. To take it: nothing; a project that wants rules without a
  scope says so in its spec README, with what such a rule is.
- An example's ID is its rule's, then `-E` and a number (`ORD-120-E1`), no longer a small
  letter (`ORD-120a`) (#212): a spec may hold rules whose ID ends in a small letter, so a
  reader could not tell an example from a rule. `/app:spec-proposal` drafts the new
  form; `spec-check.py` and `proposal-view.py` read it, and read a rule's ID that ends
  in a letter of either case. `spec-check.py tests` finds a test named `ord_120_e1`, and
  that place does not name the rule `ORD-120`. To take it: rename each example written
  with a letter, in the spec and in the test that names it (`ORD-120a` to `ORD-120-E1`,
  `ord_120a` to `ord_120_e1`). Until then `spec-check.py lint` reads such a row as a
  rule, and reports its ID as not in the pattern, with the form to give it.

## app 0.19.1 — 2026-12-06

- An example at the spec gate is a use case (#207): the rule's ID, what the user does in
  natural sentences (the screen's words, invented data), and the precise result (the
  message, what is not written). The column is `Use case`; a step is one sentence, and
  several steps are numbered, one a line (`<br>` in the cell). The limit of 12 words a
  cell is gone: at the first gate run in a project, the owner did not read such cells as
  examples. `/app:spec-proposal` drafts them so; `spec-check.py lint` reports a line of
  a cell that holds more than one sentence, what it quotes left out, and no longer
  counts words. `proposal-view.py diff` draws a `<br>` in a cell as a line break, where
  it showed its text, and keeps a cell that holds an ID on one line. A rule's ID may end
  in a capital letter (`ORD-120A`, its example `ORD-120Aa`): `proposal-view.py` refused
  such an example named by `--added` and showed those rows as one block, and
  `spec-check.py` did not read such a rule. To take it: nothing is migrated; an example
  already written keeps its row, and a spec's examples take the new form as its rules
  change.
- The mocks page no longer opens on a "Key points" section (#205): the owner did not read
  it. `proposal-view.py mocks` opens on the first proposal; under each proposal's heading
  come its note, then its states, and a state with a missing image says so above its
  images. The count of states is gone. The `diff` page keeps its key points. To take it:
  nothing; the command is the same.
- `/app:run-batch` allows `git status --short`, `git pull --ff-only` and
  `gh project item-list` (`allowed-tools`, #199), which its Step 0 runs, and says the
  project's allow list covers `just {release_check}`. To take it: nothing; a project
  that sets `run-batch.release_check` allows that recipe in its own settings, as it
  does `run-entry`'s.

## app 0.19.0 — 2026-12-06

- A CI reviewer is no longer granted `git diff`, `git log` or `git show` (#184): each
  takes `--output=<file>` and writes that file anywhere, and a reviewer writes its report
  only. `review-tools.sh` leaves the three out; `branch.sh` gains `show [--stat] <commit>
  [-- <path>...]` and `show <commit>:<path>`, which pass git no option of the caller's, as
  `diff` and `log` already do. `protocol.md`, `reviewer-infra` and the CI prompt name
  `branch.sh show` where they named `git show`. To take it: nothing when the workflow
  passes `review-tools.sh`'s line as it is. A workflow that adds one of the three after
  that line removes it, and a rules document that tells a lane to run one names
  `branch.sh` instead.
- Two composite actions run the review in CI (#186): `plugins/app/actions/lanes` maps a
  PR's files to lanes, and `plugins/app/actions/review` runs one lane's session, from
  `lane-reviewed.py` to the posted report. The model (`claude-sonnet-5-5`), its turns (80),
  the version of `claude-code-action` (v1.0.290), the tools and the prompt are now the
  release's, the same in every project: a project no longer chooses the model or its
  turns. `review-report.py` is new: it posts the report scrubbed of tokens and says
  whether the check passes. `review-prepare.sh` no longer refuses a base branch with no
  `.claude/daneel.json`. `/app:dep-audit` and `/app:init` read the tag in the comment of
  `review.yml`'s `uses:` pin, in place of `DANEEL_REF`. To take it: in the review workflow,
  replace the lanes step by the `lanes` action and each lane job's steps, after its
  checkout, by the `review` action, both at the commit of this release with its tag in a
  comment; remove `DANEEL_REF` and the checkouts of daneel; set `timeout-minutes: 15` on
  the lane's job; pass the project's own tools and prompt lines as the inputs `tools` and
  `prompt` (`README.md` § A reviewer's session in CI). The checks keep their names.
- The spec gate's page shows a spec change side by side, by rule (#185): one row per
  rule that changed, is new or was removed, before on the left, after on the right, the
  changed words marked; hard-wrapped lines joined, a title on its own line, a long line
  one sentence per line, bold, italics, code and bullets drawn, a table row as a small
  table under its header. A rule is known by its ID (capital letters, a hyphen, digits) in
  a bold title that begins a paragraph or in a table row's first cell; a file with no such
  ID keeps the view by line (`proposal-view/README.md`). To take it: nothing; the command
  is the same.
- At the spec gate the owner reviews examples, not rules (#187). A spec change holds its
  examples in a section of the spec (`## Examples` by default): one row each, `ID |
  Situation | Result`, the ID its rule's then a letter. `/app:spec-proposal` drafts them
  with the rules, one at least for each thing the task asks for and for each added or
  changed rule that holds a behaviour a user sees or a choice; the owner's yes is to the
  examples, and the rules derive from them. `proposal-view.py diff` gains `--first
  <heading>` (that section first, the rules folded as not to review) and `--added
  <ID>,...` (the examples the agent added, first and marked). `app:spec-reviewer` checks
  the examples against the rules and the task (group H); each example becomes an
  acceptance test named by its ID (`loop.md` § 1), and `app:spec-checker` reports one no
  test names. To take it: nothing is migrated, and a spec gains examples as its rules
  change; a project whose spec README names its sections may name this one. Not run in a
  project yet.
- The spec gate's page draws a change's diagrams (#189). A diagram is a file of Mermaid
  text (`.mmd`), apart from the spec, which links to it, in the folder the spec README
  names (default `diagrams/`, beside the specs). `/app:spec-proposal` drafts one for a
  change with steps between several parts, with states, or across several modules;
  `proposal-view.py diff` shows each changed diagram first, before beside after, drawn by
  Mermaid 12.4.1, whose bundle the plugin now ships (5.7 MB) and the page holds: the page
  still fetches nothing, and holds a script only when it shows a diagram.
  `app:spec-reviewer` reports a diagram the examples or the rules contradict. To take it:
  nothing; a project whose spec README names its folders may name this one. A diagram
  changed alone starts no review lane. No browser has drawn a shipped page yet.
- `scripts/spec-check.py` is new (#188): it decides what needs no judgement about a spec,
  so the two spec agents no longer do it by reading. `lint`, run by `app:spec-reviewer`,
  prints as findings a required section missing, a spec with no rule, an ID outside the
  pattern, a trigram missing from the spec README or the title or used by another spec,
  an example of no rule, a cell of more than 12 words and more than 12 examples in a
  change; of a spec that changed, only the findings the change brings. It lists the
  changed rules with no example for the reviewer to judge. `tests`, run by `app:spec-checker`, prints the places that name each
  rule's and example's ID outside the spec's folder, or that none does. The two agents'
  docs lose those lines. In CI the `spec` lane is granted `python3` on that script's
  `lint` only (`review-tools.sh`): the script is the release's, never a file of the pull
  request, so `reviewer-infra`'s rule on a command that runs code from the PR does not
  apply to it. To take it: nothing when the workflow calls the
  `review` action; a project whose spec README requires other sections or another ID
  pattern than `Context`, `Business Rules` and `[A-Z]{3}-\d{3}` has nothing to set, the
  reviewer passes them to the script.
- `scripts/sql-check.py` is new (#188): it decides what needs no judgement about a SQLite
  migration, so `app:reviewer-sql` no longer does it by reading: `CREATE TABLE` or
  `CREATE INDEX` without `IF NOT EXISTS`, a `REFERENCES` column with no index in the
  migration, `BOOLEAN`, `DATETIME`, `DATE`, `TIMESTAMP` and `VARCHAR(n)`, a table without
  a primary key, and a migration `main` already has that the branch edits. It lists, for
  the reviewer to judge, each destructive statement of a migration with no
  `-- IRREVERSIBLE:` comment and each key other than `id TEXT PRIMARY KEY`. The agent's
  doc loses those lines; a finding the project's SQL conventions contradict is dropped by
  the agent. In CI the `sql` lane is granted `python3` on that script only, as the `spec`
  lane on `spec-check.py`. To take it: nothing when the workflow calls the `review`
  action.
- `scripts/adr-check.py` is new (#188): it decides what needs no judgement about the
  folder of ADRs, so `app:adr-reviewer` no longer does it by reading: a supersedes link
  naming an ADR that does not exist or whose status does not point back, a `Date` in the
  future or before the ADR's of the number below, no index, an ADR missing from the
  index, a row for no ADR, a row whose status differs from the file's, an index that is
  not the table `ADR | Title | Status`; of a folder that changed, only the findings the
  change brings. An ADR that is itself superseded owes no link back to the one it
  superseded. The agent's doc loses those lines and keeps the status values, which are
  the README's, and a row's title, which an index may shorten. In CI the `adr` lane is
  granted `python3` on that script only. To take it: nothing when the workflow calls the
  `review` action.
- `/app:run-entry` allows the three scripts above and `/app:spec-proposal` allows
  `spec-check.py lint` (`allowed-tools`), so a reviewer they launch runs its script
  without asking. To take it: nothing.

## app 0.18.0 — 2026-12-05

- `proposal-view/` is new (#179): `proposal-view.py` builds one HTML page, with everything
  in it, and asks the default browser to open it. `/app:design-proposal` Step 5 opens the
  proposal's mocks, each state's current image beside the proposed one, per theme, the note
  and any missing image first; `/app:spec-proposal` Step 5 opens the spec change by file
  and section, new files included, the changed words marked; in a batch,
  `/app:run-batch` Step 2 opens one page for all the mocks, then one for all the spec
  changes. Neither gate shows its proposal in chat any more, and `/app:spec-proposal` no
  longer runs `git diff -- {folder}`. With no display the page's path is printed instead.
  Measured on Ubuntu with Firefox as a snap only (`proposal-view/README.md`). To take it:
  Python 3.10 or later on the machine; nothing else.
- `plugin.json` sets `engines["claude-code"]` to `>=2.1.325`: Claude Code (2.1.323 or
  later, which reads the key) refuses to install the plugin on an older version. To take
  it: Claude Code 2.1.325 or later.
- The headless mode is removed (#169): no project ran it. `loop.md` § 8 keeps the chat
  alone; `/app:run-entry`, `/app:design-proposal`, `/app:spec-proposal`,
  `/app:visual-proof` and `/app:run-batch` lose their headless branches, and
  `/app:visual-proof` always asks which component and which states. `/app:run-entry`
  with no argument still takes the first ready Queued item, in chat. `/app:design-proposal`
  without `design-proposal.repo` pushes no `design/<id>` branch: `publish.sh branch` is
  removed. `loop.md` § Shell calls keeps one command per
  call, now so that a call asks for no permission in chat and a CI reviewer does not
  refuse it. The CI reviewers' sessions are unchanged. To take it: drop the `run-entry`
  recipe from the project's `justfile`, and any cloud routine that runs it.
- `evals/` holds the plugin's first `claude plugin eval` cases (#173):
  `trigger-run-entry`, `reviewer-backend-unwrap`, `reviewer-backend-injection` and
  `reviewer-infra-toolchain`. Daneel runs them (`README.md` § Evals); a project reads
  none of them and has nothing to do.

## app 0.17.0 — 2026-11-29

- `grades.py` refuses a (c) whose every cited path is a file the branch changes, unless it
  says `measured`, cites `owner`, a `#NNN` or an ADR, or quotes a backticked phrase the
  cited file holds: `loop.md` § 5's rule, until now unchecked. It reads the branch's diff
  against `origin/main`, or the base given as its second argument; a diff it cannot read
  exits 2. Nothing for a project to do.
- `reviewer-infra` checks the Rust toolchain of each workflow job: with a
  `rust-toolchain.toml`, a job running `cargo` (or `tauri build`, `tauri-action`, …) with
  no step installing that toolchain first is 🔴, one installing another toolchain
  (`dtolnay/rust-toolchain@stable`) 🟡. To take it: a project whose jobs install another
  toolchain moves them to `rustup toolchain install`, run from the file's folder, in a PR
  of its own.
- `/app:run-batch` Step 4: a known vulnerability `/app:dep-audit` finds goes to the owner,
  a `bug` worked before the batch ends or the release held; a held release ends on
  `batch-end.sh`, the closing brief naming the vulnerability's issue. Nothing for a project
  to do.
- `merge.py` and `lane-reviewed.py` read a section line written without `#`
  (`🟡 Warnings`, `🔵 Suggestions`) as a heading: the items under a 🔴 or 🟡 one need
  their grade, the line itself does not, and a 🔵 or ℹ️ one closes them. Until now the
  line asked for a grade and the warning under it merged with none. Nothing for a
  project to do.
- `release.py` ends the changelog in a single newline. A first release, or a changelog
  with no version section yet, ended in a blank line that a formatter checking the file's
  end refused. Nothing for a project to do.
- The first batch's release sweep reads the whole repository: with no batch end yet,
  `loop.md` § Release sweep lists `git ls-files` in place of the diff, and `protocol.md`
  takes a `release-sweep` prompt that says `first batch` with no `<tag>`. Until now the
  lanes skipped it. Nothing for a project to do.
- `/app:dep-audit` also reads `.github/workflows/`: each version a workflow pins outside an
  action's SHA (runtimes, runner images, tools), checked on the web and classified like
  the rest, and a pin that disagrees with the file it must match. `DANEEL_REF` gets one
  line when it differs from the plugin's version, to realign with `/app:init`. Nothing for
  a project to do.
- The design and spec gates run for the whole batch at its start: `/app:run-batch` Step 2
  puts every mock to the owner together, then every spec change, then the questions left
  open; an item not validated goes back to Ready and is skipped. With
  `spec-proposal.repo`, a spec change is no longer settled before Ready (`loop.md` § 2).
  `/app:run-entry` Step 1 still runs both gates for an item that arrives without. Nothing
  for a project to do beyond `flow` 0.9.0's line.
- With `design-proposal.repo`, a new key `design-proposal.views` names the project's doc
  that lists its views (an English kebab-case ID each). The mocks repository is then laid
  out by view: a proposal in `proposals/<id>/`, and on the owner's yes `publish.sh promote`
  copies it to `views/<view-id>/<state>-<theme>.png` and rewrites the README's index of
  views. A proposal validated in the thread is promoted by `/app:run-entry` Step 1.
  Without the key nothing changes. To take it: list the views in the frontend spec, set
  the key, and move the mocks repository's current mocks under `views/`.
- `/app:run-batch` Step 4 checks the repository is left clean after the batch's end:
  nothing uncommitted, `main` even with `origin/main`, no other branch, stash or worktree,
  each line in the closing brief. Nothing is fixed. Nothing for a project to do.

## app 0.16.0 — 2026-11-28

- With `spec-proposal.repo`, the spec gate opens before a ticket is Ready (`loop.md` § 2).
  `/app:spec-proposal` posts the change's diff on the ticket; on the owner's yes it
  publishes the change and sets the ticket's Spec to `validated`, with the rule IDs and
  the sha. A ticket whose Spec is already `validated` passes the gate at once. Until now
  the change was shown in chat only, and the issue got a comment with the rule IDs.
  Without the key nothing changes. To take it, for a project that sets the key: add the
  `Spec` field of `flow` 0.8.0's forms to its feature and bug forms.
- A spec may be ahead of the code: `/app:run-entry` Step 6 gives `app:spec-checker` and
  `app:contract-reviewer` the rule IDs the ticket's Spec names. Given rule IDs,
  `spec-checker` audits those rules and counts the others, and `contract-reviewer` asks
  no command and no error of a rule outside them. Without rule IDs both do what they did.
  Nothing for a project to do.
- CI reads a spec kept in its own repository. When the project's review workflow checks
  that repository out at the spec folder, with a read-only secret, before
  `review-prepare.sh`, the script copies it beside the files under review and removes its
  `.git`, and `review-prompt.sh` tells the contract and ADR lanes that the spec is ahead
  of the code and that a report quotes at most a sentence of it. Without that checkout
  both scripts do what they did. To take it, for a project that sets `spec-proposal.repo`:
  add the checkout step and its secret to the review workflow (`README.md` § A spec in its
  own repository).
- Wording only: `loop.md` § 7 is "One story per PR, whatever its size".
- `/app:init` ends with a checklist: every line of `README.md` § Taking it, in order, with
  its state — done, added, to do by the project, or the owner's to check or decide. The
  section now lists what the pieces of `app` need beyond the checks and the ruleset: the
  plugins, the harness recipe, the visual-proof keys, the review workflow, where the mocks
  and the spec live, the release keys. `/app:init` still adds the roles' keys and
  `required-checks.json`, lists `design-proposal.repo` among the roles, and builds nothing
  else of the project. Nothing for a project to do.

## app 0.15.0 — 2026-11-28

- `merge.py` finishes a branch whose rebase the agent resolved by hand. A rebase that
  conflicts is still aborted and left to the agent. On the re-run, origin holds the
  commits as they were before that rebase: the script refused them as commits "not in
  local", and its advice (`git pull --rebase`) brought the conflict back, so the only way
  out was a new PR. It now accepts what the local branch once pointed at, and its push
  with lease replaces it. A commit origin holds that the local branch never held still
  refuses the merge. Nothing for a project to do.
- `loop.md` § 7 sets no size for a PR any more: the target of about 400 lines per
  reviewer lane, the split above about 800 and the one PR per layer of a large feature
  are gone. "One story per PR" stays. To take it: remove those figures from any guide of
  the project that restates them.
- `/app:run-entry` Step 8 checks the file of the PR body before the PR exists
  (`grades.py`, exit 1 with each line printed): a (b) line carries the `#NNN` of its
  issue, a (c) line a citation after a dash — a path, `#NNN`, an ADR, a figure or
  `owner`. `loop.md` § 5 gives the form. It reads one local file and calls nothing; the
  grade check of CI findings does not change. Nothing for a project to do.

## app 0.14.0 — 2026-11-22

- `/app:spec-proposal <id>` is the spec gate of 0.13.0 as a skill: it drafts the change to
  the rules, has `app:spec-reviewer` read it, shows the owner the diff and the questions,
  and lands the change only on the yes. `/app:run-entry` Step 1 calls it.
- `spec-proposal.repo` (`owner/name`), optional: the spec lives in a repository of its
  own, which may be private. The spec folder is then a clone of it that git ignores and
  the agent may not edit; an accepted change is pushed to that repository's `main` by the
  skill's `publish.sh`, which refuses the project itself; public text cites a rule by its
  ID; `review-prompt.sh` tells the spec, contract and ADR lanes of CI that the spec is not
  in the checkout (`README.md` § A spec in its own repository).
- Corrects 0.13.0: an accepted spec change is not "the branch's first commit". It goes
  into the task's one commit as it is, since `merge.py` lands one commit per entry and
  refuses a branch that folds into two. Nothing else changes a spec.
- `/app:init` lists the key among the roles. Its table no longer says who reads the
  architecture document, to keep the doc's length.

To take it: nothing without the key. To move a spec to its own repository (`README.md`
§ A spec in its own repository): create the repository and push the spec folder's files to
its `main`; in the project, remove the folder from git and list it in `.gitignore`; add
`spec-proposal.repo` to `.claude/daneel.json`; the owner adds the deny line on the folder
to `.claude/settings.json`; clone the repository at the folder's path on each computer;
drop a required check of the `spec` lane; move the review workflow to `review-prompt.sh`
(0.12.0), which tells the contract and ADR lanes that the spec is absent.

## app 0.13.0 — 2026-11-22

- A spec changes only as the task's stated intent, accepted by the owner before the branch
  exists, as a design is (`loop.md` § 2, `/app:run-entry` Step 1). The agent drafts the
  change, runs `app:spec-reviewer` on it and shows the owner the diff with its questions;
  on the yes it is the branch's first commit. No later commit of the task touches a spec:
  a rule found missing while implementing, or a finding on the spec, goes back to that
  gate. Before, a new rule went into its spec "in the same commit" as its code, and
  closure updated the spec "if a rule changed".
- Headless, the spec's diff goes to the issue with `needs-owner` and the item stays Queued.
- `/app:run-entry`, wording only, to keep its length: the lane with no verdict loses
  "(by exit code or comment)", which the exit codes above it and the comment's name say.

To take it: a rules document of the project that tells the agent to add a rule to the
spec with its code, or to update the spec at closure, now says the opposite of the loop:
reword it, or drop the line.

## app 0.12.0 — 2026-11-22

- Three scripts give a reviewer's CI session what each project wrote by hand in its review
  workflow, where the copies drifted and two sessions wrote no report
  (`README.md` § A reviewer's session in CI):
  - `review-prepare.sh <base> <tree>` makes the checkout ready: a local `main` at the base
    branch, the plugin's folder out of the changed files, the commit under review in
    `<tree>`, `.review/`, and from the base branch `CLAUDE.md`, `.claude/` and every
    document `review.rules`, `review.glossary`, `review.owners` and `review.setup` name.
    New: the rules documents come from the base branch too, so a PR cannot loosen the
    rules that judge it. It refuses a checkout with uncommitted work.
  - `review-tools.sh <lane>` prints the line for `--allowedTools`. The report's folder is
    granted from the session's folder and from the filesystem root, so a session that
    changed folder still writes its report; the helpers are granted under both spellings.
  - `review-prompt.sh <lane> <tree>` prints the instruction given to the session.
- Daneel still ships no review workflow: the triggers, the runner, the lanes, the model,
  the secret and the checks' names stay the project's.
- `/app:init` lists, among the harness items, a review workflow that does not call the
  three scripts.

To take it: in the review workflow, replace the step that restores files from the base
branch by `review-prepare.sh`, the `--allowedTools` list by `review-tools.sh`'s line and
the prompt by `review-prompt.sh`'s text, then add after each what is the project's own (a
tool its rules documents make a lane run, a line of prompt). A workflow that keeps its own
three still works.

## app 0.11.5 — 2026-11-22

- `merge.py` and `lane-reviewed.py` trust a report or a grade by what the repository lets
  its author do: a permission of `admin` or `write`, asked of GitHub once per account that
  commented. They no longer read the comment's `author_association`, which depends on who
  asks: on an organisation's repository, a member whose membership is private reads as
  `CONTRIBUTOR` to the workflow's token, so `lane-reviewed.py` ignored the owner's grades
  and the lane stayed red. A member or collaborator who may only read is no longer
  trusted. An account whose permission could not be read is named.

To take it: nothing. The workflow's token reads the permission with `contents: read`
alone: probed on 2026-11-22 in a job of daneel's own CI (a user's repository), which read
`admin` for the PR's author and `read` for a stranger. Not probed on an organisation's
repository: there, a lane that stays red after its grades now names the account whose
permission it could not read.

## app 0.11.4 — 2026-11-22

- `merge.py` and `lane-reviewed.py` read every 🔴 and 🟡 of a lane's report: an item under
  a 🔴 or 🟡 heading as before, and now any line carrying the mark, wherever the reviewer
  wrote it (`**B — Rule quality**: 🟡 …`). A finding written that way merged ungraded and
  its lane passed as graded. A heading, or a line that only counts findings, is none. The
  words to quote in a grade start after the mark; the refusal prints them.
- `app:spec-reviewer`, `app:contract-reviewer` and `app:adr-reviewer` write one item per
  finding, its mark first (`- 🟡 ORD-020 — scope missing`), under their categories.
  `app:contract-reviewer` no longer ends with "A 🟡 never blocks": its last line says so.

To take it: nothing. A report already on an open PR whose findings were written inline
now asks for their grades.

## app 0.11.3 — 2026-11-21

- `app:reviewer-arch`, wording only: "For both" names what it covers, the two use-case
  checks above it (a use case importing another, a use case naming a sqlx type).

To take it: nothing.

## app 0.11.2 — 2026-11-21

- Wording only: every doc says `PR` (`flow`'s `method.md` § 1 says what it stands for);
  `loop.md`'s "Dependabot PRs" section is named so where a skill points to it.

To take it: nothing.

## app 0.11.1 — 2026-11-21

- The skills and agents, wording only (`flow`'s `method.md` § 7): `app:adr-reviewer` says
  `the owner` where it said `the user`; `app:contract-reviewer` and `app:spec-checker` say
  in one sentence which document they take; `/app:run-entry` Step 10 says when the merge
  runs; `rules documents` everywhere. No rule changes.

To take it: nothing.

## app 0.11.0 — 2026-11-21

- `app:reviewer-guides`, a new check, plain language (`flow`'s `method.md` § 7): one thing
  under two names in a changed guide is a 🟡; an added sentence that must be read twice
  to act on is a 🔵, with its rewording.

To take it: with `flow` 0.6.0. A 🟡 of the new check is graded like any other.

## app 0.10.1 — 2026-11-21

- Wording only: `loop.md` § 1 lists the two readings of step 1, an exception reads
  `except` (it read `but`), `/app:run-entry` and `/app:design-proposal` say `the owner`
  where they said `the human`, and `protocol.md` says `rules documents`. No rule changes.
- `release.py` prints `Everything is made except the publishing` (it printed `but`).

To take it: nothing.

## app 0.10.0 — 2026-11-21

- `lane-reviewed.py` and `merge.py` read a lane report or a grade only from
  `github-actions[bot]` or from the repository's owner, a member or a collaborator. On a
  public repository any account can comment: one shaped as a clean report, or as grade
  lines, no longer passes a lane or clears a 🔴.
- `/app:design-proposal`: with `repo`, an image is linked as
  `https://github.com/{repo}/blob/<sha>/{id}/<file>?raw=true`, which GitHub serves to a
  viewer with access to a private repository; `raw.githubusercontent.com` answered 404.

To take it: nothing when the review workflow posts its reports with the workflow's own
token. One that posts them as another account makes that account a collaborator.

## app 0.9.0 — 2026-11-15

- `/app:design-proposal`: for a state of an existing screen, the preview also renders the
  current component, and the comment shows it beside the proposed one, one table row per
  theme (`{id}-{light|dark}-{state}-current.png`).
- `/app:run-entry`: a slice split off the item during its run is Queued right after it
  (`flow`'s `method.md` § 2), with `gh project item-add`, `gh project item-edit` and the
  position call of `gh api graphql`, written literally; its `allowed-tools` now cover them
  and `gh project view`.
- `app:reviewer-arch`: a sqlx type in a use case's test module is a finding only when the
  project's backend rules include tests; in the use case itself it is one as before.

To take it: with `flow` 0.5.1. A project whose backend rules forbid sqlx in the tests of
its use cases says so in those rules, or the lane no longer raises it.

## app 0.8.0 — 2026-11-14

- In CI a lane reviews a pull request once. After its report, a later push does not start
  it again: its check passes when every 🔴 and 🟡 of the report is graded, and the
  project's tests alone validate the fix. `scripts/lane-reviewed.py <pull request> <lane>`
  answers for a review workflow: exit 3 not reviewed yet, 0 reviewed and graded, 1 a
  finding ungraded, 2 the comments could not be read (`README.md` § One review per pull
  request). Local reviews are unchanged.
- `loop.md` § 5 and `/app:run-entry` Step 8 say so: every lane's newest comment is graded
  in a pull request comment before the push that applies it. `loop.md` no longer asks for
  a rule in a lane's document for each CI finding the local run missed.

To take it: in the review workflow, each lane's job runs `lane-reviewed.py` before the
reviewer's session, and starts the session on exit 3 only; on 0 the job ends green, on 1 or
2 it fails. Until then every push reviews again, as before.

## app 0.7.0 — 2026-11-09

- `/app:init` re-run on a project already set up re-aligns it: it reads `DANEEL_REF` in the review workflow and the marketplace pin and
  this changelog's sections newer than the pinned version, then asks the owner, in one
  message, about a pointer that no longer exists or no longer says what its reader asks, a
  default the project's docs now contradict without a key, and the "To take it" steps
  between the pins as one checklist; it does the mechanical steps (keys) and names the pin lines for the owner in one
  pull request and leaves a change to the project's rules docs or CI as a proposal.

To take it: nothing to change; run `/app:init` to see the drift from this version on.

## app 0.6.1 — 2026-11-09

- The changelog is this file, `plugins/app/CHANGELOG.md`, shipped with the plugin, so a
  skill can read what a project must do between two versions from its own folder.

To take it: nothing to change.

## app 0.6.0 — 2026-11-08

- `/app:init`: after `/flow:init`, sets a project up for `app`. It reads the harness
  (`required-checks.json`, the ruleset's bypass actors and required checks, the merge
  settings, the deny lines, `gh --version`) and guesses which project doc plays each role
  the reviewers read (the spec, contract and ADR READMEs, the code rules per lane, the
  glossary, the guides, the visual-proof rules), asks the owner once about what is missing
  or divergent with a default beside each line, adds only what is missing (`daneel.json`
  keys, `required-checks.json`), and names for the owner what the agent may not touch (the
  deny lines, the ruleset, the merge settings). `README.md` § Taking it points to it.

To take it: nothing to change. A project already set up may run it to see which roles run
on defaults.

## app 0.5.0 — 2026-11-08

- The document reviewers (`spec-reviewer`, `contract-reviewer`, `adr-reviewer`),
  `spec-checker`, `reviewer-arch`, `visual-proof` and the loop take a project's conventions
  from the project's docs: the spec, contract and ADR READMEs are the first path of
  `review.rules.spec`, `.contract` and `.adr` (defaults `docs/spec/README.md`, `docs/contracts/README.md`,
  `docs/adr/README.md`), and define their folder, sections, ID pattern and structure; the
  code rules are `review.rules`; the glossary `review.glossary`; the visual-proof rules
  `visual-proof.rules` (default `docs/visual-proof-rules.md`); `review-lanes.sh` fires the
  spec, contract and ADR lanes on that README's folder. Loop § 4 says the code rules
  win over it where they disagree. Every `docs/` path left in an agent doc is a default.

To take it: move the pin to `app--v0.5.0`. Where the defaults hold, no key to set; a
project whose docs live elsewhere sets `review.rules.spec`, `.contract`, `.adr` or
`visual-proof.rules`. The project's review workflow should give the reviewers the rules
documents from the base branch, as it does `daneel.json` (`plugins/app/README.md` § Lanes).

## app 0.4.5 — 2026-11-08

- Loop § 1 step 3 and `run-entry` Step 3: a Done-when clause becomes a failing test in the
  layers the project's test rules ask for (Rust for logic, E2E for what a user does), no
  longer "Vitest for rendering" whatever the project's rules; a clause no test can prove,
  such as a guide's wording, is closed by its diff, and the PR body says why it was not
  seen red.

To take it: nothing to change; a project's test rules say where a frontend test is wanted.

## app 0.4.4 — 2026-11-08

- `app:spec-checker` runs once per entry, with the lanes, when the code of a branch that
  touches or names a spec is finished, before the first push (`run-entry` Step 6, loop § 5);
  no longer at closure, after the push, and no longer in the release sweep. A headless
  `run-entry` now runs it; before, it did not name it.
- Loop § Release sweep: items the owner adds after the sweep get a second one before the
  batch ends, on what merged since the commit the first read up to.

To take it: nothing to change; the agent follows the new wording.

## app 0.4.3 — 2026-11-08

- `protocol.md` § The report: in CI a reply without the written report file is no report,
  and the lane fails. Rule 7: in CI each shell call is one command, never chained; Grep and
  Read search and read files.

To take it: nothing to change. A review workflow that sends a session back while it has no
report file (a `Stop` hook) catches what this wording does not.

## app 0.4.2 — 2026-11-08

- `spec-reviewer` and `spec-checker` take the scopes a rule may carry and whether a spec
  has a `## UX Draft` from the project's `docs/spec/README.md`, not from their prompt. Where
  the README says nothing: `frontend`, `backend`, `frontend + backend`, and a UX Draft, as
  before. With no frontend scope allowed, a screen clause in a spec is a 🔴.

To take it: nothing to change. A project whose specs hold business rules only says so in
`docs/spec/README.md`.

## app 0.4.1 — 2026-11-08

- `merge.py` refuses while a 🔴 or 🟡 in a reviewer lane's newest comment (headed
  `<!-- review:<lane> -->`) has no line in a newer comment carrying (a), (b) or (c) and the
  finding's first 40 characters; it prints each such finding. 🔵 and ℹ️ need no grade.
- `loop.md` § 5: a CI 🔴 or 🟡's grading line quotes its opening words.

To take it: nothing to change; the agent grades as `merge.py` prints. A lane comment that
does not start with `<!-- review:<lane> -->` is not read, as before.

## app 0.4.0 — 2026-11-08

- `release.py` stops at once, naming the error, when `gh pr checks --json` fails; before, an
  older `gh` without that flag read as checks never ending, and a release waited an hour on
  green checks. A pull request with no checks reported yet is still waited for.
- The plugin needs `gh` 2.50.0 or newer (`plugins/app/README.md` § Taking it).

To take it: `gh --version` on the machine that runs the agent; below 2.50.0, upgrade `gh`.
Then move the pin to `app--v0.4.0`.

## app 0.3.1 — 2026-11-01

- `loop.md` § 5: an issue on daneel, as daneel's issues are no longer labelled `flow`.

To take it: nothing to change; the agent follows the new wording.

## app 0.3.0 — 2026-11-01

- `run-entry` Step 0: a task stopped with its pull request open resumes at Step 8's watch on
  its branch: an issue named in chat, or headless an In progress or In review item without
  `needs-owner`, ahead of any Queued item.
- `run-entry`'s `allowed-tools` cover the `git` and `gh` commands it names; the first push and
  every later one is the literal `git push -u origin HEAD`.
- `run-entry` and `design-proposal` read an issue with `--json title,body,comments`: outside a
  terminal, `gh issue view --comments` prints the comments and not the body.

To take it: move the pin to `app--v0.3.0`. A project's allow list need not name these
commands for `run-entry`, but its `just` recipes stay there. `git commit -m *` also matches
a command with `--no-verify`, so add a deny line for it if the hooks must hold headless. A
headless run in a second checkout could resume the same item; run one at a time per project.

## app 0.2.1 — 2026-11-01

- `run-entry` Step 8: at the usage limit, the wake-up and asking the owner are for a chat
  session only; a headless run read in order could take them as its own.

To take it: nothing to change; the agent follows the new wording.

## app 0.2.0 — 2026-11-01

- `plugins/app/README.md` § Taking it gives the order, `required-checks.json`, the merge
  settings, the ruleset (`ruleset.json`) and the deny lines for publishing a release.
- `loop.md` § 5: on what a branch adds, an override stands on the default branch; a red lane
  is never re-run on an unchanged commit to clear a (c); a pattern goes in the lane's rules
  document (`review.rules`), not the reviewer's prompt. `protocol.md`: a reviewer ignores a
  "not a finding" entry the branch itself adds, so it applies from the next pull request.
- `run-entry`: a lane with `no report` is re-run; only that lane is re-run (`--job`, not
  `--failed`); headless, a lane stopped by the usage limit ends the run with a `needs-owner`
  comment instead of a sleep, and waits for someone to re-run it.

To take it: move the project's pin to `app--v0.2.0`; add the deny lines; replace a ruleset
that lets someone bypass it or asks for no pull request with `ruleset.json`'s. A project's
allow list need not name `gh run view`, `gh issue comment`, `gh issue edit`, `gh pr comment`
or `gh pr edit` for `run-entry`.

## app 0.1.1 — 2026-10-31

- `watch-pr.py` no longer crashes on every run (a `NameError` reading `required-checks.json`).
  `run-entry` could not wait for a pull request's checks on 0.1.0.
- `release.py` run after a release commit landed untagged tags that commit and makes the
  draft; on 0.1.0 it bumped the version again and wrote a second changelog section.

To take it: move the project's pin (`ref:` in CI, and the marketplace's, if set) to
`app--v0.1.1`. A project that kept its own `watch-pr.py` for this crash can drop it.

## app 0.1.0 — 2026-10-25

The first release, the addon for Tauri + React apps (daneel ticket #13), converged
from the apps' copies.
- `loop.md`: one run, one task; design proposal, harness, reviewers and triage, PR size.
- `/app:run-entry`, `/app:run-batch`, `/app:design-proposal`, `/app:visual-proof`,
  `/app:dep-audit`.
- The reviewers `spec-reviewer`, `contract-reviewer`, `adr-reviewer`, `spec-checker`,
  `reviewer-guides`, and the stack lanes `reviewer-arch`, `-backend`, `-frontend`, `-sql`,
  `-e2e`, `-security`, `-infra`, with `protocol.md`, `branch.sh`, `review-path.sh`.
- `review-lanes.sh`: the lanes a change needs, defaults for a Tauri + React app, the
  project's own paths from `review.lanes`, the guides from `flow-audit.guides`.
- `run-batch`'s `release.py` cuts a release to its draft, never published, and
  `batch-end.sh` tags a batch without one; the closing brief comes last. A project sets
  `run-batch.version_files`, `.changelog`, `.release_workflow`, drops its `release` and
  `batch-end` recipes and its release script, and drops any deny line matching `release.py`.
- `app` depends on `flow` and reads its method through its own `method.md` link.
- `design-proposal`'s `publish.sh` pushes the mocks to the design repository or a
  `design/<id>` branch, never the project's `main`.
- A key of `.claude/daneel.json` no piece reads stops the script that reads its section.
- `merge.py` lets GitHub merge the tested head and never pushes `main`; its only push is
  the task's own branch, with lease. A project's `main` needs a ruleset that takes only a
  commit whose checks passed, with rebase and squash merges allowed.
- `required-checks.json` at the root is required by `merge.py`, `watch-pr.py` and
  `release.py` alike; CI runs on every push to `main`.

To take it: enable `app@daneel` beside `flow@daneel`; set `review.rules` (one list of
rules documents per lane) and the optional `run-entry`, `run-batch`, `design-proposal`
keys, and `visual-proof` (its `.claude/visual-proof.json` moves there) and the optional
`dep-audit` keys; move into the project's rules documents what only it checks (its domain, its own
scripts and records); set `review.lanes` for the paths only the project adds to a lane
and `flow-audit.guides` for its guides; `just run-entry` is the one line of
`plugins/app/README.md` § Headless runs, and the review workflow runs the plugin's `review-lanes.sh` with the base branch's
`.claude/daneel.json`; drop the project's copies (`review-lanes.sh`, `run-entry.sh`, their
tests).

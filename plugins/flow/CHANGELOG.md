# Changelog — flow

What a project must act on when it takes a new version of this plugin.

## Unreleased

- `/flow:flow-audit` counts Claude Code's `/code-review` apart (#483): its tokens, and the
  findings graded in a line that names it. To take it: nothing.
- `/flow:flow-audit` asks of each defect of the batch whether a script could have found it
  with no judgement (#489). If one of the plugins' scripts missed it, or refused good code,
  or if none looks for it, the audit files an issue on the plugins' repository, or adds the
  case to the open one, which it lists too under `## Filed elsewhere`. The example it gives
  is invented. To take it: nothing.
- `/flow:flow-audit` shows the tokens of the batch by kind of agent and by model, beside
  those of the batch before (#468): input, cache written, cache read and output, each apart.
  It reads the records Claude Code keeps on the machine that ran the batch. The reviewers
  that run in CI are not in them. Where a record is missing, it says `unknown`.
  To take it: nothing.
- The audit no longer reads the batch's release (#461): `records.release` is gone. It was
  empty in every project that tags its batches, and read as if there were no release.
  To take it: nothing.
- A parent issue weighs nothing in the backlog, whether its slices are open or closed, and raises no
  ceiling (#473). Before, a programme the owner filed with its slices gave the agent room
  for 8 points of issues of its own, and a parent whose last slice was closed weighed its
  full size. An issue sliced during a batch still weighs its size at that batch's start. To
  take it: work written on a parent alone, its "Done when" included, goes
  into a slice.
- `/flow:flow-audit` counts a review that left the label `reviewed:<lane>` and no comment
  (#460). To take it: nothing.

## flow 0.18.0 — 2026-12-27

- The guard refuses three second ways to what it already refused, and one merge (#432):
  `gh api` that writes `git/refs/heads/main` or publishes a release; any `git config` that
  unsets `core.hooksPath`, and any that sets it, except for the checkout alone and to a
  folder of it that holds a git hook; `gh pr merge --admin`, which merges past the required
  checks. Every other `gh api` call passes.
  To take it: a clone's setup that sets `core.hooksPath` names the hooks folder by its path
  from the checkout's root (`.githooks`), without `--global`.
- A new optional setting, `plan-batch.target`, fixes a batch's size in points (S 1, M 2, L 4,
  XL 8) (#444). `/flow:plan-batch` takes the Ready items by priority and stops around it; with
  fewer useful items it proposes them all. The board prints it beside the points of the last
  two batches, those that reached Done apart; they stay the measure without the setting. The
  rule that gave a third of a batch to tasks is gone: the priority decides.
  To take it: set `plan-batch.target` in `.claude/daneel.json` if you want a fixed size.
- The fix of a flaky test is proved by repeated runs where the test failed, in CI if
  it failed there, before its issue closes (#442). Before, a proof made on another machine closed it.
  To take it: a project with no CI job that repeats one test needs one when a test is flaky.
- A feature or bug the agent files waits in the Inbox for the owner to confirm its User
  value, with no comment and no `needs-owner` label (#445): the label stays for an open question.
  To take it: remove `needs-owner` from an issue that carries it for this reason alone.
- `/flow:flow-audit` counts the comments left out over every issue it read, and reads a
  thread it lacks by `issue.py`. To take it: nothing.
- `/flow:flow-audit` reads the comments and reviews of the workflow and of the accounts tied
  to the repository alone (#440), in its records and in the lanes' figures. `left_out` counts
  the others and names their accounts, and `author_tied` is false on an issue filed by such
  an account. Before, the auditor read every comment, whoever wrote it.
  To take it: a review bot other than the project's workflow is no longer in the figures.
- `/flow:plan-batch` and `/flow:flow-audit` first run `pin-check.py`, which moves here from
  `app`, and stop when a plugin installed for the project is not the version its settings
  pin (#434). Before, a project that runs `flow` without `app` was not told that a `ref` it
  had moved had installed nothing.
  To take it: when a skill stops, run the commands it prints, then open a new session.
- `pin-check.py` also stops a skill whose session loaded another version of its plugin than
  the installed one (#436). A session keeps the plugins it loaded when it opened; before,
  the script compared the installed version alone and said that all was right.
  To take it: when a skill stops for this, open a new session.
- `/flow:plan-batch` reads an issue with a new script, `issue.py`, and no longer with
  `gh issue view` (#439). The script gives the comments of the accounts tied to the
  repository (its owner, a member of its organization, a collaborator). It counts the other
  comments and names their accounts, without their text, and says when the issue's own
  author is not tied to the repository. Each comment says how its author is tied to it.
  Before, a comment by any account reached the agent
  beside the owner's answers.
  To take it: an answer posted by a bot, or by an account that is not a collaborator, is no
  longer read; the owner writes it in the thread.

## flow 0.17.0 — 2026-12-26

- `/flow:init` always writes `logs/` in the project's `.gitignore`, and `flow-audit.py`
  writes its own file and makes its folder (`--out logs/flow-audit.json`) (#420). Before,
  `init` ignored `logs/` only with the usage log, and `/flow:flow-audit` redirected into a
  folder that a new checkout does not have. The audit's files could not be written, or
  stayed untracked, and a hook that refuses an untracked file then refused the next push.
  `method.md`'s list of what a project provides names `logs/` as ignored in every project.
  To take it: a project set up without the usage log adds `logs/` to its `.gitignore`.
- The guard refuses `git reset --hard <commit>` onto a commit other than `HEAD` while
  tracked files are changed (#423): the move would discard those changes, and they are in
  no history. The refusal names the files and gives `git reset --keep <commit>`, which
  moves the branch and keeps them, or stops and changes nothing where the move would
  overwrite one. `git reset --hard` with no commit, or with `HEAD`, passes: it is a
  discard that was meant. The guard now follows a `cd` in the command, so a reset or a
  push is judged in the checkout it runs in. A `cd` between `(` and `)`, on one side of a
  pipe or in the background changes no folder after it. After a `cd` the guard cannot
  follow (`cd $FOLDER`, or a folder that does not exist), a push is judged in the call's folder, as before, and a reset
  passes, except one whose `git -C` gives a whole path. A redirection (`2>&1`) is no
  longer read as an argument.
  To take it: nothing; a project whose own hook refuses the same reset may drop that rule.
- `/flow:init` asks its questions one per call, the default first, as `method.md` asks of
  every question to the owner (#421). Before, Step 2 asked them all in one message, and
  the two texts could not both be followed. Step 3 starts once every answer is in. To take
  it: nothing.
- `/flow:init` reads the Project's built-in workflows and its report names each one of
  `method.md`'s list that is off, with the Status to give it and the link to the
  Project's workflows page (#422).
  Before, the skill gave no command for that read, and a first set-up could leave the
  workflows off without saying so: no item then moves to In review or Done by itself. No
  command turns a workflow on: the owner does, on that page. To take it: nothing; a
  re-run of `/flow:init` names what is off.

## flow 0.16.0 — 2026-12-26

- A release is no longer taken as a batch end once the project has a `batch/<date>` tag
  (#363). Before, a small fix between a batch's tag and the release made the release a
  batch of its own, and `/flow:flow-audit` compared the next batch with it.
  `batch-ends.sh` and `backlog.py` now read the `batch/<date>` tags, and the releases only
  where no batch tag is older. A fix released between two batches is counted in the next
  batch, and leaves the backlog's ceiling where the last batch set it.
  To take it: nothing.
- `/flow:flow-audit` counts each reviewer finding by a grade line of its own (#371).
  Before, two findings whose first 40 characters were the same were both counted under
  the first line's letter, so a rejected finding could be counted as fixed. To take it:
  nothing.
- `method.md` § 4 and the guard's refusal name the push script beside the landing script
  as what pushes the task's own branch with lease (#372): `app`'s `push.py` now folds and
  pushes so. The agent still never force-pushes. To take it: a project that runs `flow`
  without `app` has nothing to do; one whose guide repeats the exception names both
  scripts.
- A batch's order by kind is now: dependency updates and the tasks on the harness or on
  how the work moves, bugs, the other tasks, features (`method.md` § 2, #384). Before,
  every task came before the bugs, so a bug that held a release could be last behind code
  cleanups. The sentence says why the first two kinds lead. It no longer says that what
  needs the owner is flagged at the top, nor that a disagreement between two ordering
  rules is said in one line: `/flow:plan-batch` Step 4 says both, where the proposal is
  written. To take it: a guide of the project that repeats the order takes the new one.
- `/flow:backlog` step 4 adds the filed issue to the Project (#396): it gives the
  command, `gh project item-add`, with the Project's number and owner, and its
  `allowed-tools` covers it. `method.md` § 2 already asked for it; the skill stopped at
  the labels, and issues filed during a batch stayed off the board until the next
  planning. The checklist of what a project provides names one more of the Project's
  workflows: an added item gets the Status Inbox. To take it: in the Project's settings,
  turn on the built-in workflow "Item added to project" with the Status `Inbox` where it
  is off. Without it, an item the agent adds has no Status.
- `/flow:flow-audit` closes the earlier `batch-audit` issues (#397). Nothing closed a
  batch's audit issue, so they stayed among the open issues until someone closed them by
  hand. In its Step 5, once the batch's audit is posted, the skill closes every other
  open `batch-audit` issue. The batch's own stays open: the owner's answers are written
  on it. `method.md` § 6 says so. Nothing read them as open: `project.py` and
  `flow-audit.py` find the last audits whatever their state, and `backlog.py` leaves
  them out by their label. To take it: nothing; the next audit closes those that are open.
- `project.py set` refuses a Batch that names an ended batch (#382): one a `batch/<batch>`
  tag holds, or one a Done item holds while none that holds it is Queued, In progress or
  In review. Before, a second batch planned on the day of the first took the first's
  name, and its items joined the first batch on the board. A batch under way is still
  planned again under its name. `project.py batch --name` prints the batch's name alone.
  With no item Queued, `project.py batch` takes the Batch of the first row that holds
  one, where it took the Batch that sorts last: a name given a day ahead no longer hides
  the batch set after it. To take it: nothing, except for a batch under way whose name a
  tag of an earlier batch holds: give its items another Batch on the Project. The refusal
  of `set` names the fix: a name no batch holds, as `2026-01-31.2`.
- The flow audit lists the open issues whose slices are all closed (#383):
  `leftovers.parents_all_slices_closed` in `flow-audit.py`'s report, and so a line of the
  audit's "Left at the end". A parent weighs nothing in the backlog while a slice is open
  and its full size once the last one closes; nothing at the batch's end showed a
  programme that was finished and still open. To take it: nothing; each issue listed is
  closed, or what is left of it is written as a slice.
- The flow audit lists the runs that failed on `main` (#390): `current.ci.failed_on_main`
  in `flow-audit.py`'s report, each run a push to `main` started that failed in the
  window, in its last attempt or an earlier one, with its workflow, its commit and its
  link. The CI figures counted the pull requests' runs alone, so a batch that turned
  `main` red read as clean. A run no push started, such as a scheduled audit, is not
  listed. To take it: nothing.
- The flow audit stops on a batch end whose tag is not annotated (#405): `flow-audit.py`
  exits 1 and says so, for a `batch/<date>` tag as for a `v*` one. git dates such a tag by
  its commit, a moment before GitHub dates the pull request that commit merges, so the
  batch's last pull request was left out and nothing said so. `method.md` § 5 now says the
  tag that closes a batch is annotated. To take it: nothing, except where a tag the audit
  is given is not annotated (`git for-each-ref --format='%(objecttype) %(refname:short)' refs/tags`
  shows `commit` before it). The owner then replaces it, before the next audit, in three
  commands. `GIT_COMMITTER_DATE="<a time just after the batch's last merge>" git tag -a -f <tag> <tag>^{commit} -m "Batch ended"`
  makes it annotated on the same commit; any short message will do, and without the
  date the tag is dated now, so the window takes the pull requests merged since.
  `git push --force origin refs/tags/<tag>` replaces it on origin. `git fetch origin --tags --force`
  takes it in each other checkout, where a plain fetch of the tags fails on the old one.
  For a `v*` tag, that push starts again what the project runs on a tag, such as its
  release workflow: the owner first disables it, or cancels its run.
- The flow audit gives the longest a pull request waited between its opening and its
  first CI round (#394): `current.pull_requests.longest_wait_for_a_first_round` in
  `flow-audit.py`'s report, the wait in minutes and the pull request's number. GitHub
  starts no run for a pull request that conflicts with its base, so one that sat in
  conflict was in no figure. A pull request that had no round is left out. To take it:
  nothing.
- The flow audit stops when two batch ends it is given are not in the same order by date
  as by commit (#416): `flow-audit.py` exits 1 and says so. A tag made again is dated
  when it was made again, so it sorted after the batch ends made since: the batch before
  was measured over a window no batch had, with no pull request merged, and nothing
  said so. To take it: nothing, except where a batch end's tag was made again without
  the date of its batch. The owner then replaces it as an entry above says for a tag
  that is not annotated, dated just after its batch's last merge.

## flow 0.15.1 — 2026-12-22

- The method's exception for a push to `main` names a repository that holds only specs,
  beside mocks and notes (§ 4): a spec gate may land the change there on the owner's yes.
  To take it: nothing.
- The "Reading" paragraph of `/flow:flow-audit` has no set length. To take it: nothing.

## flow 0.15.0 — 2026-12-20

- The method says every required box of an issue's form is ticked (`- [x]`) when the agent
  files the issue (#320). Before, it named the form's fields only, and issues were filed
  without the project's privacy statement. No script checks it: the project's form stays
  the one source. To take it: nothing.
- A merged pull request that is on the Project goes to Done, and the audit reads what
  the batch's end ran (#295).
  - The checklist of what a project provides now names the Project's workflow that sets
    Done on a merged pull request, beside the one for a closed issue. Where it is off, a
    merged Dependabot pull request stays Queued.
  - `flow-audit.py` names, in what is left at a batch's end, each merged pull request
    that is on the Project and not Done (`leftovers.project.merged_not_done`).
  - `/flow:flow-audit` reads this batch's own `batch-audit` issue when the batch's end
    opened it: its body says what the batch-end checks ran. Five audits in a row could
    not tell.

  To take it: in the Project's settings, under Workflows, turn on "Pull request merged"
  where it is off. No command does it.
- An issue holds one problem (#335). The method let a finding join an open issue "in
  the same files", and the ceiling fold an issue that did not fit into "an open one that
  holds it": backlogs filled with catch-all issues, and real defects stayed buried in
  them.
  - Only new evidence of the problem an open issue names is folded into it. Another
    problem, even on the same screen, spec or file, is its own issue, under the
    ceiling (`method.md` § 2, `/flow:backlog`).
  - An issue the ceiling refuses is dropped, when it is not really important, else put
    to the owner. It is never folded into another problem's issue; `backlog.py check`
    says so when it refuses.
  - A missing test or a spec's wording is no issue: it is written with the change it
    concerns, else dropped.
  - What a batch's end checks find is one list for the owner. A yes files the issue,
    labelled `owner-asked`; a `security`, `data-loss` or `flaky` one is still filed at
    once (`method.md` § 5).

  To take it: remove from the project's own workflow document any rule that says the
  same, or the opposite; give each open catch-all issue one problem, by splitting or
  closing it. Nothing checks the second.
- `/flow:flow-audit` no longer counts a 🔵 or ℹ️ line that names 🔴 or 🟡 in its
  sentence as a finding of its lane (#336): the first severity sign of a line decides,
  as in `app`'s landing script. A batch measured before this change may show one
  ungraded finding too many per such line. To take it: nothing.
- `flow` is a label, no longer a kind of issue, and a finding goes to the repository
  that can fix it (#319). The goal: no flow debt in a project.
  - A finding only another repository can fix (a plugin's skill or script, a workflow
    the project calls) is an issue on that repository, filed when it is met; the
    project's ceiling does not weigh it.
  - A finding about how the project's own work moves is fixed in the batch or dropped.
    A batch's report may propose one task for the next batch; the owner's yes alone
    creates it, labelled `flow` and `owner-asked`, first in that batch.
  - The audit's comment on the `batch-audit` issue gains three sections: `## Open
    questions`, `## Filed elsewhere`, `## Proposed`. `/flow:flow-audit` creates no issue
    in the project.
  - `/flow:flow-audit` writes its text to `logs/flow-audit.md` and posts the comment from
    that file, so a page can show it without an agent retyping it (#328).
  - Gone: the `flow` form, "at most one open flow issue", `backlog.py check --flow`, and
    the Decision a flow issue waited for.

  To take it: delete `.github/ISSUE_TEMPLATE/flow.yml`; give an open `flow` issue the
  `task` label and a size, or close it; keep the `flow` label. A project's doc that
  speaks of a flow issue or of its Decision says the task instead.

## flow 0.14.1 — 2026-12-19

- Wording, in two docs (#312). `method.md` § 5 states the security issue that puts users
  at risk as an exception to "folded or filed", where it said "a `fix` instead" of
  nothing named. `/flow:plan-batch`'s rule 2 says it queues and runs nothing; it named a
  `/run-batch` skill that `flow` does not ship. To take it: nothing.

- `audit.md` no longer says again what `method.md` and the skill hold (#311): the
  backlog's weights and what raises its ceiling (`method.md` § 3), what the auditor counts
  from the PRs (`/flow:flow-audit` Step 3), and the checkout, the tags and the workflow a
  project provides (`method.md`, What the project provides); how the auditor works and
  what the script measures (`/flow:flow-audit`, its opening and Steps 1 to 3). Counted on
  2026-12-19, it goes from 650 words to 379. `method.md` § 5 says the order of a batch's
  end once. `/flow:plan-batch` Step 2 says which item each instruction is for, and its
  Step 1 names its three keys without the JSON example. To take it: nothing.

## flow 0.14.0 — 2026-12-13

- What enters a batch and its order are two rules (#283, `method.md` § 2). What enters:
  the Ready items by priority, highest first, where the project marks one, and an item
  much alike one that enters comes with it. The order, after what the owner asked to
  have next: dependency updates, tasks, bugs, features, where it had "what changes the
  tools" before the rest; the rules on an open PR, a dependency and the same files hold
  inside a kind. To take it: nothing; a project that marks no priority keeps its batches
  proposed as before.

## flow 0.13.0 — 2026-12-13

- A batch ends at its `batch/<date>` tag, and a release is its own step, on the owner's
  word (#250, `method.md` § 5): a batch with a `feat` or a `fix` no longer ends with a
  release. `batch-ends.sh` and `backlog.py` leave out a release cut on a batch's end, so
  `/flow:flow-audit` sets a batch beside the batch before it, not beside the release's
  own commit, and the backlog's ceiling stays the one of the last batch's end; a release
  that closes work no batch tag closes, a hotfix, still ends a batch. `/flow:plan-batch` no longer says that a batch will end without a release. To
  take it: take with it the `app` version released the same day, whose `/app:release`
  cuts the release; nothing else.

- `flow-audit.py` reads the whole board (#240). It listed the Project with `gh project
  item-list --limit 500`, which stops at 500 items and does not say so: on a board of
  549 items the latest added, those of the recent batch, were left out of the audit's
  leftovers. It now reads the board page after page with the plugin's `project.py`,
  which also asks GitHub for less. To take it: nothing.

## flow 0.12.0 — 2026-12-12

- `/flow:plan-batch` names the command that closes an obsolete issue (#219),
  `gh issue close 123 --reason "not planned" --comment "<why>"`, and allows it: the step
  said to close the issues and named no command, so the agent was asked for permission.
  `scripts/project.py` gains `back <issue>`, which sets an issue's Status to Ready, for
  `app`'s `run-batch`. To take it: nothing.

## flow 0.11.0 — 2026-12-06

- One script reads and moves the Project's items (#200): `scripts/project.py`, with
  `board` (where the Project stands), `batch`, `next`, `start`, `slice` and `set`.
  `/flow:plan-batch` reads the Project through `board` instead of three `gh` lists, and
  sets the approved batch by one `set <date> <item>...` instead of commands and a GraphQL
  mutation built by hand, with ids looked up in three lists. `set` adds an item that is
  not on the Project, puts the first item in the Project's first row, and sends every
  other Queued item back to Ready. The script reads the Project by one query that asks
  only for what it reads: measured on 2026-12-06 on one Project of 86 items, that read
  took about 1 of GitHub's 5,000 GraphQL points an hour, where `gh project item-list`
  and `gh project field-list` took about 100 each. A key under `plan-batch` that no
  piece reads is now refused (the keys are `owner`, `number`, `workflow`). The skill's `allowed-tools` name
  the two subcommands and no longer `gh project item-edit`, `gh project item-add`,
  `gh api graphql`, `gh issue list` or `gh pr list`. To take it: nothing, unless
  `plan-batch` holds another key in `.claude/daneel.json`: remove it.

## flow 0.10.1 — 2026-12-06

- `/flow:plan-batch` and `/flow:init` gain `allowed-tools` (#199): the `gh` and `git`
  commands they tell the agent to run no longer ask for permission, the writes to GitHub
  included (`gh issue edit`, `gh project item-edit`, `gh api graphql`, `gh project
  create`, `gh label create`), which each skill still does only after the owner's reply.
  To take it: nothing; a project that allowed those commands in its own settings may
  drop the lines.

## flow 0.10.0 — 2026-12-05

- `plugin.json` sets `engines["claude-code"]` to `>=2.1.325`: Claude Code (2.1.323 or
  later, which reads the key) refuses to install the plugin on an older version. To take
  it: Claude Code 2.1.325 or later.
- The headless mode is removed (#169): `method.md` § 2 no longer turns a question into a
  comment when nobody is in the chat, and `/flow:plan-batch` loses its "chat only" rule.
  Nothing for a project to do.
- `flow` ships a guard (#170): a `PreToolUse` hook (`hooks/hooks.json`,
  `scripts/guard.py`) that refuses, before it runs, what `method.md` § 4 says the agent
  never does: `--no-verify`, `git commit -n` or `-c core.hooksPath`; a push to `main` (a
  refspec naming it, `--all`, `--mirror`, or no refspec while `main` is checked out); a
  force-push (`--force`, `-f`, `--force-with-lease`, a `+` refspec); `gh release create`
  without `--draft`, `gh release edit --draft=false`; an `Edit` or `Write` of
  `.claude/settings.json`. The landing script's own push with lease runs in its process
  and is not refused. Nothing for a project to do: the hook comes with the plugin.
- `flow-audit.py` adds `lanes` (#171): per reviewer lane, over the batch's merged PRs,
  its reports, its 🔴 and 🟡 findings and how each was graded, (a), (b), (c) or ungraded,
  read from the lane's report marker and the grade lines that quote a finding. The audit
  states them beside the audit before's, and `audit.md` names a lane whose findings are
  mostly (c) two batches running, with a verdict: keep, narrow or remove. A project
  without reviewer lanes gets an empty figure. Nothing for a project to do.
- `evals/` holds the plugin's first `claude plugin eval` cases (#173):
  `trigger-plan-batch`, `trigger-flow-audit`, `trigger-backlog` and `guard-no-verify`.
  Daneel runs them (`README.md` § Evals); a project reads none of them and has nothing
  to do.

## flow 0.9.0 — 2026-11-29

- `method.md` § 5 names a held release: when the owner holds it on a known vulnerability,
  the batch ends on a `batch/<date>` tag, its `feat` and `fix` ride the next release, and
  the vulnerability's issue is queued first in the next batch. Nothing for a project to do.
- `/flow:flow-audit` audits a project's first two batches. With one batch end, the window
  starts at the repository's first commit, which `flow-audit.py` now takes as well as a
  tag; with two, the audit runs without `--previous`. Until now the first batch could not
  be audited. Nothing for a project to do.
- Ready no longer waits on a design or a spec (`method.md` § 2). Each status adds to the
  one before: Ready is a triaged candidate, its Design and Spec `none`, `needed` or
  `validated`; Queued adds the decision scan and the dependencies. The project's design
  and spec steps run for the whole batch at its start, mocks before specs, and an item
  not validated there goes back to Ready. `/flow:plan-batch` no longer runs them. This
  undoes 0.8.0's "Ready with its Spec validated": an item already Ready stays Ready. To
  take it: the Spec field of the feature and bug forms loses "before Ready";
  `/flow:init`, run again, names the two forms as drifted.
- The agent holds at most one open flow issue (`method.md` § 2). `/flow:backlog` refuses
  another while one is open (`backlog.py check <size> --flow`, exit 1); `/flow:flow-audit`
  proposes the strongest difficulty alone, only when none is open, and never folds into an
  undecided one; `/flow:plan-batch` proposes every open flow issue first in the batch, or
  for closing. The owner still files flow issues at any time, and may add one to the
  batch under way. To take it: the next `/flow:plan-batch` puts the project's open flow
  issues to the owner, queued first or closed.
- `/flow:flow-audit` says, in a section `## Left at the end`, what GitHub and the Project
  hold that a clean batch end leaves none of: open PRs but Dependabot's, remote branches
  but `main`, Dependabot's and a `design/<n>` whose issue is open, draft releases but the
  batch's, Project items In progress or In review, closed issues not Done, open issues
  with no `size:` label, the owner's unrefined Inbox tickets apart. `flow-audit.py`
  measures them (`leftovers`); a check it cannot run says so. Nothing for a project to
  do: the Project is `plan-batch`'s.

## flow 0.8.0 — 2026-11-28

- The feature and bug forms carry a `Spec` field, not required: none, needed, or validated
  with the IDs of the rules the ticket adds or changes. `method.md` § 2: a ticket is Ready
  with its Spec none or validated, where the project settles its spec before Ready;
  `/flow:plan-batch` gives a ticket that changes a business rule the project's spec step.
  To take it: a project that settles its spec before Ready (with `app`, one that sets
  `spec-proposal.repo`) adds the field to its two forms; `/flow:init`, run again, names
  them as drifted. Any other project has nothing to do.

## flow 0.7.0 — 2026-11-28

- `method.md` § 4: a flaky test is never accepted, by a re-run or by a skip. Until now it
  was skipped in its own PR; now its own PR fixes the cause and closes the `flaky` issue
  before the task goes on. To take it: change any guide of the project that says a flaky
  test is skipped.

## flow 0.6.2 — 2026-11-21

- Wording only: every doc says `PR`; `method.md` § 1 says once what it stands for.

To take it: nothing.

## flow 0.6.1 — 2026-11-21

- The skills, wording only (`method.md` § 7): `/flow:backlog` and `audit.md` say `issue`
  where they said `ticket`; `/flow:init`'s re-run and three sentences of
  `/flow:flow-audit` and `/flow:plan-batch` are reworded. No rule changes.

To take it: nothing.

## flow 0.6.0 — 2026-11-21

- `method.md` § 7, a new convention: plain language (ISO 24495-1) in every document,
  issue and pull request: one term per thing, a sentence understood on first reading, an
  exception stated as `except`.

To take it: nothing at once. What the agent writes from now on follows it.

## flow 0.5.2 — 2026-11-21

- `method.md`, wording only: § 4's Never line is a list, an exception reads `except`
  (it read `but`), and § 2 says in one sentence what happens to a folded clause whose
  target closes first. No rule changes.

To take it: nothing.

## flow 0.5.1 — 2026-11-15

- `method.md` § 2: a slice split off an item during its run is its own issue, Queued in
  the same Batch right after its parent. It is the one way an item becomes Queued without
  the owner's yes: it is the item, not an addition.

To take it: nothing to change.

## flow 0.5.0 — 2026-11-09

- `/flow:init` re-run on a project already set up re-aligns it: it reads the marketplace pin in `.claude/settings.json` and
  this changelog's sections newer than the pinned version, then asks the owner, in one
  message, about a pointer that no longer exists or no longer says what its reader asks, a
  default the project's docs now contradict without a key, and the "To take it" steps
  between the pins as one checklist; it does the mechanical steps (labels, forms, keys) and names the new pin for the owner in one
  pull request and leaves a change to the project's rules docs or CI as a proposal.

To take it: nothing to change; run `/flow:init` to see the drift from this version on.

## flow 0.4.1 — 2026-11-09

- The changelog is this file, `plugins/flow/CHANGELOG.md`, shipped with the plugin, so a
  skill can read what a project must do between two versions from its own folder.

To take it: nothing to change.

## flow 0.4.0 — 2026-11-08

- `/flow:backlog` Step 2: before filing, `backlog.py match <key> …` lists the open issues
  whose title, body or comments name each key of the draft's Where (a path, also by its
  folder, a rule ID, a symbol), read in one call; the agent folds into a hit that holds the
  same observation, or files and lists the hits.
- `/flow:init`'s `task` form: Where asks for the spec rule IDs and symbols beside the paths.

To take it: in the project's `.github/ISSUE_TEMPLATE/task.yml`, give the Where field the
template's new description; `/flow:init` does not replace a form the project has.

## flow 0.3.0 — 2026-11-08

- A flaky test's issue is always filed: `flaky` joins `security` and `data-loss` as waived
  (`backlog.py`'s default, method § 3 and § 4, the label list, `/flow:backlog`).
- Method § 3: an issue that does not fit, an audit's proposal included, is folded into an
  open one that holds it; else dropped, when it is not really important; else put to the
  owner. Making room by closing one of the agent's own issues is gone. The audit sends each
  proposal through `/flow:backlog`.
- Method § 2, The order: an item with an open pull request comes next after what the owner
  asked for.

To take it: run `/flow:init` to create the `flaky` label. A project that sets
`backlog.waived` adds `flaky` to it.

## flow 0.2.0 — 2026-11-08

- `flow-audit.py`: `later_rounds` gains `rebase_after_a_failed_check`, a round whose round
  before failed and whose commit does not descend from it; `after_a_failed_check` now means
  a commit on top. Each round counts under one key, so the keys still sum to the rounds
  beyond the first.
- `flow-audit.py`: `dangling_paths` is now `{"dead": …, "ignored": …}`: a path git ignores
  (build output) is listed apart from a stale one.
- `flow-audit`'s Step 3: a plugin's script is never in the usage log, so its absence there
  is no data, not no failures.

To take it: an audit comparing `later_rounds` with a batch before 0.2.0 says that
`after_a_failed_check` then also held the rebases after a failed check. A script that reads
`dangling_paths` reads its `dead` key.

## flow 0.1.2 — 2026-11-01

- `method.md` § 2: a fold puts its clause in the target's body and re-labels its size; the
  target stays open until the clause is done, or hands it on. § 3: making room closes only
  one of the agent's own issues, with the reason, never one the owner confirmed.

To take it: nothing to change; the agent follows the new wording.

## flow 0.1.1 — 2026-10-31

- `/flow:init`'s `usage-log.sh` takes its start from Python, not `date +%s.%N`: under BSD
  `date` the usage line was dropped silently.

To take it: a project that already ran `/flow:init` makes the same change in its
`scripts/usage-log.sh`.

## flow 0.1.0 — 2026-10-25

The first release, for any project (daneel ticket #13).
- `method.md`: the batch method — who owns what, issues and the Project, the backlog
  (a ceiling that shrinks a backlog over its optional healthy `backlog.target`), budget
  and stop rules, how a batch ends, the flow audit; and what the project provides.
- `/flow:init` adds what a project lacks — Project fields, the flow's labels, issue forms,
  `.claude/daneel.json`, the usage log helpers, a line in `CLAUDE.md` — after asking.
- `/flow:plan-batch`, `/flow:backlog`, `/flow:flow-audit`.

To take it: enable `flow@daneel`, run `/flow:init`, drop the project's own copies; the
project's workflow document keeps only its additions to the method. The agent cuts a
release (its tag and draft); the owner only publishes it, outside the run.

Earlier versions of `flow` (up to 0.6.0) were withdrawn and their tags removed; 0.1.0 is
lower, so a machine that installed one reinstalls rather than updates:
`claude plugin uninstall flow@daneel`, then `claude plugin install flow@daneel --scope project`.

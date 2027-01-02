# app

The addon for Tauri + React apps: what such apps run, and a project of another shape
would not. Used with `flow`.

| Piece | What it does |
| ----- | ------------ |
| `app:spec-reviewer` | A spec, before the code: complete, consistent, implementable, its scenarios agreeing with its rules and with the task |
| `app:adr-reviewer` | ADRs: structure, the gate, status and index |
| `app:spec-checker` | Every rule of a spec implemented and tested, every scenario played by a test named by its ID |
| `app:reviewer-guides` | The guides lane: what an agent does after reading them |
| `app:reviewer-backend` | Rust: the common backend and test rules on typed errors, repositories, logs, file size and tests; async, idioms |
| `app:reviewer-frontend` | React under `src/`: the common frontend and test rules; accessibility, hooks, UX, i18n |
| `app:reviewer-sql` | SQLite migrations: transactions, idempotency, destructive DDL, indexes, types, keys |
| `app:reviewer-e2e` | WebdriverIO scenarios under `e2e/`: the common E2E rules; independence, helpers, scenario shape |
| `app:reviewer-security` | Commands, test seams, XSS, storage, secrets, capabilities, cross-layer risks |
| `app:reviewer-infra` | Workflows, Tauri and package config, scripts, hooks, justfile, records, settings |
| `/app:visual-proof` | Screenshots of every state of a changed component, light and dark, compared with the validated mock during a task, where it asks only about a difference the code cannot remove; `visual-proof.vite_preview_port`, `.vite_preview_host`, `.global_css_import`, `.i18n_import`, optional `.rules` (default `docs/visual-proof-rules.md`), `.frontend_match`, `.frontend_exclude` |
| `/app:dep-audit` | npm, Cargo and the versions CI workflows pin: outdated versions and CVEs, verified on the web; optional `dep-audit.licence_check`, `.terms_doc` |
| `/app:run-entry` | One task end to end, branch to merge on green; every push runs `checks.py` first, and a branch's first push waits while another pull request is open; optional `run-entry.recipes`, `.record_paths` |
| `/app:run-batch` | A whole batch: every Queued item through `run-entry`, its end (the batch sweep, then `batch-end.sh` and its `batch/<date>` tag, the `batch-audit` issue opened with the sweep's record, the audit and the page of its report), the list of what the sweep found, the audit's open questions and the yes for the task it proposes, the closing brief last, which says what release is due |
| `/app:release` | A release, on the owner's word and never at a batch's end: the project's release check, `dep-audit`, then `release.py` to a draft the owner publishes; optional `release.release_check`, `.version_files`, `.changelog`, `.release_workflow` |
| `/app:design-proposal` | Mocks of the target state, light and dark, beside the current one for an existing screen, opened in the browser for the owner to validate, what the proposal adds and removes outlined in red; a note, on the issue; optional `design-proposal.repo`, `.views` |
| `/app:spec-proposal` | The spec gate: the change to a spec drafted as scenarios (situations from start to end, written with no number in mind, each with what the owner sees and the rules it shows, if any) and the rules they leave open and a diagram where it helps, read by `app:spec-reviewer`, and the scenarios opened in the browser for the owner to accept in the rules' place, before anything is built; optional `spec-proposal.repo`, a repository of its own for the spec |
| `/app:software-design` | The software design gate: for a task that changes how the code is cut, where the code goes (the paths that receive it, their sizes and themes from `outline.py`, what is created), opened in the browser for a whole batch as folder trees, today then after, with no code to read; what the owner settles is a `## Software design` comment on the issue, and the code is its only record |
| `/app:init` | After `/flow:init`: the checklist of what a project checks or decides to run `app` (§ Taking it), each line with its state; it asks once, adds only the roles' keys and `required-checks.json` where missing, and builds nothing else of the project; re-run, re-aligns the pins, keys and defaults with the project's docs and this changelog |

`proposal-view/` is the page the two gates open in the browser: a batch's mocks, each
current image with the proposed one, or its spec changes, the diagrams drawn, then the
scenarios, each with its status, the rules folded, the key points first. At a batch's
end it shows the report: the figures of the audit's measure, then the audit's open
questions and its tickets, then every rule and ADR the batch changed. It is also the
page of a third gate: a rule of a rules document or an ADR that a task creates or
removes waits for the owner's yes on it, and `merge.py` refuses the pull request until
its body says so (`proposal-view/README.md`). The software design gate opens its folder
trees there too. `proposal-view.folder` is where
its pages are written, for a machine whose browser cannot read the scratchpad.

`protocol.md` is what every reviewer shares: modes, steps, output, the CI report.
`scripts/branch.sh` and `scripts/review-path.sh` are what the reviewers run, always on
the project of the working directory; `scripts/spec-check.py` decides what needs no
judgement about a spec (`lint`, for `app:spec-reviewer`: a section, the trigram, an ID's
pattern, a rule's title and scope, a scenario's form and rules, the rules no scenario names, the rules left alone
that cite a changed one; `scenarios`, for
`/app:spec-proposal`: how many scenarios a change adds or changes, over all its specs; `tests`, for
`app:spec-checker`: the places that name each rule and scenario), `scripts/sql-check.py` about a migration
(for `app:reviewer-sql`: what a `-- no-transaction` migration runs outside its own transaction,
`IF NOT EXISTS`, a foreign key's index, type affinity, a missing
key, a required column that may be null, a migration of `main` edited) and `scripts/adr-check.py` about the folder of ADRs
(for `app:adr-reviewer`: title, sections, statuses, numbering, supersedes links, dates, the index against the files); `scripts/guides-check.py` prints what a guide names and
the project does not have (for `app:reviewer-guides`: a path, a link, a `just` recipe);
`scripts/checks.py` runs the checks a script decides, `size-check.py`, `arch-check.py`, `infra-check.py` and
`security-check.py`
(§ The checks of the common rules);
`scripts/dead-code.py` lists, once a batch at the batch sweep, the commands no frontend
code calls and the Rust items with no production caller (§ Dead code);
`scripts/pin-check.py`, a link to `flow`'s script (its README describes it), checks the
plugins' versions at the start of `/app:run-batch` and of `/app:run-entry` outside a batch;
`scripts/review-lanes.sh` reads changed paths on
stdin and prints the lanes they need (`--json` for CI), for `run-entry` and the project's
review workflow. The reviewers read the project's own conventions from the docs
`.claude/daneel.json` names: the first path of `review.rules.spec` and `.adr`
is that kind's README (defaults `docs/spec/README.md`,
`docs/adr/README.md`), whose folder holds the documents and whose text defines their
sections, ID pattern and scopes, and for a spec the heading of its scenarios section
(default `Scenarios`) and the folder of its diagrams (default `diagrams/`, beside the
specs); the stack lanes read `review.rules.<lane>`;
`reviewer-guides` and the protocol read `flow-audit.guides` and the optional
`review.owners`, `review.setup` and `review.glossary`.

The six stack lanes hold the checks both apps share; what one project alone checks (its
domain, its own scripts and records, an owner's decision) lives in its rules documents,
which each lane reads from `review.rules`: one list of paths per lane, keyed
`backend`, `frontend`, `sql`, `e2e`, `security`, `infra`, and `spec`, `adr`,
whose first path is that kind's README and whose folder its lane watches
(`"backend": ["docs/backend-rules.md", "docs/error-model.md", "docs/test-rules.md"]`). A check
such a document states for the lane is one of the lane's; a lane the key does not list
runs on its own checks alone. The infra lane's documents also name the files and records the
project adds to it and its deny list; the e2e lane's name
the helpers folder; the security lane's say which data the project holds as personal.

Three lanes (`backend`, `frontend`, `e2e`) first read the common rules (`rules/`).
Each prompt lists the IDs of the rules its lane judges and those that are red; any other
broken rule is a warning. `tests/test_rule_lanes.py` fails when a rule of `rules/` has
no lane, or two. The project's documents add to the common rules and win where they
differ. A prompt holds no project's convention: a design system's classes, the names of
its E2E helpers and the types of its error model are written in the project's documents.
`/app:run-entry` has the coding agent read the same rules, for the layers its task
touches, before it writes a test or a line of code (`loop.md` § 4).

## Taking it

What a project checks or decides so that the pieces of `app` work for it, in order. The
loop and its reviewers are the frame, and a project that runs `app` keeps to it; how it
plugs into it is its own: it makes its workflow, its recipes and its repositories, and a
line says only what a piece needs. `/app:init`, after `/flow:init`, reads the project,
asks the owner once, adds the two lines that are its own, and prints the checklist with
each line's state: done, added, to do by the project, or the owner's to check or decide.

| # | Line | Whose | Done when |
| - | ---- | ----- | --------- |
| 1 | The plugins | the owner | `flow@daneel` and `app@daneel` are enabled in `.claude/settings.json` (daneel's `README.md` § Use in a project), and the machine that runs the agent has `gh` 2.50.0 or newer |
| 2 | The roles | `/app:init` | `.claude/daneel.json` names the doc of each role the reviewers read: `review.rules.<lane>`, `review.rules.spec`, `.adr`, `review.glossary`, `flow-audit.guides`, `visual-proof.rules`. A role left blank is a default the owner chose |
| 3 | The harness recipe | the project | `just harness`, or the recipe `run-entry.recipes.harness` names, runs the project's checks (`loop.md` § 3 lists what an app's harness holds) |
| 4 | The visual proofs | the project | `visual-proof.vite_preview_port`, `.vite_preview_host`, `.global_css_import` and `.i18n_import` are set |
| 5 | The review workflow | the project | its own workflow runs one job per lane a PR touches, each named `reviewer-<lane>` with `timeout-minutes: 15`, and calls the `lanes` and `review` actions at one pinned commit of a release (§ A reviewer's session in CI, § One review per PR), with the secret its sessions use |
| 6 | The rules' checks | the project | a job of its workflows calls the `checks` action at the pinned commit of line 5, and its name is in `required-checks.json` (§ The checks of the common rules) |
| 7 | The required checks | `/app:init` | `required-checks.json` at the root (`{"checks": [...]}`) holds the real job names, each already reporting on `main` |
| 8 | The deny lines | the owner | `.claude/settings.json` denies publishing a release (below) |
| 9 | The merge methods | the owner | the repository allows rebase and squash merges: `merge.py` and `release.py` use both |
| 10 | The ruleset | the owner | a copy of this plugin's `ruleset.json` is applied (below) |
| 11 | The mocks | to decide | they live in the project (`screenshots/design/`), or `design-proposal.repo` names a repository that holds only mocks and notes; with it, `design-proposal.views` names the views doc, which lists the views, and the repository is laid out by view |
| 12 | The spec | to decide | it lives in the project, or `spec-proposal.repo` names its own repository (§ A spec in its own repository gives the steps) |
| 13 | The release | to decide | `release.version_files`, `.changelog`, `.release_workflow` and `.release_check` are set where a default does not fit |
| 14 | The allow line | the owner | where the agent runs in auto mode, the machine's settings allow `batch-end.sh` (§ The allow line of auto mode) |

`gh` 2.50.0 is the first with `gh pr checks --json`, which `release.py` reads; no other
command was checked against an older `gh`.

Lines 6 to 9 by hand, in this order, since a ruleset refuses a project's own push of `main` and the plugin's
`merge.py` lands only with the pull request (PR) that enables it:

1. One PR, which the owner merges by hand: the plugins enabled;
   `required-checks.json` at the root (`{"checks": [...]}`), its names the real job names,
   each job already reporting; and in `.claude/settings.json` the deny lines for publishing
   a release (the plugin's scripts run their own `gh`, which these do not stop):

   ```json
   { "permissions": { "deny": ["Bash(gh release create *)", "Bash(gh release edit *)", "Bash(gh api *releases*)"] } }
   ```

2. In the repository's settings, rebase and squash merges allowed: `merge.py` and
   `release.py` use both.
3. The ruleset, every app's the same: a copy of this plugin's `ruleset.json`, its example
   check replaced by those of `required-checks.json`, under GitHub Actions (app 15368). Nobody
   bypasses it. "Require branches to be up to date" stays off: `merge.py` needs that. The
   owner applies it, or replaces the one the project has:

       gh api repos/<owner>/<repo>/rulesets --method POST --input <copy>
       gh api repos/<owner>/<repo>/rulesets/<id> --method PUT --input <copy>

### The allow line of auto mode

Claude Code keeps a skill's `allowed-tools` until the owner's next message, not until
the skill ends (its documentation, read on 2026-12-19). At the end of a batch that
permission is gone, and in auto mode the mode's own check decides. It can refuse
`batch-end.sh`, which pushes the batch's tag: the batch then stops with no tag, and its
audit waits. Measured in one project: refused twice on 2026-12-13 (`app` 0.25.0) and
three times on 2026-12-14 (`app` 0.27.0).

Where the agent runs in auto mode, the owner adds one allow line. It names the script
for every version of the plugin:

```json
{ "permissions": { "allow": ["Bash(bash /home/<user>/.claude/plugins/cache/daneel/app/*/skills/run-batch/scripts/batch-end.sh)"] } }
```

- **Where**: the owner's own settings on the machine that runs the agent
  (`~/.claude/settings.json`), where the line serves every project; or the project's
  `.claude/settings.local.json`. Never the project's `.claude/settings.json`: the line
  holds one user's home folder.
- **The home folder is written in full**, never as `~`: what `echo $HOME` prints,
  `/home/<user>` on Linux, `/Users/<user>` on macOS. A rule is compared with the
  command as the agent types it, and the skill gives the full path. Measured on
  2026-12-19 with Claude Code 2.1.353, outside auto mode: a rule written with `~` let
  the command typed with `~` run, and refused the same command typed with the full path.
- **The version is `*`**. A line saved by answering "always allow" names one version's
  folder, and no longer matches after the plugin's next update. In the project above, on
  2026-12-14, the saved line with its version replaced by `*` let the script run at
  once in auto mode. Whether that line held `~` or the full path was not recorded, and
  the line above was not run in auto mode since.
- **The folder** is `~/.claude/plugins/cache` unless `CLAUDE_CODE_PLUGIN_CACHE_DIR` names
  another one.

The line lets one script run without a check: `batch-end.sh` reads the batch's name
from the Project, tags a fresh `main` and pushes the tag. It publishes nothing. No other script of the plugins was measured as
refused; one that is takes a line of the same shape.

## Lanes

`review-lanes.sh` fires a lane only on files its reviewer takes, with defaults for a
Tauri + React app (the script's header lists them): `backend` any `.rs`; `frontend`
`src/**/*.ts(x)`; `sql` migrations; `infra` the files `reviewer-infra`
names; `security` `api.rs`, capabilities and `specta_builder.rs`, and a file whose added
lines do what `reviewer-security` checks (below); `e2e`
`e2e/**/*.ts`; `spec`, `adr` their `docs/` folder; `guides` the
`flow-audit.guides` globs. A project adds its own paths per lane under `review.lanes`
of `.claude/daneel.json`: extended regular expressions on the path from the repository
root, which only add to the defaults (a lane name it does not know is an error):

```json
{ "review": { "lanes": { "infra": ["^tools/[^/]*\\.sh$"], "security": ["^src-tauri/src/auth/"] } } }
```

With `--since <ref>` the script also reads the lines the change adds to the paths given, for
the `security` lane alone. It fires on a line of a `.rs` file that accesses a file, starts a
process, reads an environment variable, opens a socket, is `unsafe`, or puts a value in the
text of an SQL statement; and on a line of a `.ts` or `.tsx` file that uses the browser's
storage, opens a socket, imports Tauri's file or shell plugin, or runs text as code or HTML.
Test files are left out. `/app:run-entry` and the `lanes` action pass it. A risk no such line shows is a
path under `review.lanes.security`.

In CI the project's workflow calls the `lanes` action (below): it takes `.claude/daneel.json`
from the base branch, so a PR cannot turn its own reviewers off, and runs
`git diff --name-only "origin/$BASE...HEAD" | bash <plugin>/scripts/review-lanes.sh --json --since "origin/$BASE"`.

### A reviewer's session in CI

Daneel ships no review workflow: a project's own keeps its triggers, its runner, the
lanes it runs, its secret and its checks' names. Daneel ships two composite actions,
versioned with the reviewers, which that workflow calls at one pinned commit:

| Action | What it does |
| --- | --- |
| `plugins/app/actions/lanes` | Maps the files the PR changed to lanes, with the release's lane map and the base branch's settings. Output `lanes`: a JSON object, one key per lane, `true` when the diff touches it; `{}` for a Dependabot PR, which gets no secret (`loop.md` § Conventions). |
| `plugins/app/actions/review` | Runs one lane on the PR: asks whether the lane already reviewed it (§ One review per PR), prepares the checkout, writes the prompt and the tools, runs the session, posts the report scrubbed of tokens, keeps the session's log for 7 days, and fails the job on a critical or a missing report. |

```yaml
jobs:
  lanes:
    runs-on: ubuntu-latest
    outputs:
      lanes: ${{ steps.lanes.outputs.lanes }}
    steps:
      - uses: actions/checkout@<sha> # vX.Y.Z
        with: { fetch-depth: 0, persist-credentials: false }
      - id: lanes
        uses: phileggel/daneel/plugins/app/actions/lanes@<sha> # app--vX.Y.Z
  review:
    name: reviewer-${{ matrix.lane }}
    needs: lanes
    runs-on: ubuntu-latest
    timeout-minutes: 15
    permissions: { contents: read, pull-requests: write }
    strategy:
      fail-fast: false
      matrix:
        lane: [backend, frontend, sql, infra, security, e2e]
    steps:
      - uses: actions/checkout@<sha> # vX.Y.Z
        if: fromJSON(needs.lanes.outputs.lanes)[matrix.lane]
        with: { fetch-depth: 0, persist-credentials: false }
      - uses: phileggel/daneel/plugins/app/actions/review@<sha> # app--vX.Y.Z
        if: fromJSON(needs.lanes.outputs.lanes)[matrix.lane]
        with:
          lane: ${{ matrix.lane }}
          pull-request: ${{ github.event.pull_request.number }}
          claude-code-oauth-token: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

The two `uses:` lines carry the same commit, that of a release of `app`, with its tag in the
comment: it is the one pin a project moves, and the one `/app:dep-audit` and `/app:init`
read. The `review` action takes:

| Input | What it is |
| --- | --- |
| `lane` | The lane, one of `review-lanes.sh`'s |
| `pull-request` | The PR's number |
| `claude-code-oauth-token` | The token the session runs on. Without it the job fails: a review that did not happen must not pass |
| `github-token` | Reads the PR's comments and posts the report. Default, the workflow's token, which needs `pull-requests: write` |
| `base` | The base branch's name. Default, the PR's, or `main` |
| `tools` | The project's own entries for `--allowedTools`, each in double quotes, added after the release's |
| `prompt` | The project's own lines, added after the release's prompt |

The same in every project, and moved only by the pin: the model (`claude-sonnet-5-5`), its
turns (80), the version of `claude-code-action` (v1.0.290), the tools and the prompt. The
reviewers' evals measure that model. The timeout is this release's too, 15 minutes, but the
job carries it (`timeout-minutes: 15`): a step of a composite action takes none (read on
2026-12-06 in the runner's schema, `src/Runner.Worker/action_yaml.json` of `actions/runner`).

The action puts the release's plugin in `.daneel/` of the checkout, where the session reads
its agents, and refuses a repository that tracks that folder. A project that keeps its spec
in a repository of its own checks it out at the spec folder before the action.

Run by daneel's tests in a temporary project, 2026-12-06: the `lanes` step, and the `review`
action's steps up to the prompt and the tools. Not run anywhere yet: the session and the
upload of its log, which need a token and a runner.

Each step is a script of the release. Each runs from the project's checkout, on the commit
under review, and its header says the rest:

| Script | What it gives | Exit |
| --- | --- | --- |
| `review-prepare.sh <base> <tree>` | The checkout made ready: `main` at `<base>` for `branch.sh`; the plugin's folder out of the changed files; the commit under review in `<tree>`, a folder outside the checkout, without its skills and agents; `.review/`; and from `<base>`, `CLAUDE.md`, `.claude/` and every document `review.rules`, `review.glossary`, `review.owners` and `review.setup` name, with the README of each kind `review.rules` leaves out. One that `<base>` does not have is removed. With `spec-proposal.repo`, the spec folder the workflow checked out is left as it is and copied into `<tree>`, its `.git` removed. | 0 prepared · 1 refused, nothing changed · 2 usage |
| `review-tools.sh <lane>` | One line for `--allowedTools`: `Read`, `Grep`, `Glob`; the report's folder, granted from the session's folder and from the filesystem root, so a session that changed folder still writes it; the two helpers under both spellings, each as a program and after `bash`; the reading subcommands of `git`, without `git diff`, `git log` and `git show`, which write a file through `--output` and which `branch.sh diff`, `log` and `show` replace; `grep`, `ls`, `wc`, `head`, `tail`; for `infra`, the tags of an action on github.com; for `spec`, `spec-check.py lint`; for `sql`, `sql-check.py`; for `adr`, `adr-check.py`; for `guides`, `guides-check.py`. | 0 printed · 2 usage or unknown lane |
| `review-prompt.sh <lane> <tree>` | The instruction: which agent file and on what, what `${CLAUDE_PLUGIN_ROOT}` stands for, what on disk is the base branch's, where the files under review are, where the report goes and how it begins; with `spec-proposal.repo`, the spec and ADR lanes are told how to read a spec that is ahead of the code, or that it is not in the checkout. | 0 printed · 2 usage, unknown lane, unreadable settings or an unknown `spec-proposal` key |
| `review-report.py <PR> <lane> <run url> [<session log> [<copy>]]` | The lane's newest report under `.review/`, scrubbed of token shapes and of the value of every `SCRUB_…` variable, posted as a new comment that begins with `<!-- review:<lane> -->`; a report with no 🔴, 🟡, 🔵 or ℹ️ posts none: it sets the label `reviewed:<lane>` and is printed in the job's log, or is posted too where the label cannot be set; with no report, a comment headed `no report`, `did not run (usage limit)`, or `did not run (commands refused)` when the session's log counts permission denials, saying how the session ended and what it said last. The session's log is copied, scrubbed, to `<copy>`. | 0 posted or labelled, no critical · 1 posted, a critical or no report · 2 usage, or the comment could not be posted |

`review-prepare.sh` replaces files: it is for a CI checkout, and refuses one with
uncommitted work. The session reads the commit under review in `<tree>`, which the action
gives it (`--add-dir`).

### One review per PR

In CI a lane reviews a PR once; a fix is validated by the project's tests, never
by a second review (`loop.md` § 5). Local reviews are run as often as wanted. The
`review` action asks, before it starts the reviewer's session:

    python3 <plugin>/scripts/lane-reviewed.py "$PR_NUMBER" <lane>

| Exit | The lane | The job |
| --- | --- | --- |
| 3 | has no report on this PR yet (none, or its newest comment says `no report` or `did not run`) and no `reviewed:<lane>` label | starts the session |
| 0 | reviewed, every 🔴 and 🟡 graded in a newer comment; or the label `reviewed:<lane>` | passes, no session |
| 1 | reviewed, a 🔴 or 🟡 ungraded (each printed) | fails, no session |
| 2 | the comments or the labels could not be read | fails |

A report or a grade counts only from `github-actions[bot]` (the workflow's own token) or
from an account whose permission on the repository is `admin` or `write`; `merge.py` reads
them the same way. The label `reviewed:<lane>` counts whoever set it, and GitHub lets an
account with the `triage` role set one: give that role only to someone who may skip a
lane. Both scripts ask GitHub that permission once per account that commented
(`gh api repos/{owner}/{repo}/collaborators/<login>/permission`), and name an account whose
permission they could not read: its grades then count for nothing. A workflow that posts
its reports as another account gives that account write access.

The step needs a token that reads the PR's comments and labels, and an account's permission on the
repository, and no Claude token. The
lane's first run still fails its check on a 🔴; the agent grades every finding in a comment,
then pushes its fix, and the next run passes on exit 0. A lane that first touches the PR
on a later push has no report, so it runs then, once.

**A pull request a bot opened** (Dependabot). The Claude action treats its author as
untrusted, whoever started the run, and denies every command that starts with a shell or
an interpreter (`bash`, `sh`, `python3`, `cargo`, `npm`…), whatever the workflow grants:
its input `restrict_untrusted_prs`, on by default (read in v1.0.290 on 2026-12-13). The
session therefore runs `branch.sh` and `review-path.sh` as programs, with no `bash` before
them; they are the release's scripts, which the action copies into `.daneel/`, never the
pull request's. Still denied there: `spec-check.py`, `sql-check.py`, `adr-check.py` and
`guides-check.py`, which run after `python3`, and any command a project adds for a lane that starts with such
a name. A session whose commands were refused posts `did not run (commands refused)`: a
fault of the setup, not a finding and not a lane to run again.

## The checks of the common rules

Some rules of `rules/` end with the name of a script: that script decides them, and no
reviewer has to. `scripts/checks.py` runs them all, in one command:

| Script | Rules | Fails on |
| --- | --- | --- |
| `size-check.py` | BE-36, FE-27 | a production file over its ceiling (600 lines in Rust, 300 in the frontend) that is new, or longer than on the base branch; an exemption that names no production file |
| `arch-check.py` | BE-1, BE-2, BE-3, BE-5, BE-7, BE-8, BE-19, BE-33, BE-40, FE-3, FE-6, FE-8, FE-10, FE-15, FE-17, FE-18, FE-19, FE-20, FE-22, TE-8, TE-12, TE-14, TE-16, EE-1, EE-2, EE-3, EE-5 | a file that breaks a rule more often than on the base branch |
| `infra-check.py` | none: what is mechanical in the workflows, the agent's settings, the prompts, the scripts, `tauri.conf.json`, the capabilities and the versions | a file that breaks a check more often than on the base branch |
| `security-check.py` | none: a call that runs text as code or HTML, a secret by its form, a committed `.env`, a capability open to every program or host | the same |

Each script's header says what it reads, what it leaves out and what it cannot see.

Each check compares with the base branch: what the base branch has may stay or shrink,
never grow. A project keeps no list of its files over the ceiling and none of the places
that break a rule today, and each merge makes the new count the most the next branch may
have. A new file has no allowance. A file git reads as renamed is compared with its old
path, and a `<file>_tests.rs` keeps the places its `<file>.rs` had and no longer has:
tests that move to their sibling file are not rewritten.

One place is stricter, a missing `id` (FE-19): a file the branch changes is left with
none, and a file it does not change keeps those it has. So the ids come as the work
goes, a few a file. A project exempts from FE-19 a page that is no part of the app, such
as a gallery of its components.

A project sets in `.claude/daneel.json` only what differs:

| Key | What it is | Default |
| --- | --- | --- |
| `size-check.rust`, `.frontend` | the ceilings, in lines | 600, 300 |
| `size-check.generated` | generated files, which have no ceiling; `*` allowed | `["src/bindings.ts"]` |
| `size-check.exempt` | each production file that has no ceiling, with the reason: a list that grows with each feature and gains no logic, such as a command registry. Only the owner adds one, in a pull request of its own merged before the change that needs it | none |
| `arch-check.components` | the `ui/` components that take an `id` (FE-19, FE-20) | `Button`, `IconButton`, `FAB`, `TextField`, `DateField` |
| `arch-check.exempt` | per rule, the paths it does not read; `*` allowed; a rule named here replaces its default | `{"FE-3": ["src/features/shell/*"]}` |
| `infra-check.exempt` | per check, the paths it does not read; `*` allowed | `{}` |
| `security-check.exempt` | per check, the paths it does not read; `*` allowed | `{}` |
| `infra-check.unpinned` | the actions that may go without a commit; `*` allowed | `actions/*`, `github/*` |
| `dead-code.keep` | the items `dead-code.py` leaves out, each with the reason it stays: an item only an integration test uses, a command reached another way | none |
| `dead-code.cargo` | the arguments it adds to `cargo check --lib` | none |

A project that implements a unit of work with sqlx in a file of its use cases exempts
that file from BE-19: `"exempt": {"BE-19": ["src-tauri/src/use_cases/*/sqlx_uow.rs"]}`,
with the default of FE-3 beside it when it names `exempt`.

The scripts read these from the base branch, so a PR cannot loosen its own gate; a
change counts once merged.

They run in two places, and a project keeps no copy of them: `/app:run-entry` runs
`checks.py` after the harness recipe and before every push, and a job of the project's workflows calls the
`checks` action, at the same pinned commit as the review actions:

```yaml
  checks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<sha> # vX.Y.Z
        with: { fetch-depth: 0, persist-credentials: false }
      - uses: phileggel/daneel/plugins/app/actions/checks@<sha> # app--vX.Y.Z
```

The action takes one input, `base`, the base branch's name (default, the PR's, or
`main`). It needs no token and no secret, so it runs on a Dependabot PR too. A check a
later release adds runs with the pin: the workflow does not change.

A project that has its own architecture script removes from it the rules `arch-check.py`
checks, and from the list that script keeps their sections; the rules that are its own
stay there.

Measured on 2026-12-12 on three projects' `main` (173, 644 and 920 files read, test
files included): a run of `size-check.py` takes 0.13 to 0.25 seconds, a run of
`arch-check.py` with its sixteen rules 0.4 to 2.7. On the two projects that have their
own architecture script, `arch-check.py` counts the places those scripts' lists hold for
the same rules: 11 and 16 imports between features, 1 import between use cases. For the
six rules only one of those scripts checked, on the three projects: BE-3 1, 0, 0; BE-19
105, 34, 0 places (73 of the first in unit of work files a setting exempts); FE-8 0, 0,
14; FE-10 none; FE-20 2, 0, 0; TE-14 7, 6, 0. For the four rules no script checked:
BE-33 0, 12, 0; TE-8 91, 174, 23 test modules written in a production file; TE-12 68,
75, 3; TE-16 27, 45, 0. The base branch keeps them all: a project has nothing to clear
before it takes the check.

Counted on 2027-01-01 on the same three projects' `main`: 2, 0 and 117 paths inside a
context named from outside it (BE-2); 1, 0 and 0 test files
with another name than their file's, and none declared before code (TE-8). For what was added the next day: 2, 3 and 4 contexts without
their three folders (BE-1); no use case of one context (BE-3); 13, 0 and 0 `allow(clippy::…)`
with no reason (BE-40); no event emitted (FE-15); the places between two tags are 46, 43
and 0, all but three in a page that shows the design system (FE-17); 60, 0 and 0 unused
keys, and no missing one (FE-18); 12, 0 and 0 raw colours (FE-22); 27, 0 and 0 types a command reads that take unknown fields
(BE-7); 1, 0 and 0 places of EE-1, none of EE-2, EE-3 and EE-5, in 66 files of two projects;
no place of `security-check.py`.

Counted on 2027-01-02 on two projects' `main`: 189 and 369 assertions that hold an
`unwrap()` or an `expect()` (TE-12); 0 and 3 places where the tests of a use case name another (BE-3); 12 and 23 calls with no encoding (`python-encoding`); 245 and 793 items
shown by the crate that nothing outside it uses (BE-5). Made `pub(crate)` all at once in a copy of each, with
their re-exports, they left both projects compiling on Linux, tests and tools included.

For FE-19, counted the same day with each project's own `components`: 43, 41 and 23 raw
elements in feature code; 135, 113 and 0 missing ids in feature code, 49 of each of the
first two in a gallery page and 6 at most in any other file; 13, 10 and 0 missing ids in
`src/ui/`.

## A unit's outline

`scripts/outline.py <path>` prints what a folder or a file holds, so that no agent reads a
large file whole to say it. For a folder: its Rust and TypeScript files, the longest
first, each with its lines, its lines outside tests and its ceiling. For a file: its
top-level items and the functions inside them, each with the line it starts at and its
length. Lines and ceilings are `size-check.py`'s, read from the working tree's
`size-check` settings: it is a report, no gate, and it names no theme. Its header says
what it does not see.

Measured on 2026-12-18 on one project's `main`: a folder of 41 files and 29,421 lines
is listed in 0.16 seconds, and the outline of its file of 9,427 lines is 372 lines.

## Dead code

Nothing in a project's checks finds dead code: the compiler takes every public item of a
library crate as used, and a registered command is used whatever the frontend calls.
`scripts/dead-code.py` lists it once a batch, at the batch sweep (`loop.md` § Batch
sweep); it is a report, not a gate, and CI does not run it.

It lists the commands the backend registers and no production frontend code calls, then
the Rust items the compiler finds with no production caller once the crate's modules are
private and those commands are out of the registered list. It works on a copy of
`src-tauri/` under `src-tauri/target/dead-code/` and leaves the checkout as it is; its
header says what it cannot see.

What it reports wrongly is an item only an integration test or another binary's feature
uses: the project names it in `dead-code.keep`, with the reason it stays.

Measured on 2026-12-12 on three projects' `main`, on one machine: 4, 3 and 0 commands;
22, 30 and 2 Rust items, none of them checked one by one here; the first run, which
builds every dependency, 76, 85 and 53 seconds, the next one 4, 7 and 1.

## The lints the common rules name

Four rules of `rules/` name a lint, and `unreachable_pub` sees a part of BE-5. Once a project turns the lint on, it decides the
rule, a `warn` only where the project runs Clippy with `-D warnings`; until then the
reviewer judges it. Cargo, Clippy and Biome read no settings from a plugin's folder, so
these are lines of the project's own files.

At the top of `src-tauri/src/lib.rs`:

```rust
#![cfg_attr(not(test), deny(clippy::unwrap_used, clippy::expect_used, clippy::panic))] // BE-23
#![cfg_attr(not(test), deny(clippy::print_stdout, clippy::print_stderr))] // BE-29
#![cfg_attr(not(test), warn(clippy::too_many_lines, unreachable_pub))] // BE-40, BE-5
```

They are off under test: a unit test and a flow test keep their `unwrap()`, their prints
and their length. They cover the library; the binary's `main.rs` only starts it. Only a
`//` or a `//!` comment may come before them: under a `///` comment or an item they do
not compile.

In `biome.json`, under `linter.rules`: `"suspicious": { "noConsole": "error" }` (FE-24).
The logger's own call carries `// biome-ignore lint/suspicious/noConsole: <the reason>`.
Biome also reads the configuration files at the root, which are no frontend code: one
that logs on purpose (an end-to-end runner's `wdio.conf.ts`) gets an entry of
`overrides` that names it and turns `noConsole` off.

To take them, a project fixes what the lints report, or marks it:

- `unreachable_pub`: `cargo fix --lib` turns each `pub` it names into `pub(crate)`;
- `too_many_lines`: cut the function, or give it
  `#[expect(clippy::too_many_lines, reason = "<why it stays whole>")]`;
- the others: an `expect()` becomes an error the caller handles, a print a `tracing`
  call.

Counted on 2026-12-12 on three projects' `main`, production code of the library, with
Clippy 0.1.99 (two of them built without their Tauri feature): `unwrap_used` and `panic`
none; `expect_used` 0, 7, 0; the two prints 0, 5, 2; `too_many_lines` 8, 22, 4;
`unreachable_pub` 57, 200, 4; `noConsole` 2, 1, 0: the logger, and in the first its
test. Tried on one of them: with the three lines above and every target built, Clippy
reports the production places and none of the 131 `unwrap()`, 72 `expect()` and 1
`panic!` of its tests, and `cargo fix --lib` applied its 4 `unreachable_pub`.

## A spec in its own repository

By default a project's spec is a folder of the project (that of the first path of
`review.rules.spec`, default `docs/spec`), and an accepted change goes into the task's
commit. With `spec-proposal.repo` (`owner/name`) the spec lives in a repository of its
own, which the project's owner may keep private:

- The spec folder is a clone of that repository, at the same path, so every reviewer and
  every path a test or a guide names reads as before. The project's `.gitignore` lists
  the folder, and `.claude/settings.json` denies its edits (`"Edit(/docs/spec/**)"` under
  `permissions.deny`, for the default folder). `/app:spec-proposal` checks both each time
  it runs, and updates the clone.
- A change is settled at the batch's start, before its ticket's branch exists, as a design is (`loop.md` § 2): the
  ticket's Spec field says `needed`, the change is drafted in another clone, in the
  scratchpad, and its diff is posted on the ticket. On the owner's yes, the skill's
  `publish.sh` commits it and pushes the spec repository's `main`, and the ticket's Spec
  becomes `validated`, with the rule and scenario IDs and the sha. During the task, a rule corrected
  to what a validated scenario or the mock shows is published the same way, with no
  question. The script refuses the project itself. A ticket that arrives with its Spec
  already `validated` passes the gate.
- The spec may be ahead of the code, since a change is published before the work starts:
  `/app:run-entry` gives `app:spec-checker` the IDs the
  ticket's Spec names, and it judges those rules only, with those
  scenarios and the ones that name the rules.
- A PR, a commit and a test name cite a rule by its ID, never its words; a ticket shows
  the change it asks for. Where a project's issues are public, so is that diff: the rest
  of the spec is not.
- CI reads the spec when the project's review workflow checks the spec repository out at
  the spec folder, with a read-only secret, before `review-prepare.sh`:

  ```yaml
  - uses: actions/checkout@<pin>
    with:
      repository: <owner>/<the spec repository>
      token: ${{ secrets.<its read-only secret> }}
      path: docs/spec
      persist-credentials: false
  ```

  `review-prepare.sh` copies the folder beside the files under review and removes its
  `.git` from both. The ADR lane then checks against the spec, told that it
  is ahead of the code and that a report quotes at most a sentence of it
  (`review-prompt.sh`). A PR that gets no secret (a fork, Dependabot) has no spec: that
  lane says so and checks the rest. The `spec` lane does not fire in the project, since no
  PR of it changes a spec file, and `app:spec-checker` runs locally.
- What the project's history already published stays there.

For a project with no spec yet, the steps are the project's: create the repository,
private, with a README, so that its `main` exists; in the project, list the spec folder in
`.gitignore`, add the key and the deny line; clone the repository at the folder's path on
each computer; add the `Spec` field and the checkout step named below.

To move a spec that is already in the project: create the repository and push the folder's files to its `main`;
in the project, remove the folder from git, list it in `.gitignore`, add the key and the
deny line; drop a required
check of the `spec` lane; add the `Spec` field of `/flow:init`'s forms to the project's
feature and bug forms; add the checkout step above, and its secret, to the review workflow.
The clone comes last: once that pull request is merged, on an up-to-date `main`, clone
the repository at the folder's path on each computer. A clone made before is overwritten
without a word by the next checkout of a `main` that still tracks the folder, which git
ignores by then; and the deny line refuses to remove it.

Measured on 2026-11-22, on throwaway projects, with `claude -p --setting-sources project`:
the deny line refused the Write tool in the folder and allowed it beside it; and a
session of the contract lane (since removed), prepared and prompted by the three scripts with the key set and
no spec folder, wrote its report in 6 turns, said under the headline that the spec was
absent and which checks it could not run, and raised nothing on that absence. The gate
itself was not run end to end: it waits for an owner's yes. The path where CI reads the
spec was not run in a session either: `tests/test_review_scripts.py` covers its two scripts.

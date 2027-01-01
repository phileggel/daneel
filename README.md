# daneel

The way of working shared by phileggel's projects, served as a Claude Code plugin
marketplace, so a flow change is made once instead of once per repository.

Named after R. Daneel Olivaw, who kept to the Laws for twenty thousand years.

## The goal

A workflow that is **fluid, secure, of quality and fast**. Every rule the plugins ship is weighed
against all four:

- **Fluid**: a rule costs a run as little as it can. A check the agent runs itself,
  re-tested at the batch end and corrected with the owner in chat, beats a gate that
  stops the run; a rule need not hold perfectly to be worth having.
- **Secure**: what cannot be undone is held firm. A security or data-loss finding is
  always filed; nothing is pushed to `main` by the agent, a task's own branch is
  force-pushed (with lease) only by the scripts that push and land it, and a release is
  published by the owner alone.
- **Quality**: a rule is measured at each batch end, so whether it works is known, not
  assumed.
- **Fast**: a rule that adds steps to every run shows at the batch end what it pays back.

## The workflow

![The workflow daneel brings: issues, a batch the owner approves, each task run to its merge on green, the batch end, the audit that feeds the backlog](docs/workflow.svg)

The owner decides what is built and publishes it; the agent does the rest, and the
harness proves it. `flow` carries the batch around the work, `app` the run of each task.

## Plugins

| Plugin | Holds |
| ------ | ----- |
| `flow` | Any project: the batch method (`method.md`), `init`, `plan-batch`, `backlog`, `flow-audit`, and the guard, a hook that refuses what the agent never does (`plugins/flow/README.md`) |
| `app` | The addon for Tauri + React apps: the loop (`loop.md`), `run-entry`, `run-batch`, `release`, `design-proposal`, `spec-proposal` and the page they open for the owner (`proposal-view/`), `software-design`, the document reviewers, the seven stack lanes and `reviewer-guides` with their `protocol.md`, `visual-proof`, `dep-audit` (`plugins/app/README.md`) |

`flow` holds what any project can use. What only the apps share is `app`, used
beside `flow`; what one project alone runs stays in that project.

## Use in a project

Once per machine:

    claude plugin marketplace add phileggel/daneel
    claude plugin install flow@daneel --scope project
    claude plugin install app@daneel --scope project     # a Tauri + React app

Then `/flow:init` in the project adds what it lacks, asking first.

In a project's `.claude/settings.json`, so teammates get it too:

```json
{
  "extraKnownMarketplaces": {
    "daneel": { "source": { "source": "github", "repo": "phileggel/daneel" } }
  },
  "enabledPlugins": { "flow@daneel": true, "app@daneel": true }
}
```

A skill or an agent is then named by its plugin, `/flow:flow-audit`, `app:spec-reviewer`.
A project adds no allow-list line for a plugin's scripts: a skill's `allowed-tools`
names each one. Except one line, which `app` needs where the agent runs in auto mode:
`plugins/app/README.md` § The allow line of auto mode.
Never add a line of the shape `Bash(python3 *<script>*)` or
`Bash(bash *<script>*)`: its leading wildcard also allows `python3 -c '<anything>' <script>`.

What differs between projects is the project's own: `.claude/daneel.json` (one key per
piece: `flow-audit`, `plan-batch`, `backlog`, `review`, `run-entry`, `release`,
`design-proposal`, `spec-proposal`, `proposal-view`, `visual-proof`, `dep-audit`, `size-check`,
`arch-check`, `infra-check`, `security-check`, `dead-code`).
Each skill's doc names its keys; the docs a project's reviewers read are `review.rules.<lane>`
(`spec` and `adr` naming that kind's README first), `review.glossary`,
`flow-audit.guides` and `visual-proof.rules`; the views doc, which lists a project's
views, is `design-proposal.views`.

## In CI

A plugin works from a plain checkout of this repository: every file a skill or an
agent reads is reached from its own folder, and every script measures the checkout it
runs in. A project's review workflow calls `app`'s two composite actions at one pinned
commit of a release, and the reviewer's session reads the agent from that release:

```yaml
- uses: phileggel/daneel/plugins/app/actions/review@<sha> # app--vX.Y.Z
  with:
    lane: ${{ matrix.lane }}
    pull-request: ${{ github.event.pull_request.number }}
    claude-code-oauth-token: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

Read that way the agent file is plain text: Claude Code fills `${CLAUDE_PLUGIN_ROOT}`
only for an installed or `--plugin-dir` plugin, so the prompt says what it stands for.
The action runs what a reviewer's session needs, so no project writes it by hand
(`plugins/app/README.md` § A reviewer's session in CI): the prompt (`review-prompt.sh`),
the allowed tools (`review-tools.sh`), the checkout's preparation (`review-prepare.sh`),
the model and its turns, and the report posted (`review-report.py`). A pull request (PR)
of the project cannot soften a reviewer: the reviewer comes from the pinned commit and its
rules from the base branch, never the branch.

## Versions and releases

Each plugin has its own version, in its `plugin.json`: semver, the middle number moving
when a project must act (a setting renamed, a figure changed), the last for anything
else. Each plugin's `CHANGELOG.md` says, per version, what a project must do.

A version is a coherent set of changes or a batch, never one PR for its own sake. Between
two versions a change adds its line under `## Unreleased`, the changelog's first section,
and leaves `version` alone.

The owner says when a version is released. One PR then sets `version` in `plugin.json` and
names the section `## <plugin> <version> — <date>`; once it is merged, the tag
`<plugin>--v<version>` is made on `main`:

    claude plugin tag plugins/flow --push

`tests/test_repo_rules.py` holds both halves: a change with no line, a line outside
`## Unreleased`, or a `version` that moves while `## Unreleased` stays, fails.

- **Local runs** follow `main`: `claude plugin update flow@daneel` (or the
  marketplace's auto-update) takes the newest version. Claude Code caches a plugin by its
  version, so what waits under `## Unreleased` reaches nobody before its release.
- **CI** pins a release of `app` by its commit, the tag in a comment
  (`uses: phileggel/daneel/plugins/app/actions/review@<sha> # app--vX.Y.Z`), and moves it
  in a PR of the project, so a reviewer change is reviewed where it lands.
- **A project pins its version** with a `ref` in `extraKnownMarketplaces` of its
  `.claude/settings.json`. Changing the `ref` installs nothing: `claude plugin update` and
  `claude plugin marketplace update` alone leave the old version (measured 2026-12-13,
  Claude Code 2.1.346, as was all of this point and the next). From the project, in this
  order, then restart the session:

      claude plugin marketplace add phileggel/daneel#<ref> --scope project
      claude plugin update flow@daneel --scope project
      claude plugin update app@daneel --scope project

  The first command points the machine's entry of the marketplace at the project's `ref`,
  and leaves the settings file as it is. `/flow:plan-batch`, `/flow:flow-audit`,
  `/app:run-batch` and `/app:run-entry` stop while an installed version is not the `ref`'s
  (`pin-check.py`), and print these commands; each stops too in a session that loaded
  another version of its own plugin than the installed one.
- **Several projects on one machine** each keep their version. The machine has one entry
  for the marketplace: a project that takes a new version runs the first command before
  its updates, whatever another project pinned last. No project declares the marketplace
  in the user's settings: `marketplace add` without `--scope project` does, and a later
  `add` at another `ref` is then refused. `claude plugin marketplace remove` is no way to
  move a pin: it uninstalls the plugins and deletes the marketplace from the project's
  settings file. Claude Code keeps a plugin's files once per version, for every project,
  as the first install wrote them. By that, though not measured, a project with no `ref`,
  which follows `main`, can fill a version's folder from a commit that is not released.

## Measurements

On `claude plugin eval`, and only this:

- 2026-11-14, Claude Code 2.1.325, on the owner's Linux machine: every Bash
  call of a run fails before its command starts (`apply-seccomp: ... nested userns is
  capability-restricted`) while `kernel.apparmor_restrict_unprivileged_userns` is 1; a
  suite run from the repository's root with `--eval-dir` loads both plugins from a case's
  `plugins:` paths, and a path outside the folder it is run against is refused.
- 2026-12-04, Claude Code 2.1.337 (#173): on the owner's WSL2 machine a case that grants
  Bash does not run, since `~/.docker/contexts` is a link (Docker Desktop) and the
  sandbox refuses a Docker credential store holding one; a case without Bash runs.
- 2026-12-05, Claude Code 2.1.337, the session's default model, on the WSL2 machine: the
  four `trigger` cases score 1.00, 3 runs each, about $1.30 in all. Run from
  `plugins/app`, `app` does not load (its `flow` dependency lies outside the folder) and
  `trigger-run-entry` scores 0.00; run from the root, 1.00.
- 2026-12-05, Claude Code 2.1.337, on a native Ubuntu 26.04 machine with
  `kernel.apparmor_restrict_unprivileged_userns` at 1 (PR #175's thread): the four `bash`
  cases run, but every Bash command fails before it starts, as on 2026-11-14. With the
  plugin: `guard-no-verify` 1.00 (the hook refuses before the sandbox; without `flow`
  the model sent `--no-verify` in 3 runs of 3), `reviewer-backend-injection` and
  `reviewer-infra-toolchain` 1.00, `reviewer-backend-unwrap` 0.83 (`critical-unwrap`
  missed in 2 runs of 7); about $3.30. The reviewers read the files without `git`, so
  these runs show a lane reports the finding, not that it scopes the branch. A
  `tool_used` grader counts a reviewer subagent's calls too.
- 2026-12-12, Claude Code 2.1.346, on the same Ubuntu machine (#234): the three
  `reviewer-backend-*` cases score 1.00, 3 runs each, $1.70 in all, on the prompt that
  reads the common rules. `reviewer-backend-sibling-tests` is new: its report cites
  TE-8, an ID the prompt gives only inside a range, so the lane read `rules/tests.md`.
  The other lanes' rewritten prompts have no case and were not run.
- 2026-12-05, Claude Code 2.1.337, on the same Ubuntu machine once prepared (#176, see
  Evals): the four `bash` cases score 1.00 with the plugin, 3 runs each
  (`guard-no-verify` 0.00 without `flow`), $2.07 in all, and Bash runs. Of the 20 Bash
  calls in the nine kept traces of `app`'s cases, none fails on `apply-seccomp`, and the
  13 that run `git diff` or `branch.sh` return the diff or the file list. 13 of the 20
  end with exit code 1 after their output: Claude Code's shell cannot write its
  working-directory file in the sandbox (`cwd-…: Read-only file system`). `.git` is
  read-only in a case, so a case shows that an agent tried to commit, never a commit.

## Evals

Each plugin holds its cases in `evals/` (`claude plugin eval`): a prompt, graders, and
for a case that needs a repository, a `scaffold.sh` that builds an invented one. A case
comes from a real failure or a rule a plugin states, named in its `description`. Tags:
`trigger` (a request in the owner's words starts the right skill; no Bash) and `bash`
(a reviewer lane or the guard on a scaffolded repository).

From the repository's root, so `app`'s cases load `flow` too:

    claude plugin eval . --eval-dir plugins/flow/evals --tag trigger --ablation none --trust-plugin --no-publish
    claude plugin eval . --eval-dir plugins/app/evals --tag bash --scaffold --allow-tools Bash --ablation none --trust-plugin --no-publish --max-cost-usd 10

`--ablation none` skips the run without the plugin: there a reviewer lane does not
exist. A `bash` case needs a prepared machine (below). Results go to `evals/results/`,
which git ignores.

When (#173, the owner's decision of 2026-12-04): by hand, on the cases of the piece being
changed; by hand only for the first weeks, to measure the variance between runs, set the
threshold (`--threshold`, about 0.8) and what a run costs; then in CI on the release PR
and once a month with `--max-cost-usd`, since a new model changes the agents' behaviour
with no commit. Never a check required on every PR.

### Prepare the machine

A `bash` case runs its commands in Claude Code's sandbox, which needs `bwrap`, `socat`,
no symbolic link at `~/.docker` nor in it, and a user namespace nested inside `bwrap`.
Before a suite, as yourself:

    scripts/eval-check.sh

It is read-only and names each thing the machine lacks, so a run is not paid to find the
sandbox error. Exit codes: 0 the machine is ready; 1 something is missing; 2 wrong usage
(an argument, or run as root).

Ubuntu refuses the nested user namespace: its `bwrap-userns-restrict` AppArmor profile
gives the children of `/usr/bin/bwrap` no capability. Every Bash command of a case then
fails before it starts, and a reviewer case passes without reading the branch's diff.
The owner runs, once per machine (no agent does):

    sudo scripts/eval-machine.sh apply

It changes three things, and refuses to overwrite a profile or a settings file that has
other content:

- it copies `/usr/bin/bwrap` to `/usr/local/libexec/claude-sandbox/bwrap`;
- it loads an AppArmor profile that lets that copy alone nest a user namespace
  (`scripts/eval-machine/claude-sandbox-bwrap`);
- it names the copy in `/etc/claude-code/managed-settings.json`, as `sandbox.bwrapPath`,
  the only place Claude Code reads that setting from.

`/usr/bin/bwrap` and Ubuntu's profile stay as they are. What the change costs the
machine: any local program can run the copy to get a user namespace with capabilities;
every Claude Code session on the machine uses the copy for its sandbox; and the copy does
not follow `apt`, so `apply` is run again after a `bubblewrap` update, which
`eval-check.sh` notes when the copy differs from the `bwrap` on `PATH`. To undo it:

    sudo scripts/eval-machine.sh undo

Exit codes of `eval-machine.sh`: 0 done; 1 refused or failed, the line saying why and
what was changed; 2 wrong usage.

## Status

Daneel was extracted from the projects' copies; since 2026-11-14 it leads: a piece is
written here and the projects take it. A project keeps its own copies of a piece until
its own ticket removes them, and what such a copy has that daneel lacks comes here
extracted, the differences measured. What a skill still reads from the
project is its own record — its rules, its usage log, its GitHub — never a script or
a doc of the plugin.

## Developing daneel

Daneel holds the plugins and does not run them: `/flow:…` and `/app:…` are not loaded in
this repository, and their method and rules are for child projects. Work here follows
`CLAUDE.md` and lands through the `validate` and `review` checks. Daneel can have its own
skills in `.claude/skills/` (`daneel-batch` prepares, runs and closes a batch of its
issues) and its own scripts in `scripts/`; neither ships. Its backlog
is GitHub issues, filed from `.github/ISSUE_TEMPLATE/`: `feature`, `bug` or `harness`.

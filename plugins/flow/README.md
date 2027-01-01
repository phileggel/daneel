# flow

Working on any project with agents, from planning a batch to auditing it: kept once here
instead of copied into each repository.

| Piece | What it does |
| ----- | ------------ |
| `/flow:init` | Sets a project up for the flow, adding only what it lacks (Project, labels, issue forms, `.claude/daneel.json`, usage log, a line in CLAUDE.md) after asking the owner, one question at a time; its report names each built-in workflow of the Project that `method.md` asks for and that is off, for the owner to turn on; re-run, re-aligns a project with its rules and the plugin's changelog. Never overwrites. |
| `/flow:plan-batch` | Shows where the GitHub Project stands and proposes the next batch for the owner to approve in chat; on the yes, sets it on the Project. Needs `plan-batch.owner` and `.number` in `.claude/daneel.json`; `.workflow`, the project's rules document, is optional, and so is `.target`, a batch's size in points (S 1, M 2, L 4, XL 8): without it, a batch stops at the size of the last ones. |
| `/flow:backlog` | Before the coding agent files an issue, lists the open issues naming its paths, rule IDs and symbols, to find the one that names the same problem, and checks its size fits under the backlog ceiling; the batch-end audit reports the same count. It adds the filed issue to the Project that `plan-batch.owner` and `.number` name. Optional settings `backlog.target` (the healthy size the agent files up to), `backlog.coder_mark` (default `agent-filed`) and `backlog.waived` (default `security`, `data-loss`, `flaky`). |
| The guard | A `PreToolUse` hook (`hooks/hooks.json`, `scripts/guard.py`) that refuses, before it runs, what the agent never does (`method.md` § 4): a hook bypassed (`--no-verify`, `git commit -n`, `-c core.hooksPath`, `git config core.hooksPath` unset, or set to anything but a folder of the checkout that holds a git hook), a push to `main`, a force-push, a release created or edited out of draft, an edit of `.claude/settings.json`; `gh api` is refused where it writes `git/refs/heads/main` or publishes a release, and every other `gh api` call passes. It refuses `gh pr merge --admin`, which merges past the required checks. It also refuses `git reset --hard <commit>` onto a commit other than `HEAD` while tracked files are changed: the move would discard them, and the refusal gives `git reset --keep`, which keeps them or stops where it would overwrite one. It reads each command of a chain and follows a `cd` in it, except one in a subshell, a pipe or the background; a command hidden in `bash -c`, `$(...)` or a script is not read. Enabled with the plugin, no setting. |
| `/flow:flow-audit` | After a batch ends, judges it from its records alone — `flow-audit.py`'s figures and records — in a forked context, posts the audit on the batch's `batch-audit` issue (the figures, the open questions, the issues filed on another repository, at most one task proposed for the next batch), files what only another repository can fix there, and closes the earlier `batch-audit` issues still open. Says what GitHub and the Project hold that a clean batch end leaves none of, the Project read from `plan-batch.owner` and `.number`. |

`method.md` is the batch method the pieces follow, and ends with what the project
provides for them. `scripts/project.py` reads and moves the Project's items for the skills
that do (`/flow:plan-batch` here; `app`'s `run-entry` and `run-batch` through `app`'s own
link to it), so none builds a `gh project` command or looks up an id by hand: `board`,
`batch` and `next` read; `start`, `back`, `slice` and `set` write, and with `--dry-run` print each
command instead of running it. It reads the Project by one query of its own, which
costs far fewer of GitHub's GraphQL points than `gh project item-list` (the changelog
has the measure). The script's header describes each subcommand and its exit codes.

`scripts/issue.py` gives an issue as the agent may read it: its title, body and labels, and
the comments whose author GitHub names as the repository's owner, a member of its
organization or a collaborator. Anyone can comment on a public repository's issue: the
other comments are counted and their accounts named, without their text, and the owner
reads them. Each skill that reads an issue uses it, `app`'s through `app`'s own link.

`scripts/pin-check.py` compares the version of each plugin installed for the project with the
one the `ref` of its `.claude/settings.json` holds, and prints the commands that install it:
a `ref` that moved installs nothing by itself. It also says when the session runs an older
plugin than the installed one, since a session keeps the plugins it loaded when it opened.
`/flow:plan-batch` and `/flow:flow-audit` run it first and stop when it exits 1; `app`'s
`run-batch` and `run-entry` do the same through `app`'s own link. A skill checks the loaded
version of its own plugin only. Exit codes: 0 all the same, or no `ref`; 1 a version
differs; 2 it could not check, and the skill goes on.

`flow-audit` ships its scripts (`scripts/flow-audit.py`, `scripts/session_tokens.py`,
`scripts/batch-ends.sh`) and its method (`audit.md`, which also says what the project provides and the settings of
`.claude/daneel.json`). What one kind of project shares, and others do not, is an addon
beside `flow` (`app`). See the repository's `README.md` for enabling the plugin.

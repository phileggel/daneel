# daneel

A Claude Code plugin marketplace: the flow and the harness phileggel's projects share,
simple and portable. `README.md` says what it holds.

## Two kinds of AI content, never mixed

- **Plugin content** (`plugins/`: skills, agents, method, loop) ships to child projects. It
  is not loaded here and is no rule for developing daneel.
- **Daneel's own** (this file, `.github/review/`, skills in `.claude/skills/`) guides work
  on this repository and never ships.

## What belongs here

- Nothing here knows one project, and nothing names one: not a skill, script, test,
  changelog, manifest or README, and no project's file path, rule ID or ticket ID.
  Examples are invented (`acme`, `src-tauri/src/auth/`). A line that needs a
  project's name belongs in that project.
- Daneel leads: a piece is written here and the projects take it; what a project's copy
  still has comes extracted, its differences measured.
- The backlog is GitHub issues (`.github/ISSUE_TEMPLATE/`, one form per kind: `feature`, `bug`, `harness`), never files in git.

## How a plugin piece is written

- A plugin ships every script and doc its skills and agents use, and names them through
  `${CLAUDE_SKILL_DIR}` or `${CLAUDE_PLUGIN_ROOT}`, never a bare `scripts/` and never the
  project's checkout. A script measures the checkout it runs in, and works from a plain
  checkout too.
- A plugin never reads another plugin's folder: `app` links to `flow`'s method and Project
  script, and names anything else by skill or agent (`/flow:flow-audit`).
- Every command a skill tells the agent to run is written literally, and its
  `allowed-tools` covers it, or the skill says the
  project's own allow list covers it.
- One command per shell call: no `&&`, `||`, `;`, `$(...)`, retry loop or `kill`
  pipeline, in a skill as in the recovery lines a script prints.
- What a project's guidelines define (scopes, sections, folders) is read from its docs,
  the piece keeping only its checks and a default; any other per-project difference is a
  key in `.claude/daneel.json`, under the piece's own name, documented in the skill that
  reads it, and listed in its plugin's README and the root README. A script refuses a key
  of its section that no piece reads, and treats a shared file (`required-checks.json`)
  exactly as the other scripts do.
- A script's exit codes read the same in its header and in the skill that acts on them.
- A claim that something was measured says what, when, and covers only that.
- A doc people read too (a README, a changelog, the common rules, an issue, a PR) follows
  plain language (ISO 24495-1): one term per thing, a sentence understood on first
  reading, an exception stated as `except`.
- A doc for the agent alone (a skill, an agent, `loop.md`, `method.md`, `protocol.md`)
  shows the owner its purpose and its steps by their titles. Its detail is instructions
  to a model: dense, one term per thing, and no sentence an agent can read two ways.
- Every doc an agent reads is as concise as it can be: each line is one the agent acts
  on. Each has a word ceiling in `doc-ceilings.json`, lowered with the doc; only the owner
  raises one.

## What the agent never does, and nothing here makes it do

Push a project's `main`; force-push, except `push.py` and `merge.py` pushing the task's own
branch with lease after folding or rebasing it; publish a release (it cuts the tag and
the draft); bypass a hook (`--no-verify`).

## Checks and releases

- A script that pushes, tags or merges has a test for each of those paths, asserting the
  exact command; no test talks to a real remote.
- A change to a plugin adds its line to the plugin's `CHANGELOG.md`, under
  `## Unreleased`, saying what a project must do.
- `claude plugin validate .` and `python3 -m unittest discover -s tests` pass before a
  commit. A PR lands only with `validate` and `review` green.
- A version is a coherent set of changes or a batch, released on the owner's word: one PR
  sets `version` and names the section, then `claude plugin tag plugins/<plugin> --push`
  on `main`.

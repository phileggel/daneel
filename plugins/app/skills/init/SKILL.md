---
name: init
description: Sets a project up for `app`, after `/flow:init` — the harness (`required-checks.json`, the ruleset, the merge settings, the deny lines) and where the project keeps the rules its reviewers read — adding only what is missing, after asking the owner once. Never overwrites. Use when a project enables `app`, and when its rules or daneel's version move.
disable-model-invocation: true
allowed-tools:
  - Bash(gh repo view --json nameWithOwner,rebaseMergeAllowed,squashMergeAllowed)
  - Bash(gh api repos/{owner}/{repo}/rulesets*)
  - Bash(gh api 'repos/{owner}/{repo}/commits/main/check-runs?per_page=100' *)
  - Bash(gh --version)
  - Bash(git checkout -b chore/take-app)
  - Bash(git add *)
  - Bash(git commit -m *)
  - Bash(git push -u origin HEAD)
  - Bash(gh pr create *)
---

# Skill — `init` (app)

`${CLAUDE_PLUGIN_ROOT}/README.md` § Taking it is the checklist: what a project checks or
decides, in order. This skill reports it and builds nothing of the project.

## Step 1 — Look

Read:

- `.claude/daneel.json`, `required-checks.json`,
  `.claude/settings.json`'s `permissions.deny`, `~/.claude/settings.json`'s `permissions.allow`, `CLAUDE.md`, `docs/`, `.github/workflows/`, `justfile`;
- `gh repo view --json nameWithOwner,rebaseMergeAllowed,squashMergeAllowed`;
- `gh api repos/{owner}/{repo}/rulesets`, then each one's bypass actors and required checks;
- the check names on `main`: `gh api 'repos/{owner}/{repo}/commits/main/check-runs?per_page=100' --jq '[.check_runs[].name]'`;
- `gh --version`.

Every call reads; no `--method`.

Then, per role, the doc `CLAUDE.md` names, else the default:

| Role | Key | The default |
| --- | --- | --- |
| spec README | `review.rules.spec` first path | `docs/spec/README.md` |
| contract README | `review.rules.contract` first path | `docs/contracts/README.md` |
| ADR README | `review.rules.adr` first path | `docs/adr/README.md` |
| code and test rules | `review.rules.<lane>` | the lane's own checks |
| glossary | `review.glossary` | none |
| guides | `flow-audit.guides` | `CLAUDE.md`, `.claude/skills/*/SKILL.md`, `.claude/agents/*.md`, `.claude/rules/*.md` |
| owners, setup | `review.owners`, `review.setup` | none |
| visual-proof rules | `visual-proof.rules` | `docs/visual-proof-rules.md` |
| a lane's own folders | `review.lanes.<lane>` | `review-lanes.sh`'s header |
| spec repository | `spec-proposal.repo` | none |
| mocks repository | `design-proposal.repo` | none |
| views doc | `design-proposal.views` | none |
| pages folder | `proposal-view.folder` | the scratchpad |
| architecture document | none: the rules name it | `ARCHITECTURE.md` |

## Step 2 — Ask

One message: the table, a doc guessed per role or "none → default", and each
harness item missing or divergent — a required check not reporting on `main`, a deny or allow line
absent, a ruleset with a bypass actor or no PR rule, a merge method off, `gh`
below 2.50.0, a review workflow without `app`'s two actions. A default beside each line; one reply; nothing is done before it. A blank
role is a conscious default.

## Step 3 — Add

Only what is missing, replacing nothing:

1. **`.claude/daneel.json`**: the roles answered, `review.lanes` included, merged in; a key
   already set stays.
2. **`required-checks.json`**: when absent, the checks named in the reply, names CI reports.
3. **Deny lines**, for the owner to add to `.claude/settings.json`, never edited by the agent: `"Bash(gh release create *)"`, `"Bash(gh release edit *)"`,
   `"Bash(gh api *releases*)"` under `permissions.deny`.
4. **Allow line**, always named (auto mode needs it), for the owner's `~/.claude/settings.json` (`permissions.allow`):
   `"Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/run-batch/scripts/batch-end.sh)"`, its version folder replaced by `*`.
5. **Ruleset**: `${CLAUDE_PLUGIN_ROOT}/ruleset.json` with its example check replaced by
   those of `required-checks.json`, written to a file; the owner runs
   `gh api repos/<owner>/<repo>/rulesets --method POST --input <file>` (none yet) or
   `gh api repos/<owner>/<repo>/rulesets/<id> --method PUT --input <file>` (the one Step 1 found).
6. **Merge settings** off: named for the owner.

Then one PR, never from `main`: `git checkout -b chore/take-app`, `git add
<path>` per file written, `git commit -m "chore: set up daneel's app"`, `git push -u
origin HEAD`, `gh pr create --body-file <file>`, the body this report.

## Report

The checklist, every line with its state: done, added, to do by the project, or the
owner's to check or decide; each role with its doc or "default"; what was declined.

## Re-run on a set-up project

Step 1 also reads `.github/workflows/review.yml`'s `app--v…` comment, the pin in
`.claude/settings.json` and the sections of `${CLAUDE_PLUGIN_ROOT}/CHANGELOG.md` newer
than the pinned version. Step 2 adds three blocks: a key whose doc is gone or no longer
defines what its reader asks; a default the project's docs contradict with no
key set; the "To take it" lines between the pins, one checklist. Step 3 adds the keys and names
both pins' new value for the owner, as the deny lines.

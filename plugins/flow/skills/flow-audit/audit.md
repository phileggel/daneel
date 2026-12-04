# The flow audit

After a batch ends (a release or a `batch/<date>` tag), `/flow:flow-audit` audits it once,
as a comment on that batch's `batch-audit` issue: quality first, weighed against speed
and effort. Nothing of it runs during a batch.

- **An auditor of its own** — the skill runs forked, with a fresh context, and judges
  from the figures, the batch's PRs and the issues filed and closed during it —
  never the session agent's account. What it cannot rebuild from those records is a
  finding; the questions put to the owner are the dated answers in the issue threads.
- **Measures** — `scripts/flow-audit.py` counts every figure beside the batch before:
  the PRs, the batch's length, CI and its rounds sorted by cause, the open
  issues and Dependabot PRs, the backlog by size against its ceiling, the usage
  log, dead paths, the guides' length and each reviewer lane's findings by grade; and reads
  the records the auditor judges (the PRs with their reviews, the issues with their
  threads) into one document. The auditor counts from the PRs
  what the reviewers caught, got wrong and left to CI and, if the project has a
  guide that lists the agent's tools, reads each generic piece against its line there.
- **Six questions**, asked of every batch: what would have avoided a conflict; where it
  waited, and what would shorten it without costing quality; what can be simplified;
  which script, recipe, skill or agent went unused (keep, fold or remove); where a guide
  was false, contradicted another, or grew without earning it; what was done by hand that
  a tool should do, and which finding belongs to another repository.
- **Lanes** — a lane whose 🔴 and 🟡 are mostly graded (c), in this batch and the one
  before (its audit's figure), is named with a verdict: keep, narrow or remove.
- **Hard points** — the strongest difficulty becomes a `flow` issue with its evidence
  and a proposal, through `/flow:backlog` (method § 2, § 3), when no flow issue is open;
  the rest stay in the audit's text. Where nothing should
  change, "keep" is a verdict said in the audit, and no issue is filed.
- **The ceiling** — the open backlog by size (S 1, M 2, L 4, XL 8; no size 2; a parent
  with an open slice 0; `batch-audit` none) at a batch end stays at or under the last
  end's, raised by the owner's issues (every issue without the coder's mark, and the
  coder's marked `owner-asked`) and the waived ones (security, data loss, flaky). The audit's
  Backlog block states it by size at both ends, the ceiling, what was added (coder,
  owner, waived) and removed (done, folded, closed). A project that holds no ceiling
  reads the figure and judges nothing from it.

A flow issue is written and decided as the method's § 6 says. A tool nobody used is
named, with a verdict: keep, fold or remove.

## What the project provides

- A git checkout with an `origin` on GitHub, and `gh` signed in to it.
- Batch ends as tags: releases `v*` (published or still a draft) or `batch/<date>` tags, each dated by its tag.
- PRs whose CI runs one workflow on every push (`round_workflow`, default
  `Quality`), and a `batch-audit` label.
- Optionally `logs/usage.log` (local, never committed): one line per run of a project
  script or recipe — `time<TAB>tool<TAB>duration<TAB>result`, the result `ok`, `started`
  for a recipe that runs no script, anything else a failure. A script counts as a tool
  when it calls `usage_log.start()` or sources `usage-log.sh`; a recipe when it depends on
  `(_used "<recipe>")`.
- Optionally `.claude/daneel.json`, the project's own part:

  ```json
  {
    "flow-audit": {
      "round_workflow": "Quality",
      "commit_types": ["feat", "fix", "refactor", "chore", "docs", "test", "ci"],
      "guides": ["CLAUDE.md", "docs/workflow.md", ".claude/agents/*.md"],
      "records": ["CHANGELOG.md", "docs/adr/"],
      "path_roots": ["src/", "docs/", "scripts/"]
    }
  }
  ```

  Each key replaces its default (the `SETTINGS` of `scripts/flow-audit.py`); an unknown
  key stops the audit.

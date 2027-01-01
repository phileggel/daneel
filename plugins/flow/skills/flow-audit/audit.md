# The flow audit

Quality first, weighed against speed and effort.

- **Six questions**, asked of every batch: what would have avoided a conflict; where it
  waited, and what would shorten it without costing quality; what can be simplified;
  which script, recipe, skill or agent went unused (keep, fold or remove); where a guide
  was false, contradicted another, or grew without earning it; what was done by hand that
  a tool should do.
- **Lanes** — a lane whose 🔴 and 🟡 are mostly graded (c), in this batch and the one
  before (its audit's figure), is named with a verdict: keep, narrow or remove.
- **Scripts** — asked of each defect of the batch, whoever found it: would a script have
  found it with no judgement? No: nothing. Yes, by a rule of the project's own: its script
  is a hard point. Yes, otherwise, or a plugin's script refused good code: an issue on the
  plugins' repository (method § 2), naming the script, the rule and the form misread, or
  the check to write; an open issue on that check takes the case. Its only evidence is an
  invented example: no name, link, code or data of the project.
- **Hard points** — the strongest of the project's own is the one task the report proposes
  (method § 6); the rest stay in the audit.
- **The ceiling** — the open backlog by size against its ceiling (method § 3), at
  both ends, with what was added (coder, owner, waived) and removed (done, folded,
  closed). No ceiling: no verdict.

## What the project provides

- The method's checklist (`method.md`).
- Optionally `logs/usage.log` (local): one line per run of a project
  script or recipe — `time<TAB>tool<TAB>duration<TAB>result`, the result `ok`, `started`
  for a recipe that runs no script, anything else a failure. A script counts as a tool
  when it calls `usage_log.start()` or sources `usage-log.sh`; a recipe when it depends on
  `(_used "<recipe>")`.
- Optionally `.claude/daneel.json`, key `flow-audit`: `round_workflow`, `commit_types`,
  `guides`, `records`, `path_roots`. Each replaces its default, written in the same shape in
  the `SETTINGS` of `scripts/flow-audit.py`; an unknown key stops the audit.

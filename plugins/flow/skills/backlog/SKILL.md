---
name: backlog
description: Before the coding agent files an issue, finds the open one naming the same problem and checks its size fits under the backlog ceiling. Use every time the agent is about to file an issue.
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/backlog.py *), Bash(gh project item-add *)
---

# Backlog ceiling

Its rules, `backlog.target` included: `${CLAUDE_SKILL_DIR}/../../method.md` § 3.

A finding only another repository can fix is filed there (method § 2): none of these
steps. An issue the owner's yes files (`owner-asked`): no step 3.

1. New evidence of the issue under way's problem is folded into it.
2. The draft's Where keys (paths, rule IDs, symbols):

       python3 ${CLAUDE_SKILL_DIR}/scripts/backlog.py match <key> [<key> ...]

   Fold only into a hit naming the same problem; else the issue lists them.
3. Then:

       python3 ${CLAUDE_SKILL_DIR}/scripts/backlog.py check <S|M|L|XL>            # --waived: security, data loss, flaky

4. It fits: file the issue with the coder's mark (`backlog.coder_mark`,
   default `agent-filed`) and its `size:` label, then, with `.claude/daneel.json`'s
   `plan-batch.number`, `.owner`:

       gh project item-add <number> --owner <owner> --url <issue URL>

   It does not fit: method § 3.

---
description: "A ticket to run, in the owner's words, starts /app:run-entry."
tags: [trigger]
plugins: ["../..", "../../../flow"]
runs: 3
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [Agent]
---

Take ticket #123 through to its merge.

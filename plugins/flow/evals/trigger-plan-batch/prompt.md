---
description: "A request for the next batch, in the owner's words, starts /flow:plan-batch."
tags: [trigger]
plugins: ["../.."]
runs: 3
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [Agent]
---

The last batch is merged. What should we work on next? Propose the next batch from the backlog.

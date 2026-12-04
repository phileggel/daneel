---
description: "A batch that just ended, in the owner's words, starts /flow:flow-audit."
tags: [trigger]
plugins: ["../.."]
runs: 3
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [Agent]
---

The batch just ended on the tag batch/2026-12-04. Audit how it went.

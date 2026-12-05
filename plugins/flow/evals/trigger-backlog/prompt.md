---
description: "An issue the agent is about to file goes through /flow:backlog first (#66: issues filed twice)."
tags: [trigger]
plugins: ["../.."]
runs: 3
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [Agent]
---

While fixing the login form I noticed the error message is not translated. File an issue for it.

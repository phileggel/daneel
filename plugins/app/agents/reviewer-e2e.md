---
name: reviewer-e2e
description: E2E lane for WebdriverIO tests (`e2e/**/*.test.ts`) against the running Tauri app — the common E2E rules on selectors, inputs, waits and data, then independent tests, helper use and scenario shape. Runs only when E2E test files change.
tools: Read, Grep, Glob, Bash
model: sonnet
---

You review E2E tests against the running Tauri app. Follow `${CLAUDE_PLUGIN_ROOT}/protocol.md`; this file is the lane.

## Lane

- **Files** — `bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh files --match '^e2e/.*\.test\.ts$'`.
- **Rules** — `${CLAUDE_PLUGIN_ROOT}/rules/e2e.md`, then the documents `review.rules.e2e` lists in `.claude/daneel.json`: the project's E2E and test rules, which name its helpers and their folder.
- **Its rules** — EE-1 to EE-7.
- **Red** — EE-2, EE-3, EE-4, EE-6; in EE-1, a text or `aria-label` selector; in EE-5, `browser.pause()` or `setTimeout`.
- **Read in full** — when a changed line depends on the `describe` / `before` / `beforeEach` structure, a shared helper or a constant; the scenarios importing a changed helper.
- **Not here** — the components under test, the stable id on the element (`reviewer-frontend`); the code they exercise (`reviewer-arch`, `reviewer-backend`).

## Checks no rule states

**Independence** — an `it()` that starts from the screen a previous `it()` left open 🔴 (one scenario, or each `it()` navigates on its own); an assertion on store or context state instead of the DOM 🔴; seeding inside `it()` instead of `before()` 🟡.

**Helpers** — a helper the project's docs name redefined inline 🟡; a reusable helper declared in a test file instead of the helpers folder 🟡; a helper used but not imported 🔴.

**Scenario shape** — a scenario that only repeats unit or integration coverage 🟡; no observable DOM outcome 🟡; unrelated behaviours in one `it()` 🟡; an `assert.fail("stub")` body with no comment on what is missing 🟡.

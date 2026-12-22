---
name: visual-proof
description: Captures and stages visual proof screenshots for any `.tsx` / `.css` change — every state of the component, light and dark, with the console errors — and, in a task, checks them against the validated mock.
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh *)
  - Bash(node ${CLAUDE_SKILL_DIR}/scripts/visual-proof-capture.mjs *)
---

# Skill — `visual-proof`

The steps of the project's visual-proof rules (`visual-proof.rules`, default
`docs/visual-proof-rules.md`), which own them. In a task
(`/app:run-entry`) only Step 5 asks.

## Step 0 — The config

`visual-proof` in `.claude/daneel.json`: `vite_preview_port`, `vite_preview_host`,
`global_css_import`, `i18n_import`, and optionally `rules`, `frontend_match` and
`frontend_exclude` (extended regular expressions; default `^src/.*\.tsx$` and none).

## Step 1 — The component

`bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh files --match {frontend_match}` (with
`--exclude {frontend_exclude}` when set). In a task: each one it prints, or, for a `.css`
alone, one it styles. Called alone: for several or none, ask which with `AskUserQuestion`. Its name is the file's (`LoginForm.tsx` → `LoginForm`).

## Step 2 — The states

Read the component; infer the states it exposes from its props and logic (loading flags,
error props, empty data, conditional renders), and add the validated mock's. Idle is
always one. Mask what varies (timestamps, avatars, random ids). Called alone, ask which
states and masks. A hover or an animation is
captured as its own state, rendered in it; the script takes stills only.

## Step 3 — The preview

Read the component, the bindings (default `src/bindings.ts`) and, when one exists for its
domain, its contract (default folder `docs/contracts/`), for realistic data shapes.

The config's paths are from the repository root: `src/lib/i18n.ts` is `../lib/i18n` here.

**`src/__preview__/main.tsx`**: the real component, the real `i18n_import` (imported for
its side effect) and `global_css_import` — no stub. Each state is
rendered with hard-coded realistic data shaped by the contract and the bindings (no
invented type, no `invoke()`; a store is mocked), inside `<div id="state-{name}"
style={{ padding: 24 }}>`: the capture targets that id, never a label or a text. A component using router or context hooks is wrapped in its provider with mock values,
else the capture is silently blank.

```tsx
import React from "react";
import ReactDOM from "react-dom/client";
import "../styles/app.css"; // global_css_import
import "../lib/i18n"; // i18n_import
import { LoginForm } from "../features/auth/LoginForm";

if (new URLSearchParams(window.location.search).get("theme") === "dark") {
  document.documentElement.classList.add("dark");
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <div id="state-idle" style={{ padding: 24 }}>
      <LoginForm isLoading={false} error={null} />
    </div>
  </React.StrictMode>,
);
```

## Step 4 — Capture

One call, with `--mask` (comma-separated) for the masks:

```bash
node ${CLAUDE_SKILL_DIR}/scripts/visual-proof-capture.mjs --port {vite_preview_port} --host {vite_preview_host} --name {ComponentName} --states {state1,state2,...} --stage
```

It captures each state in light and dark, removes `src/__preview__/`, stages the
screenshots and prints the report, which is shown as it is.
Exit 1: the capture failed (a state with no `#state-{name}` element, Vite never answered)
and nothing is staged; exit 2: a usage error, or the dependencies are not installed. Either
is reported with the script's error.

## Step 5 — Compare, in a task

Read each capture beside the issue's validated mock of that state. A difference is fixed
in the code and captured again; one the code cannot remove is asked to the owner. No mock:
the PR body says so.

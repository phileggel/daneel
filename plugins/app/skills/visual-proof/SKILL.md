---
name: visual-proof
description: Captures and commits visual proof screenshots for any `.tsx` / `.css` change. Generates a full preview for every component state (idle/loading/results/empty/error) in both light and dark mode, captures with the project's Playwright via the skill's `scripts/visual-proof-capture.mjs`, and reports any console errors found.
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh *)
  - Bash(node ${CLAUDE_SKILL_DIR}/scripts/visual-proof-capture.mjs *)
---

# Skill — `visual-proof`

The steps of the project's visual-proof rules (`visual-proof.rules`, default
`docs/visual-proof-rules.md`), which own them. Every state is captured
in light and dark; the console errors seen during the capture are reported.

## Step 0 — The config

`visual-proof` in `.claude/daneel.json`: `vite_preview_port`, `vite_preview_host`,
`global_css_import`, `i18n_import`, and optionally `rules`, `frontend_match` and
`frontend_exclude` (extended regular expressions; default `^src/.*\.tsx$` and none).

## Step 1 — The component

`bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh files --match {frontend_match}` (with
`--exclude {frontend_exclude}` when set): one is taken; for
several, it asks which with `AskUserQuestion`; for none, it asks for a component path
(bug hunting on an unchanged component). Its name is the file's (`LoginForm.tsx` → `LoginForm`).

## Step 2 — The states

Read the component; infer the states it exposes from its props and logic (loading flags,
error props, empty data, conditional renders). Idle is always one. It asks with
`AskUserQuestion`: which states (the inferred ones proposed) and any selector to mask
(timestamps, avatars, random ids). A hover or an animation is
captured as its own state, rendered in it; the script takes stills only.

## Step 3 — The preview

Read the component, the bindings (default `src/bindings.ts`) and, when one exists for its
domain, its contract (default folder `docs/contracts/`), for realistic data shapes.

The config's paths are from the repository root; from `src/__preview__/main.tsx` strip
the leading `src/` and prefix `../` (`src/lib/i18n.ts` → `../lib/i18n`).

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
    <div id="state-error" style={{ padding: 24 }}>
      <LoginForm isLoading={false} error="Invalid credentials" />
    </div>
  </React.StrictMode>,
);
```

## Step 4 — Capture

One call, with `--mask` (comma-separated) for the masks:

```bash
node ${CLAUDE_SKILL_DIR}/scripts/visual-proof-capture.mjs --port {vite_preview_port} --host {vite_preview_host} --name {ComponentName} --states {state1,state2,...} --stage
```

It writes `preview.html`, serves it with the project's Vite, captures each state in light
and dark, stops Vite, removes `preview.html` and `src/__preview__/`, stages the screenshots
(never `screenshots/.console-errors.json`) and prints the report, which is shown as it is.
Exit 1: the capture failed (a state with no `#state-{name}` element, Vite never answered)
and nothing is staged; exit 2: a usage error, or the dependencies are not installed. Either
is reported with the script's error.

---
name: reviewer-arch
description: Layering lane across `.rs`, `.ts` and `.tsx` — the common backend rules on contexts, use cases, the domain and its factories, then the accepted ADRs' reversal signs, dead code, English-only. Runs alongside `reviewer-backend` and `reviewer-frontend`.
tools: Read, Grep, Glob, Bash
model: sonnet
---

You review layering, not code quality. Follow `${CLAUDE_PLUGIN_ROOT}/protocol.md`; this file is the lane.

## Lane

- **Files** — `bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh files --match '\.(rs|ts|tsx)$' --exclude '^e2e/'`. A deleted file is out of scope; a contract it broke shows in the surviving file.
- **Rules** — `${CLAUDE_PLUGIN_ROOT}/rules/backend.md`, then the documents `review.rules.arch` lists in `.claude/daneel.json`: the project's backend and frontend rules and its DDD reference. And every accepted ADR (default folder `docs/adr/`; status `Accepted…`) whose convention gives the signs of its reversal.
- **Its rules** — BE-1 to BE-4, BE-6, BE-9 to BE-14, BE-16, BE-18 to BE-20, BE-33, BE-35.
- **Red** — BE-2, BE-3, BE-12, BE-18, BE-19.
- **Read in full** — when the hunks do not show what a layering check needs: the imports, the module declarations, the trait an impl satisfies.
- **Not here** — the other rules of `backend.md` (`reviewer-backend`, `reviewer-sql`, `reviewer-security`); the frontend's rules, `commands.*` outside a gateway included (`reviewer-frontend`).
- **`[DECISION]`** — a cross-context boundary or the shape of an orchestration (BE-2, BE-3, BE-18, BE-19); never a mechanical fix (a dead import, `restore()` for a literal). An instance that already exists elsewhere is debt, never a precedent.

## Checks no rule states

**Flow** — `Component → Hook → Gateway → Command → Service → Repository`: a repository calling a service, or any other inversion 🔴.

**ADR guard** — a changed line matching an accepted ADR's reversal sign 🔴 `[DECISION]`: name the ADR and the sign. The fix is never to edit, waive or supersede the ADR; the owner alone supersedes one. A change in an ADR's area that matches no sign is no finding.

**Dead code** — unused imports, variables, functions, types, or exports nothing imports; commented-out code; unreachable branches 🟡. Exempt: `#[allow(dead_code)]` with a reason, a public library API.

**English** — identifiers, comments, log and error messages in English 🔴. Translated strings (`t("key")`, locale files) are exempt.

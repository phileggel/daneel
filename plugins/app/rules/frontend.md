# Frontend rules

The rules of a Tauri app's React frontend (`src/`). The project's frontend rules add to
them and state each exception as `except`; where the two differ, the project's win. An ID
never changes.

Where these rules say nothing of a mechanism, read the project's docs (its ADRs, its
error model, its architecture), then the code of the nearest feature; if neither answers,
ask the owner rather than invent.

A rule that ends with a name in parentheses is checked by that script or lint: its
failure says what to fix. Every other rule is judged by the reviewer. Until a project runs
that script or lint, the reviewer judges its rule too.

## Structure

- **FE-1** The layout:

  ```
  src/
  ├── features/<feature>/       one surface the user sees
  │   ├── <sub_feature>/        snake_case: a component, its hook, their tests
  │   ├── shared/               presenter.ts, types.ts: what its sub-features share
  │   ├── gateway.ts            its calls to the backend
  │   ├── store.ts              its own state (optional)
  │   └── index.ts              what router.tsx and shell/ import
  ├── shell/                    the layout chrome; mounts the modals several features open
  ├── ui/                       reusable primitives: components/, format/, hooks/
  ├── infra/                    platform adapters and app-wide state: logger, i18n, cache, settings
  ├── App.tsx  router.tsx  main.tsx
  └── bindings.ts               generated from the backend; never edited
  ```

- **FE-2** `ui/` names no domain term and imports nothing from Tauri. `infra/` holds no
  formatter, no generic hook and no feature.
- **FE-3** A feature never imports from a sibling feature (arch-check). A generic piece
  moves to `ui/` or `infra/`. A type, a presenter or a component that speaks of the domain
  and that two features need means they are one feature: merge or re-cut them. A modal
  several features open stays in its feature, and `shell/` mounts it.
- **FE-4** Navigation between features goes through the router, never by rendering another
  feature's page.
- **FE-5** The frontend makes no business decision: it validates no business rule and
  computes no figure the spec defines, such as a total or a balance. The backend does,
  through a command or a query. Formatting, and a sort or a filter only the window needs,
  are display: a hook's or a presenter's.

## Gateway

- **FE-6** Only a `gateway.ts` or a `store.ts` calls `commands.*`: a feature's, or the
  cache's in `infra/` (arch-check).
- **FE-7** A gateway calls a command as `bindings.ts` declares it: positional arguments,
  same order. Nothing redeclares a generated enum's values.
- **FE-8** A gateway returns the backend's `Result` unchanged: it translates nothing,
  swallows nothing and never throws (arch-check, for the `throw`).

## Components, hooks, presenters

- **FE-9** A component that holds an effect, a gateway call or more than one piece of
  state has that logic in a hook beside it. A `.tsx` file exports components only.
- **FE-10** A presenter is pure functions that turn backend data into what is shown: a
  label, a formatted amount or date, an error code's translation key. It imports neither
  React nor the translation library (arch-check).
- **FE-11** A typed error crosses four layers: the gateway returns it (FE-8); the hook
  branches on `result.status`, never drops it or turns it into free text; the presenter
  maps its code to a translation key; the hook keeps it as state for the component to
  show `t(key)` under its field, or shows `t(key)` in a snackbar itself. A component
  never reads `error.code`, and the user never sees a raw error.
- **FE-12** What a view shows of the backend's data follows the backend's events, except
  a form being filled in. A list that many views read lives in one app-wide cache, and a
  view keeps no copy of it; any other read may be the view's own, limited to what it
  shows. The mechanism is the project's.
- **FE-13** No derived state is stored: what can be computed from props, state or the
  cache is computed while rendering, never kept in `useState` and synced by an effect.
- **FE-14** An effect removes its listeners in its cleanup and ignores a result that
  arrives after it: a local `let active = true` per effect, never a shared `useRef`.
- **FE-15** The frontend never emits a Tauri event; the backend does.
- **FE-16** A generic `ui/` component is never changed for one use: no prop, variant or
  branch that one feature alone needs. The feature wraps it in a component of its own.

## Texts

- **FE-17** No text the user sees is a literal in the code: labels, messages and the
  `aria-label`, `title` and `placeholder` attributes go through `t()` (arch-check, for the
  attributes).
- **FE-18** A key says what its text is for, never the text. Its first segment is the
  domain: the feature's, or `common` for what every feature shows. Its segments are in
  snake_case, except one that holds a backend value (an enum variant, an error code),
  spelled as the backend does. One key per meaning. Every locale file has the same keys.

## Elements and styles

- **FE-19** Every button, input, select, textarea, switch, checkbox, dialog and form has
  a stable `id`: `{feature}-{component}-{role}` in kebab-case, the role saying what the
  element does (`order-list-delete`), with the row's key at the end inside a list. Two
  elements never share an `id`. Feature code takes them from `ui/`, never a raw
  `<button>`, `<input>`, `<select>`, `<textarea>` or `<a>`. A `ui/` component gives each
  one it renders an `id` built from its own. A file the task changes is left with no
  missing `id` (arch-check).
- **FE-20** An error message has `role="alert"`. A submit button has `type="submit"` and
  `form="<form id>"` (arch-check, for the button).
- **FE-21** A re-fetch after a change keeps the content mounted: the loading state shows
  for the first load and when the view shows another record, never for a refresh. Pending,
  empty and error states are elements with their own `id`.
- **FE-22** Colours, spacing and type come from the project's design system tokens; no raw
  colour in a component.
- **FE-23** An element that may truncate its text carries the full text in `title`.

## Logs, dependencies, changes

- **FE-24** No `console.*` (Biome `noConsole`): the project's logger, with an `error`
  for a real failure, never for a validation.
- **FE-25** A new dependency has its reason written in the pull request.
- **FE-26** A change removes what it replaces: the old component, hook, key and test.

## Size

- **FE-27** A production file has 300 lines at most, every line counted; test files,
  generated files and locale files have no ceiling. A file already over it is frozen: a
  change leaves it no longer than it found it (size-check).
- **FE-28** A change that would pass the ceiling splits the file first, in commits of
  their own that only move code: a component extracts sub-components into its folder, a
  hook extracts hooks, a presenter is split by subject.

## Tests

[`tests.md`](tests.md).

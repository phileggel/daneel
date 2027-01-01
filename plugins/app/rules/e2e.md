# E2E rules

The rules of a Tauri app's E2E tests, which drive the window through WebdriverIO. The
project's rules add to them, name its helpers and its journeys, and state each exception
as `except`; the project's win. An ID never changes.

Where these rules are silent, read the project's docs, then the nearest tests, then ask
the owner.

A rule that ends with a name in parentheses is checked by that script: its failure says
what to fix. A reviewer judges the other rules, and what a `for` leaves out.

- **EE-1** A test finds an element by its `id` (FE-19): `form#<id>`, `input#<id>`,
  `button[type="submit"][form="<id>"]`, and an error by `[role="alert"]` inside its form.
  Never by a text or an `aria-label`: both change with the language
  (arch-check, for what the code spells).
- **EE-2** A React controlled input is filled through the project's helper, never
  `setValue()`: WebDriver's value does not reach React's state. A date field takes the
  format it displays (arch-check, for the call).
- **EE-3** A test never calls `browser.url()`: the window is already loaded, and the call
  breaks it. It navigates by clicking (arch-check).
- **EE-4** Each write uses a fixed value of its own; never today's date, and never a value
  another test's outcome decides.
- **EE-5** Every wait states its timeout, and a test never waits with `browser.pause()`
  (arch-check).
- **EE-6** A run uses an ephemeral database, and nothing is mocked.
- **EE-7** A flaky step is fixed in the component (FE-21), never by a retry or a longer
  wait.

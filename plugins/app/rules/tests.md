# Test rules

The rules of a Tauri app's tests. The project's test rules add to them and state each
exception as `except`; where the two differ, the project's win. An ID never changes.

Where these rules say nothing of a mechanism, read the project's docs (its ADRs, its
error model, its architecture), then the code of the nearest tests; if neither answers,
ask the owner rather than invent.

A rule that ends with a name in parentheses is checked by that script or lint: its
failure says what to fix. Every other rule is judged by the reviewer. Until a project runs
that script or lint, the reviewer judges its rule too.

## Every test

- **TE-1** The tiers:

  | Tier | What it proves | Where | What is replaced |
  |---|---|---|---|
  | Frontend | a component's or a hook's behaviour | beside the file, `*.test.ts(x)` | the gateway |
  | Unit | a rule of the domain; what a service saves and publishes | a sibling `<file>_tests.rs` | nothing for the domain; a service's repository |
  | Repository | a query and what is stored | a sibling `<file>_tests.rs` | nothing: SQLite in memory, migrations applied |
  | Flow | a command or a use case from input to stored result, in one context or several | `src-tauri/tests/` | nothing: real services, SQLite in memory |
  | E2E | a journey in the window, through WebDriver | `e2e/` ([`e2e.md`](e2e.md)) | nothing: an ephemeral database |

- **TE-2** Which test a change adds:
  - a domain rule added or changed: a unit test of its result and of each rejection;
  - what a service does when its repository fails or finds nothing: a unit test, its
    repository replaced;
  - a query added or changed: a repository test;
  - a command added or changed: a flow test of its success and of one refusal;
  - what a screen does added or changed: a frontend test;
  - an E2E test only for a journey the project's E2E rules name.

  A rejection is proved once, at the lowest tier that can.
- **TE-3** A mock stands only at a boundary: the database (a repository trait), the clock,
  the network, the file system; in the frontend the gateway, and a browser API the test
  environment lacks. Inside, everything is real: the domain is never mocked, and a service
  is never mocked to test another piece.
- **TE-4** A test checks the result, never how it was reached: the value returned, the
  state saved, the events published, what the user sees. Never the order of calls.
- **TE-5** A test proves one behaviour, and is not trivial: not a constructor that does
  not panic, a getter that returns what it was given, an empty input that returns an empty
  output, or a helper passed off as a test.
- **TE-6** Test data is invented, and built by shared builders rather than repeated in
  each test. One rule tried on several values is one parameterised test.
- **TE-7** A test that depends on the day fixes the clock or passes the date; it never
  reads today's.

## Backend

- **TE-8** A file's tests are in a sibling `<file>_tests.rs`, declared at the end of the
  file so that they reach private items; `mod.rs` has `mod_tests.rs` (arch-check):

  ```rust
  #[cfg(test)]
  #[path = "order_tests.rs"]
  mod tests;
  ```

- **TE-9** A service test checks the aggregate saved and the events published. A test
  that runs a service on a real database is a flow test: it lives in `src-tauri/tests/`.
- **TE-10** A flow test calls the service or the orchestrator its command calls.
  Coordination between contexts is proved there: an orchestrator has no test that replaces
  a service.
- **TE-11** A test's name says in a sentence the behaviour it proves, with the ID of the
  scenario or the rule first when it plays one: `ord_s2_a_shipped_order_is_not_cancelled`.
- **TE-12** An `unwrap()` or an `expect()` binds its value before the assertion that reads
  it, never inside an `assert!` (arch-check).

## Frontend

- **TE-13** A test checks behaviour through what the user sees: a state change after an
  action, a gateway call with its arguments, what is shown on success and on failure, an
  answer that arrives late. Never rendering or DOM structure alone, and never an element
  found by its position.
- **TE-14** The gateway is mocked at module level (`vi.mock`, with `vi.hoisted` for a mock
  a setup reads), before the code under test is imported. A rendered `ui/` component is
  never mocked (arch-check).
- **TE-15** `renderHook` creates no object or function inside its callback: a new
  reference at each render, read by an effect, loops until memory runs out.
- **TE-16** A `beforeEach` takes a block body: Vitest runs what it returns as a teardown
  (arch-check).

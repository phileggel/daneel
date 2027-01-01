# Backend rules

The rules of a Tauri app's Rust backend (`src-tauri/`). The project's rules add
to them and state each exception as `except`; the project's win. An
ID never changes.

Where these rules are silent, read the project's docs (ADRs,
architecture), then the nearest context's code, then ask the owner.

A rule that ends with a name in parentheses is checked by that script or lint: its
failure says what to fix. A reviewer judges the other rules,
what a `for` leaves out, and a lint the project does not run.

## Structure

- **BE-1** The layout:

  ```
  src-tauri/src/
  ├── app.rs                  the composition root: builds the services and the window
  ├── shared/                 cross-cutting code that holds no context's rule
  │   ├── application/
  │   ├── domain/             the shared kernel: values several contexts use
  │   └── infrastructure/     database, event bus, logger, unit of work, command registry
  ├── context/<context>/      one bounded context
  │   ├── api.rs              its commands
  │   ├── dto.rs              the types its commands take and return that are not domain types
  │   ├── error.rs            its error enum
  │   ├── mod.rs              its public surface
  │   ├── application/        service.rs, and queries.rs when it has reads to split off
  │   ├── domain/             one file or folder per aggregate; value objects, policies,
  │   │                       repository traits
  │   └── infrastructure/     its repository implementations and other adapters, flat
  └── use_cases/<use case>/   what spans several contexts
      ├── api.rs              its commands
      ├── error.rs            its error
      ├── mod.rs              its public surface
      └── orchestrator.rs     its coordination
  ```

  Every context has the three layer folders, even empty (arch-check, for the folders).
- **BE-2** A context imports no other context and no use case. Outside a context, import
  `crate::context::<context>::<Item>`, never a path inside it, except from
  `app.rs` (arch-check).
- **BE-3** A use case imports contexts, never another use case. A use case that imports
  one context only is misplaced: its work is that context's service's (arch-check).
- **BE-4** Tauri lives only in the crate's `app` feature: the `api.rs` adapters, `app.rs`
  and the command registry. The contexts, the use cases and persistence build without it:
  the project's checks build the crate with the feature off.
- **BE-5** An item is private or `pub(crate)` unless code outside the crate uses it, flow
  tests included (rustc `unreachable_pub`).

## Commands

- **BE-6** A command (`api.rs`) reads its input, makes one call to its context's service or
  to its use case's orchestrator, and returns the typed result. It holds no business rule
  and no coordination. A new command is added to the command registry, the one file that
  registers them.
- **BE-7** A type a command deserializes, at any depth, carries
  `#[serde(deny_unknown_fields)]`, except a unit-only enum (arch-check).
- **BE-8** A command returns `Result<T, E>` with `E` a typed error whose `code` the
  frontend reads: its context's error enum, or its use case's error, built as the
  project's error model says. Never `Result<T, String>` or `anyhow::Result` (arch-check,
  for both).

## Domain

- **BE-9** Domain logic lives in `domain/`: invariants, calculations, state transitions.
  An aggregate changes only through its root's methods, named in the glossary's words:
  `order.cancel(reason)`, never `order.status = …` from outside.
- **BE-10** A rejection that depends on an aggregate's state is the aggregate's, and
  returns the context's error: `cancel(self, …) -> Result<Self, OrderError>`, or
  `ensure_<predicate>(&self)` before an action that returns no new state, such as a
  delete. Never an `if` on its state in a service.
- **BE-11** An aggregate keeps only what must stay consistent in one transaction. A concept
  with no identity is a value object. A rule or a calculation that reads values and keeps
  none is a policy: a pure function in `domain/`. Aggregates name each other by ID.
- **BE-12** A domain object is never built by a struct literal outside its type. A factory
  that validates, or its root's method, creates it. `restore()` rebuilds it without
  validating: only a repository and a test builder call it.
- **BE-13** A question about a group of an enum's variants is a method on the enum
  (`status.is_open()`); no call site lists the variants.
- **BE-14** A list that needs data from several aggregates reads a read model: a
  read-only type in `domain/`, built by one query of a repository, never saved. An
  aggregate never carries another aggregate's data to avoid one.
- **BE-15** A domain name comes from the project's glossary. A term the glossary lacks is
  proposed to the owner and used once confirmed; the glossary changes in the same pull
  request.

## Services and use cases

- **BE-16** A context's service is a thin coordinator: load through the repository, call
  the aggregate's method, save, publish. It checks itself only what no aggregate can know:
  uniqueness in the context, a missing record.
- **BE-17** A service is a concrete type with no trait of its own: nothing mocks a service
  (TE-3). Its public signature names no sqlx type and no concrete repository.
- **BE-18** Where a write goes:
  1. one aggregate: a method of its root, saved by its repository's `save()`;
  2. several aggregates of one context: the context's service loads them, calls a policy
     that takes the aggregates and returns their new states, and saves them all or
     nothing on a unit of work, which it receives as a trait from `shared/`;
  3. several contexts: a use case, which saves all or nothing on a unit of work.

  Before step 2: aggregates that every write changes together are one aggregate.
- **BE-19** An orchestrator depends on context services, repository traits and domain
  types. No sqlx type and no concrete repository appears under `use_cases/` or
  `application/` (arch-check).
- **BE-20** A state change publishes its event once its write is committed. The service
  that owns the state publishes it, never a use case: after its unit of work commits, the
  use case asks each service to publish.

## Errors

- **BE-21** Each context has one error enum, serialised with a `code`. A service returns
  it typed; an orchestrator returns its use case's error (BE-8). A refusal
  of typed fields names every invalid one in one answer.
- **BE-22** A repository may return `anyhow::Error`. The service turns it into its
  context's error at the call site and logs the cause with `tracing::error!`.
- **BE-23** No `unwrap()`, `expect()` or `panic!` outside tests (Clippy `unwrap_used`,
  `expect_used`, `panic`).

## Persistence

- **BE-24** A repository is a trait declared in `domain/`. Its implementation, in
  `infrastructure/`, holds queries and no business logic.
- **BE-25** A query uses sqlx's compile-time checked macros, except what a macro cannot
  check: a PRAGMA, a read of SQLite's catalogue, a filter known only at run time. Its
  values are always bound as parameters, never joined into its text.
- **BE-26** The schema changes only by a new migration; a merged migration is never
  edited (sql-check).
- **BE-27** A migration that adds a constraint existing rows may break comes with a step
  that repairs those rows before it runs.
- **BE-28** A list is never read by a query inside a loop over its rows.

## Logs and security

- **BE-29** A log goes through `tracing` with structured fields and a named constant as
  `target:`, never `println!` (Clippy `print_stdout`, `print_stderr`).
- **BE-30** A log never holds personal data; the project's rules list which. Log an id, a
  count or a presence boolean.
- **BE-31** A path that comes from outside is canonicalised and checked against the folder
  it may reach before it is used.
- **BE-32** A capability file grants only permissions that code uses.

## Time, dependencies, changes

- **BE-33** `domain/` and `application/` never read the clock: the time is a parameter or
  an injected dependency (arch-check).
- **BE-34** A new dependency has its reason written in the pull request.
- **BE-35** A change removes what it replaces: the old function, type, query and test.

## Size

- **BE-36** A production file has 600 lines at most, except a test
  file or one the owner exempts. Any other over it is frozen: no change lengthens
  it (size-check).
- **BE-37** A change that would pass the ceiling splits the file first, in commits of
  their own. A commit that moves code changes no behaviour and rewrites no test, and an
  item that stays in its module keeps its public path through a re-export. Logic that
  moves from a service to the domain is a commit apart, with its tests.
- **BE-38** How to split, in this order:
  1. tests still inline leave for their sibling file (TE-8);
  2. domain logic found in a service goes to `domain/` (BE-9), and pure functions of an
     aggregate become policies (BE-11);
  3. the file becomes a module folder, one file per subject, each with its own `impl`
     block and its own tests: `order.rs` becomes `order/mod.rs`, `order/pricing.rs`,
     `order/shipping.rs`;
  4. a service's reads go to `queries.rs`, a second `impl` block of the same service.
- **BE-39** BE-37 splits every production file except an `api.rs` and an error enum: one
  that would pass the ceiling means its context holds too much. Stop, and ask the owner
  how to cut the context.
- **BE-40** A function passes Clippy's `too_many_lines`. `#[allow(clippy::too_many_arguments)]`
  is for a factory or a constructor only; a test helper with many arguments is a builder.
  Every `allow(clippy::…)` states its reason (arch-check, for it).

## Tests

[`tests.md`](tests.md).

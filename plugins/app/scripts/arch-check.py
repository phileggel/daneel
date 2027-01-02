#!/usr/bin/env python3
"""arch-check.py — the rules of the common rules (`rules/`) that a script can decide, so no agent decides them by reading.

  arch-check.py [--base <ref>]
      reads the source files of the checkout, each rule on the files it speaks of, and
      compares with the commit the branch left <ref> at (default `origin/main`, else
      `main`). A file fails a rule when it breaks it more often than on the base: a
      failure is one line per place the base does not have, the path and its line first.
      A missing `id` (FE-19) is stricter: a file the branch changes fails on each one.

  BE-1   a context has no `application/`, `domain/` or `infrastructure/` folder
  BE-2   a file of `src-tauri/src/context/<context>/` names another context or a use
         case; any other file names a module inside a context
         (`crate::context::orders::domain::…`), except `app.rs`
  BE-3   a file of `src-tauri/src/use_cases/<use case>/` names another use case
         (`use_cases/shared/` is none), its tests included; or all the files of a use case import one
         context only
  BE-5   the crate shows (`pub`) a function, a type, a constant or a module that no file outside it
         names: a flow test, `main.rs`, a tool of `src-tauri/`. A `#[tauri::command]` is used by
         the window; a type is used when something used shows it. An item that changes file keeps
         its place
  BE-7   a struct, or an enum with data, that a `#[tauri::command]` takes, or that one it
         takes holds at any depth, derives `Deserialize` without
         `#[serde(deny_unknown_fields)]`; a tuple struct has no field to name,
         and serde refuses the attribute on a type that has a `flatten` field and on the one it
         flattens; what a `State<…>` holds is the app's
  BE-8   an `api.rs` returns `Result<_, String>`, `Result<_, anyhow::Error>` or
         `anyhow::Result`, imported or not; what it takes as a parameter is not read
  BE-19  a file of `use_cases/`, or of a context's `application/`, names `sqlx`,
         `SqlitePool` or a concrete repository: a type that implements a trait whose
         name holds `Repository`; or reaches a context's infrastructure by its module
         path (`crate::context::orders::infrastructure::…`), in a `use`, grouped or
         not, as in the code
  BE-33  a file of a `domain/` or an `application/` folder reads the clock
         (`Utc::now()`, `Local::now()`, `SystemTime::now()`, `Instant::now()`,
         `OffsetDateTime::now_utc()`, jiff's `Zoned::now()`, `ZonedDateTime::now()` and
         `Timestamp::now()`)
  BE-40  an `allow(clippy::…)`, tests apart, states no reason: no `reason = "…"`, and no comment on its
         line or the line above, a doc comment (`///`) being none
  FE-3   a file of `src/features/<feature>/` imports from another feature
  FE-6   `commands.` outside a `gateway.ts` or a `store.ts`, or a file named as one
         (`orderGateway.ts`, `orderStore.ts`)
  FE-8   a `gateway.ts`, or a file named as one, holds a `throw`
  FE-10  a `presenter.ts`, or a file named as one, imports React or i18next
  FE-15  a file that imports from `@tauri-apps/` calls `emit(` or `emitTo(`
  FE-17  feature code holds a literal `aria-label`, `placeholder`, `title` or `label`, or
         a text of two letters or more between two tags
  FE-18  of the files `locales/<language>.json`, or `locales/<language>/<name>.json`, of
         `src/`: one lacks a key that another language has, plural endings apart; or
         nothing in `src/` nor in `src-tauri/src/` uses a key. A key is used when the code
         holds it whole, its first segments, or the fixed start or end of a template that
         builds it
  FE-19  feature code renders a raw `<button>`, `<input>`, `<select>`, `<textarea>` or
         `<a>`; or, in feature code and in `src/ui/`, a `<button>`, `<input>` (not a
         hidden one), `<select>`, `<textarea>`, `<dialog>`, `<form>` or a `ui/`
         component that takes an `id` has none
  FE-20  in feature code, a `<button>` or a `ui/` component that takes an `id` has
         `type="submit"` and no `form=`
  FE-22  a frontend file holds a colour: `#…`, `rgb(`, `hsl(` or `oklch(` in a string, or
         a class of Tailwind's palette (`bg-red-100`); or a `style={{…}}` whose values
         are all literals
  TE-8   a production Rust file holds a test module (`#[cfg(test)]`, then `mod … {`)
         where a sibling `<file>_tests.rs`, or `<file>_<subject>_tests.rs`, is asked;
         declares `mod tests;` or a `#[path]` of another name; or declares it before code
  TE-12  an `assert!`, `assert_eq!` or `assert_ne!`, over one line or several, holds an
         `.unwrap()`, an `.expect(` or the `_err` form of one
  TE-14  a frontend test mocks (`vi.mock`) a component of `src/ui/`: a module whose
         name starts with a capital and does not end in `Store`, or a folder that
         holds one, its barrel included, which the mock replaces whole
  TE-16  a frontend test gives `beforeEach` an arrow function with no block body
  EE-1   a file of `e2e/` finds an element by a literal text (`button=Save`) or by an
         `aria-label`
  EE-2   a file of `e2e/` calls `.setValue(`
  EE-3   a file of `e2e/` calls `browser.url(`
  EE-5   a file of `e2e/` waits (`waitUntil(`, `waitForDisplayed(`…) with no `timeout`; or a
         test of `e2e/`, its helpers apart, calls `browser.pause(` or `setTimeout(`

Feature code is `src/features/` and `src/shell/`. A test file (`*_tests.rs`, a file of
`src-tauri/tests/`, `*.test.ts(x)`, `*.spec.ts(x)`) is read by the TE rules and BE-3 only, a file of `e2e/` by the EE rules only. A Rust
item under `#[cfg(test)]` is read by TE-8, TE-12 and BE-3 only. `src/bindings.ts`, a
`__preview__/` folder and a comment are not read.

The ratchet is the base: no list of today's places is kept. A file may break a rule as
often as on the base, never more; a new file, never. A file git reads as renamed is
compared with its old path, and a `<file>_tests.rs`, or a
`<file>_<subject>_tests.rs`, also keeps the places `<file>.rs`
had on the base and no longer has: tests that move there (TE-8) are not rewritten
(BE-37). Except a missing `id`: a file that differs from the base is
left with none, and a file the branch does not change keeps those it has.

What differs between projects is read from `.claude/daneel.json` as the base has it, key
`arch-check`:
  `components`  the `ui/` components that take an `id`
                (default `Button`, `IconButton`, `FAB`, `TextField`, `DateField`)
  `exempt`      per rule, the paths it does not read, `*` allowed
                (default `{"FE-3": ["src/features/shell/*"]}`: the feature that hosts
                the others; a rule named here replaces its default)

It reads lines, not syntax. What it does not see: a public field, a macro, or an item that
shares its name with one used outside (BE-5); a test module
of another name than `tests` with no `#[path]` (TE-8); a `Result<…, String>` written over
several lines (BE-8); a test gate other than a bare `#[cfg(test)]` line (BE-2); an import
whose path is built at run time (FE-3); a use case of several contexts that left one of
them for a test only, or reaches it by a relative path (BE-3); a key a comment still names
(FE-18); a colour in a CSS file, one of digits alone after a space (`1px solid #000`), or one held by a class of the project's own palette
(FE-22); a text that holds a brace or one of `=;()|&` (FE-17); a
type that derives `Deserialize` by hand, or through a macro (BE-7); a selector held by a
variable (EE-1); a tag that takes its props by a spread, whose
`id` may come through it (FE-19); an `id` a component does not pass on to its element
(FE-19); a repository whose trait is named otherwise, or implemented outside
`src-tauri/src/`, unless it is reached by its `infrastructure` path; an infrastructure
item a context's `mod.rs` exports again, or reached by a relative path
(`super::infrastructure`) (BE-19); a `ui/` component mocked through a file of another folder
that exports it again (TE-14); a submit button whose `type` is not a literal (FE-20); an
assertion of another name, such as `assert_matches!` (TE-12); an `allow` written over several lines (BE-40); a clock read through a name the file
imports (`use chrono::Utc as Clock`) or another crate's call (BE-33).

It reads the files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 no
failure; 1 at least one failure, each printed; 2 usage error, a setting it does not know,
or no base to compare with.
"""

import argparse
import fnmatch
import json
import posixpath
import re
import sys
from collections import Counter
from pathlib import Path

from check_base import (
    Base, Found, Place, Stop, base_commit, code_lines, files_at, guarded, key, load_settings, new_places, production_lines, project_root, tracked,
    without_comments, without_strings,
)

# What a project may set in `.claude/daneel.json` under `arch-check`, with its default.
SETTINGS = {
    "components": ["Button", "IconButton", "FAB", "TextField", "DateField"],
    "exempt": {"FE-3": ["src/features/shell/*"]},
}
CONTEXTS = "src-tauri/src/context/"
USE_CASES = "src-tauri/src/use_cases/"
FEATURES = "src/features/"
FEATURE_CODE = (FEATURES, "src/shell/")
RAW_INTERACTIVE = re.compile(r"<(button|input|select|textarea|a)(?=[\s>/]|$)")
WITH_AN_ID = ["button", "input", "select", "textarea", "dialog", "form"]
UI = "src/ui/"
LITERAL_ATTRIBUTE = re.compile(r'(?<![\w-])(aria-label|placeholder|title|label)="[^"]*[A-Za-z]{3,}')
BETWEEN_TAGS = re.compile(r"(?<![=\-])>([^<>{}=;()|&]*[^\W\d_]{2,}[^<>{}=;()|&]*)</[A-Za-z]")
IMPORT = re.compile(r"""(?:from\s+|import\(\s*)["']([^"']+)["']""")


def settings_of(root: Path, base: str) -> dict:
    settings = load_settings(root, base, "arch-check", SETTINGS)
    components = settings["components"]
    if not isinstance(components, list) or not all(isinstance(name, str) and re.fullmatch(r"[A-Z]\w*", name) for name in components):
        raise Stop("arch-check.components in .claude/daneel.json is not a list of component names")
    exempt = settings["exempt"]
    if not isinstance(exempt, dict) or not all(
        isinstance(paths, list) and all(isinstance(path, str) for path in paths) for paths in exempt.values()
    ):
        raise Stop("arch-check.exempt in .claude/daneel.json is not an object of rule to paths")
    unknown = set(exempt) - set(RULES) - set(TOGETHER)
    if unknown:
        raise Stop(f"arch-check.exempt in .claude/daneel.json names a rule this script does not check: {', '.join(sorted(unknown))}")
    settings["exempt"] = {**SETTINGS["exempt"], **exempt}
    return settings


# ------------------------------------------------------------------ reading

def is_rust(path: str) -> bool:
    return path.startswith("src-tauri/src/") and path.endswith(".rs") and not path.endswith("_tests.rs")


def is_frontend(path: str, tsx_only: bool = False) -> bool:
    name = posixpath.basename(path)
    if not path.startswith("src/") or path == "src/bindings.ts" or ".test." in name or ".spec." in name or "/__preview__/" in path:
        return False
    return path.endswith(".tsx") or (not tsx_only and path.endswith(".ts"))


def is_frontend_test(path: str) -> bool:
    return path.startswith("src/") and "/__preview__/" not in path and re.search(r"\.(test|spec)\.tsx?$", path) is not None


def is_rust_test(path: str) -> bool:
    return path.endswith(".rs") and (path.startswith("src-tauri/tests/") or (path.startswith("src-tauri/src/") and path.endswith("_tests.rs")))


def named_as(path: str, role: str) -> bool:
    """`gateway.ts`, or a file named as one (`orderGateway.ts`); `.tsx` too."""
    return re.fullmatch(rf"({role}|\w*{role.capitalize()})\.tsx?", posixpath.basename(path)) is not None


def resolved(path: str, target: str) -> str | None:
    """The path an import of the file names, from the checkout's root; none for a package."""
    if target.startswith("@/"):
        return "src/" + target[2:]
    if target.startswith("."):
        return posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
    return None


def component_folders(paths: list[str]) -> set[str]:
    """The folders of `src/ui/` that hold a component, at any depth: a mock of one, or of
    its barrel, replaces every component it exports."""
    found = set()
    for path in paths:
        name = posixpath.basename(path)
        if path.startswith(UI) and is_frontend(path, tsx_only=True) and name[:1].isupper():
            folder = posixpath.dirname(path)
            while folder.startswith("src/ui"):
                found.add(folder)
                folder = posixpath.dirname(folder)
    return found


def repositories(root: Path, paths: list[str]) -> set[str]:
    """The concrete repositories: the types that implement a trait whose name holds `Repository`."""
    found = set()
    for path in paths:
        if is_rust(path):
            text = (root / path).read_text(encoding="utf-8", errors="replace")
            found.update(re.findall(r"\bimpl(?:<[^>]*>)?\s+\w*Repository\w*(?:<[^>]*>)?\s+for\s+(\w+)", text))
    return found


def opening_tags(text: str, names: list[str]):
    """(line number, name, tag text) for each JSX opening tag of those names, its braces
    followed to the `>` that closes it."""
    code = "\n".join(without_comments(line) for line in text.splitlines())
    for match in re.finditer(r"<(%s)(?![\w.-])" % "|".join(map(re.escape, names)), code):
        index = match.end()
        depth = 0
        quote = None
        while index < len(code):
            char = code[index]
            if quote:
                quote = None if char == quote else quote
            elif char in "\"'" and depth == 0:
                quote = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            elif char == ">" and depth == 0:
                break
            index += 1
        yield code.count("\n", 0, match.start()) + 1, match.group(1), code[match.start():index + 1]


# -------------------------------------------------------------------- rules

def be_2(path: str, text: str, settings: dict) -> list[Place]:
    if not is_rust(path):
        return []
    if not path.startswith(CONTEXTS):
        if path == "src-tauri/src/app.rs":     # the composition root
            return []
        inside = re.compile(r"\bcrate::context::(\w+)::((?:domain|application|infrastructure|api)\b|[a-z_]\w*(?=::))")
        return [(number, f"`crate::context::{context}::{module}::…` is a path inside the context: import what `{context}` shows at its root", line)
                for number, line, paths in named_paths(text) for context, module in sorted({pair for found in paths for pair in inside.findall(found)})
                if not (module == "infrastructure" and path.startswith(USE_CASES))]     # BE-19 says it
    context = path[len(CONTEXTS):].split("/")[0]
    places = []
    for number, line, paths in named_paths(text):
        for other in [other for found in paths for other in re.findall(r"\bcrate::context::(\w+)", found)]:
            if other != context:
                places.append((number, f"the context `{context}` names the context `{other}`: a use case coordinates them", line))
        if any(re.search(r"\bcrate::use_cases\b", found) for found in paths):
            places.append((number, f"the context `{context}` names a use case: a use case imports contexts, never the reverse", line))
    return places


def be_3(path: str, text: str, settings: dict) -> list[Place]:
    if not ((is_rust(path) or is_rust_test(path)) and path.startswith(USE_CASES)) or "/" not in path[len(USE_CASES):]:
        return []
    use_case = path[len(USE_CASES):].split("/")[0]
    places = []
    for number, line, paths in named_paths(text, code_lines):     # its tests too
        for other in [other for found in paths for other in re.findall(r"\bcrate::use_cases::(\w+)", found)]:
            if other not in (use_case, "shared"):
                places.append((number, f"the use case `{use_case}` names the use case `{other}`: a use case imports contexts, never another use case", line))
    return places


def use_paths(tree: str) -> list[str]:
    """The paths a `use` tree names: `a::{b, c::{d, e}}` → `a::b`, `a::c::d`, `a::c::e`."""
    opened = tree.find("{")
    if opened < 0:
        return [tree] if tree else []
    depth, parts, start = 0, [], opened + 1
    for index in range(opened, len(tree)):
        depth += {"{": 1, "}": -1}.get(tree[index], 0)
        if (tree[index] == "," and depth == 1) or (tree[index] == "}" and depth == 0):
            parts.append(tree[start:index])
            start = index + 1
            if depth == 0:
                break
    return [tree[:opened] + path for part in parts for path in use_paths(part)]


USE = re.compile(r"\s*(?:pub(?:\([^)]*\))?\s+)?use\s")
INFRASTRUCTURE = re.compile(r"\bcontext::(\w+)::infrastructure\b")


def named_paths(text: str, lines=production_lines):
    """(line number, line, the paths it names): a `use` read whole, its group over several lines
    included, at its first line; any other line as it is, without its strings."""
    statement, first = "", (0, "")
    for number, line in lines(text):
        code = without_strings(line)
        if not (statement or USE.match(code)):
            yield number, line, [code]
            continue
        first = first if statement else (number, line)
        statement += code + " "
        if ";" in code:
            named = re.sub(r"\s+as\s+\w+", "", USE.sub("", statement, count=1).split(";")[0])
            yield *first, use_paths("".join(named.split()))
            statement = ""


def be_19(path: str, text: str, settings: dict) -> list[Place]:
    if not is_rust(path) or not (path.startswith(USE_CASES) or (path.startswith(CONTEXTS) and "/application/" in path)):
        return []
    places = []
    for number, line in production_lines(text):
        code = without_strings(line)
        if re.search(r"\bsqlx\b|\bSqlitePool\b", code):
            places.append((number, "an orchestrator or a service names sqlx: depend on a service, a repository trait or a unit of work trait", line))
        for name in sorted(set(re.findall(r"\b[A-Z]\w*", code)) & settings["repositories"]):
            places.append((number, f"an orchestrator or a service names the concrete repository `{name}`: depend on its trait", line))
    for number, line, paths in named_paths(text):
        for context in sorted({context for found in paths for context in INFRASTRUCTURE.findall(found)}):
            places.append((number, f"an orchestrator or a service reaches the infrastructure of the context `{context}` by its "
                                     "module path: depend on its service, a repository trait or a domain type", line))
    return places


def be_33(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_rust(path) and ("/domain/" in path or "/application/" in path)):
        return []
    clock = re.compile(r"\b(?:Utc|Local|SystemTime|Instant|Zoned|ZonedDateTime|Timestamp)::now\(\)|\bOffsetDateTime::now_(?:utc|local)\(\)")
    return [(number, "`domain/` and `application/` never read the clock: take the time as a parameter or an injected clock", line)
            for number, line in production_lines(text) if clock.search(without_strings(line))]


def untyped_error(line: str) -> str | None:
    """What the line returns with no typed error: a `Result<…>` whose outermost error type is
    `String` or `anyhow::Error`, or anyhow's own `Result`, imported or as a return type."""
    if re.search(r"->\s*anyhow::Result\b|^\s*use anyhow::(?:Result\b|\{[^}]*\bResult\b)", line):
        return "anyhow::Result"
    line = line.rpartition("->")[2] if re.search(r"\bfn\b", line) else line
    for match in re.finditer(r"\bResult<", line):
        depth = 1
        index = match.end()
        last_comma = None
        while index < len(line) and depth > 0:
            char = line[index]
            if char == "<":
                depth += 1
            elif char == ">":
                depth -= 1
            elif char == "," and depth == 1:
                last_comma = index
            index += 1
        error = line[last_comma + 1:index - 1].strip() if depth == 0 and last_comma is not None else None
        if error in ("String", "anyhow::Error"):
            return f"Result<_, {error}>"
    return None


def be_8(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_rust(path) and posixpath.basename(path) == "api.rs"):
        return []
    return [(number, f"a command returns `{untyped}`: return its context's typed error", line)
            for number, line in code_lines(text) if (untyped := untyped_error(line))]


def fe_3(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path) and path.startswith(FEATURES)):
        return []
    feature = path[len(FEATURES):].split("/")[0]
    places = []
    for number, line in code_lines(text):
        for target in IMPORT.findall(line):
            source = resolved(path, target)
            if source and source.startswith(FEATURES) and source[len(FEATURES):].split("/")[0] != feature:
                places.append((number, f"the feature `{feature}` imports `{target}`: move the piece to `ui/` or `infra/`, or re-cut the features", target))
    return places


def fe_6(path: str, text: str, settings: dict) -> list[Place]:
    if not is_frontend(path) or re.fullmatch(r"(gateway|store|\w*(Gateway|Store))\.ts", posixpath.basename(path)):
        return []
    return [(number, "`commands.` outside a `gateway.ts` or a `store.ts`: call the feature's gateway", line)
            for number, line in code_lines(text) if re.search(r"\bcommands\.", without_strings(line))]


def fe_8(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path) and named_as(path, "gateway")):
        return []
    return [(number, "a gateway throws: return the backend's `Result` unchanged", line)
            for number, line in code_lines(text) if re.search(r"\bthrow\b", without_strings(line))]


def fe_10(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path) and named_as(path, "presenter")):
        return []
    places = []
    for number, line in code_lines(text):
        for target in IMPORT.findall(line):
            if target.split("/")[0] in ("react", "react-dom", "react-i18next", "i18next"):
                places.append((number, f"a presenter imports `{target}`: return a value or a translation key, the component renders and translates", target))
    return places


def fe_17(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path, tsx_only=True) and path.startswith(FEATURE_CODE)):
        return []
    places = []
    for number, line in code_lines(text):
        match = LITERAL_ATTRIBUTE.search(line)
        if match:
            places.append((number, f"a literal `{match.group(1)}`: pass it through `t()`", line))
    code = "\n".join(without_comments(line) for line in text.splitlines())
    for found in BETWEEN_TAGS.finditer(code):
        words = " ".join(found[1].split())
        places.append((code.count("\n", 0, found.start(1) + len(found[1]) - len(found[1].lstrip())) + 1, f"a literal text `{words}`: pass it through `t()`", words))
    return places


def be_40(path: str, text: str, settings: dict) -> list[Place]:
    if not is_rust(path):
        return []
    lines = text.splitlines()
    return [(number, "an `allow(clippy::…)` states no reason: add `reason = \"…\"`, or a comment above", line)
            for number, line in production_lines(text)
            if re.match(r"\s*#!?\[allow\(.*clippy::", line) and "reason" not in line and "//" not in lines[number - 1]
            and not (number > 1 and re.match(r"\s*//(?![/!])", lines[number - 2]))]


def fe_15(path: str, text: str, settings: dict) -> list[Place]:
    if not is_frontend(path) or "@tauri-apps/" not in text:
        return []
    return [(number, "the frontend emits a Tauri event: call a command of the backend", line)
            for number, line in code_lines(text) if re.search(r"\bemit(?:To)?\(", without_strings(line))]


COLOUR = re.compile(r"""(?<=["'`\[ ])(?<! (?=\#\d{3,4}\b))\#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?=["'`\] ;,])|\b(?:rgba?|hsla?|oklch)\((?=[\d.\s])""")
PALETTE = re.compile(r"(?<![\w-])(?:bg|text|border(?:-[trblxyse])?|ring|fill|stroke|from|to|via|outline|shadow|divide|accent|decoration|placeholder|caret)-"
                    r"(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-"
                    r"(?:50|[1-9]00|950)\b")
FIXED_STYLE = re.compile(r"""(?<![\w-])style=\{\{\s*(?:["']?[\w-]+["']?\s*:\s*(?:"[^"]*"|'[^']*'|-?[\d.]+)\s*,?\s*)+\}\}""")


def fe_22(path: str, text: str, settings: dict) -> list[Place]:
    if not is_frontend(path):
        return []
    places = []
    for number, line in code_lines(text):
        strings = " ".join(re.findall(r""""[^"]*"|'[^']*'|`[^`]*(?:`|$)""", line))
        places += [(number, f"`{colour}` is a raw colour: use the design system's token", line) for colour in COLOUR.findall(strings) + PALETTE.findall(line)]
    code = "\n".join(without_comments(line) for line in text.splitlines())
    places += [(code.count("\n", 0, found.start()) + 1, "a `style` whose values never change: use the design system's classes", found[0])
               for found in FIXED_STYLE.finditer(code)]
    return places


def fe_19(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path, tsx_only=True) and path.startswith(FEATURE_CODE)):
        return []
    return [(number, f"a raw `<{match.group(1)}>`: take the element from `ui/`", line)
            for number, line in code_lines(text) for match in [RAW_INTERACTIVE.search(line)] if match]


def fe_19_ids(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path, tsx_only=True) and path.startswith((*FEATURE_CODE, UI))):
        return []
    return [(number, f"`<{name}>` has no `id`", tag)
            for number, name, tag in opening_tags(text, [*WITH_AN_ID, *settings["components"]])
            if not re.search(r"\bid=", tag) and "{..." not in tag
            and not (name == "input" and re.search(r"""\btype=["']hidden["']""", tag))]


def fe_20(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_frontend(path, tsx_only=True) and path.startswith(FEATURE_CODE)):
        return []
    return [(number, f"the submit `<{name}>` names no form: add `form=\"<the form's id>\"`", tag)
            for number, name, tag in opening_tags(text, ["button", *settings["components"]])
            if re.search(r"""\btype=(?:["']submit["']|\{\s*["']submit["']\s*\})""", tag) and not re.search(r"\bform=", tag) and "{..." not in tag]


# ------------------------------------------------- rules on several files at once

def read_together(path: str) -> bool:
    return (is_rust(path) or outside(path) or (is_frontend(path) and path != "src/bindings.ts")
            or (path.startswith("src/") and path.endswith(".json") and LOCALE.fullmatch(path) is not None))


def be_1(files: dict[str, str]) -> Found:
    contexts = {path[len(CONTEXTS):].split("/")[0] for path in files if path.startswith(CONTEXTS) and "/" in path[len(CONTEXTS):]}
    return [(f"{CONTEXTS}{context}/mod.rs", (1, f"the context has no `{layer}/` folder: every context has the three, even with an empty `mod.rs`", layer))
            for context in sorted(contexts) for layer in ("application", "domain", "infrastructure")
            if not any(path.startswith(f"{CONTEXTS}{context}/{layer}/") for path in files)]


def be_3_alone(files: dict[str, str]) -> Found:
    imported: dict[str, set[str]] = {}
    for path, text in files.items():
        use_case, _, rest = path[len(USE_CASES):].partition("/")
        if path.startswith(USE_CASES) and rest and use_case != "shared":
            named = [context for _, _, paths in named_paths(text) for found in paths for context in re.findall(r"\bcrate::context::(\w+)", found)]
            imported.setdefault(use_case, set()).update(named)
    return [(f"{USE_CASES}{use_case}/mod.rs", (1, f"the use case `{use_case}` imports the context `{min(contexts)}` only: its work is that context's service's", use_case))
            for use_case, contexts in sorted(imported.items()) if len(contexts) == 1]


LOCALE = re.compile(r"(src/(?:.*/)?locales?)/([a-z]{2,3}(?:-\w+)?)(?:/(.+))?\.json")
PLURAL = re.compile(r"_(?:zero|one|two|few|many|other)$")


def locale_keys(text: str) -> dict[str, int]:
    """Each key of a locale file, its plural ending removed, with its line; none when the
    file is no JSON object."""
    def leaves(value: dict, before: str = ""):
        for name, held in value.items():
            if isinstance(held, dict):
                yield from leaves(held, f"{before}{name}.")
            else:
                yield before + name

    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {}
    names = list(leaves(value)) if isinstance(value, dict) else []
    found, last, every = {}, 0, set(names)
    for name in names:      # in the order of the text
        stem = PLURAL.sub("", name)
        last = max(last, text.find(f'"{name.rpartition(".")[2]}"', last))
        found.setdefault(stem if f"{stem}_other" in every else name, text.count("\n", 0, last) + 1)
        last += 1
    return found


def fe_18(files: dict[str, str]) -> Found:
    tables: dict[tuple[str, str | None], dict[str, str]] = {}
    for path in files:
        if locale := LOCALE.fullmatch(path):
            tables.setdefault((locale[1], locale[3]), {})[locale[2]] = path
    if not tables:
        return []
    code = "\n".join(text for path, text in files.items() if not path.endswith(".json") and not outside(path))
    words = set(re.findall(r"[\w.-]+", code))
    starts = tuple({*re.findall(r"""[`:]([\w.-]+[._-])\$\{""", code), *re.findall(r"""["']([\w.-]+[._-])["']\s*\+""", code)})
    ends = tuple(re.findall(r"\}([._-][\w.-]+)`", code))
    inner = re.findall(r"""keyPrefix:\s*["']([\w.-]+)["']""", code)

    def used(name: str) -> bool:
        parts = name.split(".")
        return (name in words or name.startswith(starts) or name.endswith(ends) or name.rpartition("_")[0] in words
                or any(".".join(parts[:size]) in words for size in range(2, len(parts)))
                or any(name.startswith(prefix + ".") and name[len(prefix) + 1:] in words for prefix in inner))

    found = []
    for (folder, name), paths in sorted(tables.items(), key=str):
        keys = {language: locale_keys(files[path]) for language, path in paths.items()}
        every = {held for names in keys.values() for held in names}
        for language, path in sorted(paths.items()):
            found += [(path, (1, f"`{held}` is missing here, and another language has it", held)) for held in sorted(every - set(keys[language]))]
            found += [(path, (line, f"nothing uses `{held}`: delete it from every language", held)) for held, line in keys[language].items() if not used(held)]
    return found


# A type's definition: where it is, its attributes, its kind, what opens its body, its body.
Type = tuple[str, int, str, str, str, str]
DEFINITION = re.compile(r"((?:#\[(?:[^\[\]]|\[[^\]]*\])*\]\s*)+)(?:pub(?:\([^)]*\))?\s+)?(struct|enum)\s+(\w+)(?:<[^>{]*>)?\s*([{(;])")
COMMAND = re.compile(r"#\[tauri::command[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+\w+(?:<[^>]*>)?\s*\(")


def closed(code: str, start: int, opening: str, closing: str) -> int:
    """The index after what closes the bracket opened just before `start`."""
    depth = 1
    while start < len(code) and depth:
        depth += {opening: 1, closing: -1}.get(code[start], 0)
        start += 1
    return start


def be_7(files: dict[str, str]) -> Found:
    types: dict[str, list[Type]] = {}
    asked = []                                          # (a type's name, the file that names it)
    for path, text in files.items():
        if not is_rust(path):
            continue
        kept = dict(production_lines(text))
        code = "\n".join(kept.get(number, "") for number in range(1, text.count("\n") + 2))
        for held in DEFINITION.finditer(code):
            end = closed(code, held.end(), held[4], {"{": "}", "(": ")"}[held[4]]) if held[4] != ";" else held.end()
            types.setdefault(held[3], []).append((path, code.count("\n", 0, held.start(2)) + 1, held[1], held[2], held[4], code[held.end():end]))
        for held in COMMAND.finditer(code):
            arguments = code[held.end():closed(code, held.end(), "(", ")")]
            arguments = re.sub(r"\bState\s*<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>", "", arguments)     # the app's, not the caller's
            asked += [(name, path) for name in re.findall(r"\b[A-Z]\w*", arguments)]
    seen, found, flattened = set(), [], set()
    while asked:
        name, asker = asked.pop()
        known = types.get(name, [])
        for path, number, attributes, kind, opening, body in [one for one in known if one[0].split("/")[:4] == asker.split("/")[:4]] or known:
            if (name, path) in seen or "Deserialize" not in attributes:
                continue
            seen.add((name, path))
            asked += [(held, path) for held in re.findall(r"\b[A-Z]\w*", body)]
            for field in re.findall(r"serde\([^)]*\bflatten\b[^\]]*\][^:]*:([^\n]*)", body):
                flattened |= set(re.findall(r"\b[A-Z]\w*", field))
            with_data = opening == "{" and (kind == "struct" or re.search(r"[({]", re.sub(r"#\[.*?\]", "", body)))
            if with_data and "deny_unknown_fields" not in attributes and not re.search(r"serde\([^)]*\bflatten\b", body):
                found.append((path, (number, f"a command reads `{name}`: add `#[serde(deny_unknown_fields)]`", name)))
    return sorted(one for one in found if one[1][2] not in flattened)


# Rust's strings, raw ones included, its characters (a lifetime is none) and its comments.
NO_CODE = re.compile(r"""(?<!\w)b?r(#*)".*?"\1|"(?:[^"\\]|\\.)*"|'(?:[^'\\\n]|\\[^\n]{1,8}?)'|//[^\n]*|/\*.*?\*/""", re.S)
CRATE = "src-tauri/src/"
PUB = re.compile(r"^[ \t]*pub\s+(?:(?:async|const|unsafe)\s+)*(fn|struct|enum|trait|type|const|static|mod)\s+(\w+)", re.M)
IMPL = re.compile(r"^[ \t]*(?:unsafe\s+)?impl\b([^{;]*)\{", re.M)
COMMAND_NAME = re.compile(r"#\[(?:tauri::)?command\b[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*pub\s+(?:async\s+)?fn\s+(\w+)")
TYPE = re.compile(r"\b[A-Z]\w*")
TYPES = ("struct", "enum", "trait", "type")


def blank(text: str) -> str:
    """The text with no string nor comment, each character left at its place."""
    return NO_CODE.sub(lambda held: re.sub(r"[^\n]", " ", held[0]), text)


def outside(path: str) -> bool:
    """A Rust file that reaches the crate from outside: a flow test, the binary, a tool."""
    return path.startswith("src-tauri/") and path.endswith(".rs") and (not path.startswith(CRATE) or path == CRATE + "main.rs" or path.startswith(CRATE + "bin/"))


def shown_by(kind: str, code: str, start: int) -> str:
    """What an item shows to the one who uses it: a signature, the public fields, a whole enum or trait."""
    end = re.compile(r"[{;=]" if kind in ("fn", "const", "static") else r"[{;]").search(code, start)
    if not end or kind == "mod":
        return ""
    head = code[start:end.start()]
    if end[0] != "{" or kind == "fn":
        return head
    body = code[end.end():closed(code, end.end(), "{", "}")]
    if kind == "enum":                       # a variant's own name is no type
        depth, parts = 0, [""]
        for char in body:
            depth += {"(": 1, "{": 1, "<": 1, ")": -1, "}": -1, ">": -1}.get(char, 0)
            if char == "," and not depth:
                parts.append("")
            else:
                parts[-1] += char
        body = " ".join(re.sub(r"^(?:\s*#\[[^\]]*\])*\s*\w+", "", part) for part in parts)
    return head + (" ".join(re.findall(r"\bpub\s+\w+\s*:([^\n]*)", body)) if kind == "struct" else body)


def be_5(files: dict[str, str]) -> Found:
    if CRATE + "lib.rs" not in files:       # a binary alone: nothing is outside it
        return []
    items, needed, aside = [], set(), []    # (path, line, kind, owner, name, what it shows)
    paths, calls, owned, again = set(), set(), set(), set()
    for path, text in files.items():
        code = blank(text)
        if outside(path):
            for use in re.findall(r"\buse\s+([^;]+);", code):
                named = use_paths("".join(re.sub(r"\s+as\s+\w+", "", use).split()))
                paths.update(part for one in named for part in one.split("::"))
                owned.update(pair for one in named for pair in zip(one.split("::"), one.split("::")[1:]))
                if any(one.endswith("::*") and not one.startswith("super") for one in named):
                    paths.update(re.findall(r"\w+", code))
            owned.update(re.findall(r"\b(\w+)(?=(?:::<[^;{}()]*>|<[^;{}()]*>)?>?\s*::\s*(\w+))", code))
            calls.update(re.findall(r"\.\s*(\w+)\s*(?:\(|::)", code))
        elif is_rust(path):
            kept = {number for number, _ in production_lines(text)}
            code = "\n".join(line if number in kept else "" for number, line in enumerate(code.split("\n"), 1))
            blocks = [(held.end(), closed(code, held.end(), "{", "}"), held[1]) for held in IMPL.finditer(code)]
            commands = set(COMMAND_NAME.findall(code))
            for found in PUB.finditer(code):
                owner = next((re.sub(r"^\s*<.*?>\s+(?=\w)", "", head) for start, end, head in blocks if start <= found.start() < end), "")
                owner = re.split(r"[<\s]", owner.strip())[0].rpartition("::")[2]
                if found[1] == "mod":           # a module is told by the one that holds it
                    owner = posixpath.basename(posixpath.dirname(path) if path.endswith("/mod.rs") else path[:-3])
                elif not owner:
                    owner = path
                shown = shown_by(found[1], code, found.start())
                items.append((path, code.count("\n", 0, found.start(2)) + 1, found[1], owner, found[2], shown))
                if found[2] in commands:
                    needed.add((path, found[2]))
            aside += [(found[1], found[2]) for found in re.finditer(r"\bimpl\b[^{;]*?\bfor\s+(?:\w+::)*(\w+)[^{;]*\{\s*type\s+\w+\s*=\s*([^;]+);", code)]
            again.update(part for use in re.findall(r"\bpub\s+use\s+([^;]+);", code) for one in use_paths("".join(use.split())) for part in one.split("::"))
            paths.update(re.findall(r"\$crate::(?:\w+::)*(\w+)", code))
    types = {name for _, _, kind, _, name, _ in items if kind in TYPES}
    paths.update(name for left, name in owned if left not in types)     # not `Kind::Refund`, a variant
    paths.update(left for left, _ in owned)
    asked = {name for left, name in owned if left not in types}
    modules = {name for _, _, kind, _, name, _ in items if kind == "mod"}
    renamed = {name for left, name in owned if left not in modules}     # `use …::excel as codec; codec::header`
    grown = -1
    while grown != len(needed):              # what a needed item shows is needed too
        grown = len(needed)
        for path, _, kind, owner, name, shown in items:
            if kind == "mod":
                used = (owner, name) in owned or name in renamed or (name in paths and name in again)
            elif owner == path:
                used = name in paths
            else:                            # a method: of a type that is itself needed
                used = (owner not in types or owner in needed) and (
                    (owner, name) in owned or name in asked or (re.search(r"\bself\b", shown) is not None and name in calls))
            if used or (owner, name) in needed or (kind in TYPES and name in needed):
                needed.add((owner, name))
                needed.update({held for held in TYPE.findall(shown) if held in types} | ({name} if kind in TYPES else set()))
        needed.update(held for owner, given in aside if owner in needed for held in TYPE.findall(given) if held in types)
    return [(path, (line, f"`pub {kind} {name}` is used by nothing outside the crate: make it `pub(crate)`, its re-export too, or private",
                    f"{kind} {'' if owner == path else owner}::{name}")) for path, line, kind, owner, name, _ in items if (owner, name) not in needed]


TOGETHER = {"BE-1": be_1, "BE-3": be_3_alone, "BE-5": be_5, "BE-7": be_7, "FE-18": fe_18}
# An item that moves to another file keeps its place: the base is read whole for these.
ACROSS = {"BE-5"}


def te_8(path: str, text: str, settings: dict) -> list[Place]:
    if not is_rust(path):
        return []
    lines = text.splitlines()
    name = posixpath.basename(path)[:-3]
    production = [number for number, line in production_lines(text) if line.strip()]
    places = []
    for index, line in enumerate(lines):
        if line.strip() != "#[cfg(test)]":
            continue
        first, after = index, index + 1
        while first > 0 and lines[first - 1].lstrip().startswith("#["):
            first -= 1
        while after < len(lines) and lines[after].lstrip().startswith("#["):
            after += 1
        named = re.search(r'^\s*#\[path\s*=\s*"([^"]+)"', "\n".join(lines[first:after]), re.M)
        file = named[1] if named else None
        declared = re.match(r"\s*(?:pub(?:\([\w:]+\))?\s+)?mod\s+(\w+)\s*;", lines[after]) if after < len(lines) else None
        if declared and (file or declared[1] == "tests"):
            if not re.fullmatch(rf"{name}(?:_\w+)?_tests\.rs", file or ""):
                places.append((after + 1, f"the tests of `{name}.rs` are in `{name}_tests.rs` beside it, or `{name}_<subject>_tests.rs`, declared with `#[path]`", lines[after]))
            elif production and production[-1] > after:
                places.append((after + 1, "a test file is declared at the end of its file, after the code", lines[after]))
        if after < len(lines) and re.match(r"\s*(?:pub(?:\([\w:]+\))?\s+)?mod\s+\w+\s*\{", lines[after]):
            places.append((after + 1, f"a test module written in the file: move it to `{name}_tests.rs` beside it, declared with `#[path]`", lines[after]))
    return places


def te_12(path: str, text: str, settings: dict) -> list[Place]:
    if not (is_rust(path) or is_rust_test(path)):
        return []
    code = blank(text)
    places = []
    for found in re.finditer(r"\b(?:debug_)?assert(?:_eq|_ne)?!\s*\(", code):
        end = closed(code, found.end(), "(", ")")
        if re.search(r"\.\s*(?:unwrap|expect)(?:_err)?\(", code[found.end():end]):
            places.append((code.count("\n", 0, found.start()) + 1, "an `unwrap()` or an `expect()` inside an assertion: bind the value on the line before",
                           "".join(text[found.start():end].split())))
    return places


def te_16(path: str, text: str, settings: dict) -> list[Place]:
    if not is_frontend_test(path):
        return []
    code = "\n".join(without_comments(line) for line in text.splitlines())
    return [(code.count("\n", 0, match.start()) + 1, "`beforeEach` returns its expression, which Vitest runs as a teardown: give it a block body", match.group(0))
            for match in re.finditer(r"\bbeforeEach\(\s*(?:async\s*)?\(\s*\)\s*=>(?!\s*\{)[^\n]*", code)]


def te_14(path: str, text: str, settings: dict) -> list[Place]:
    if not is_frontend_test(path):
        return []
    places = []
    for number, line in code_lines(text):
        for target in re.findall(r"""\bvi\.mock\(\s*["']([^"']+)["']""", line):
            source = re.sub(r"/index(\.tsx?)?$", "", resolved(path, target) or "")
            name = posixpath.basename(source)
            if source.startswith("src/ui/") and name[:1].isupper() and not name.endswith("Store"):
                places.append((number, f"a test mocks the `ui/` component `{name}`: render the real one, mock the gateway", target))
            elif source in settings.get("component_folders", ()):
                places.append((number, f"a test mocks the `ui/` folder `{name}`, and with it the components it holds: "
                                       "mock the one module the test replaces, render the real components", target))
    return places


def is_e2e(path: str) -> bool:
    return path.startswith("e2e/") and path.endswith(".ts")


def called(path: str, text: str, pattern: str, message: str) -> list[Place]:
    return [(number, message, line) for number, line in code_lines(text) if re.search(pattern, without_strings(line))] if is_e2e(path) else []


def ee_1(path: str, text: str, settings: dict) -> list[Place]:
    if not is_e2e(path):
        return []
    named = re.compile(r"""\$\$?\(\s*["'`](?:[\w.#-]*\*?=\s*[^\W\d_]|aria/|[^"`]*\[aria-label|[^`]*text\(\)\s*[=,]\s*["'][^\W\d_])""")
    return [(number, "an element is found by its text or its `aria-label`, which change with the language: use its `id`", line)
            for number, line in code_lines(text) if named.search(line)]


def ee_2(path: str, text: str, settings: dict) -> list[Place]:
    return called(path, text, r"\.setValue\(", "`setValue()` does not reach React's state: fill the input through the project's helper")


def ee_3(path: str, text: str, settings: dict) -> list[Place]:
    return called(path, text, r"\bbrowser\.url\(", "`browser.url()` breaks the loaded window: navigate by clicking")


def ee_5(path: str, text: str, settings: dict) -> list[Place]:
    places = []
    if re.search(r"\.(?:test|spec)\.ts$", path):
        places = called(path, text, r"\bbrowser\.pause\(|\bsetTimeout\(", "a test waits for a time, not for a state: wait for what it expects, with a timeout")
    if is_e2e(path):
        code = "\n".join(without_comments(line) for line in text.splitlines())
        for held in re.finditer(r"\.(waitUntil|waitFor[A-Z]\w*)\(", code):
            given = code[held.end():closed(code, held.end(), "(", ")") - 1].strip().rstrip(",")
            read = "\n".join(without_strings(line) for line in given.splitlines())
            # Options passed by name are trusted: `waitUntil(shown, LONG)`.
            if not re.search(r"\btimeout\b", read) and not re.search(r",\s*[\w.]+$" if held[1] == "waitUntil" else r"^[\w.]+$", given):
                places.append((code.count("\n", 0, held.start()) + 1, f"`{held[1]}` states no `timeout`", " ".join(given.split())))
    return places


RULES = {"BE-2": be_2, "BE-3": be_3, "BE-8": be_8, "BE-19": be_19, "BE-33": be_33, "BE-40": be_40, "FE-3": fe_3, "FE-6": fe_6,
         "FE-8": fe_8, "FE-10": fe_10, "FE-15": fe_15, "FE-17": fe_17, "FE-19": fe_19, "FE-20": fe_20, "FE-22": fe_22, "TE-8": te_8,
         "TE-12": te_12, "TE-14": te_14, "TE-16": te_16, "EE-1": ee_1, "EE-2": ee_2, "EE-3": ee_3,
         "EE-5": ee_5}
# What a file the branch changes may not keep, even where the base has it.
CLEARED = {"FE-19": fe_19_ids}


# ------------------------------------------------------------------ the check

def exempt(path: str, rule: str, settings: dict) -> bool:
    return any(fnmatch.fnmatchcase(path, name) for name in settings["exempt"].get(rule, []))


def left_the_sibling(root: Path, path: str, places_of, before_of: "Base", settings: dict) -> list[Place]:
    """For a `<file>_tests.rs` or a `<file>_<subject>_tests.rs`: the places `<file>.rs` had on
    the base and no longer has. Tests that move to their sibling file keep them."""
    if not (path.startswith("src-tauri/src/") and path.endswith("_tests.rs")):
        return []
    stem = path[:-len("_tests.rs")]
    while (before := before_of.read(stem + ".rs")) is None and "_" in posixpath.basename(stem):
        stem = stem.rpartition("_")[0]
    sibling = stem + ".rs"
    if before is None:
        return []
    now = (root / sibling).read_text(encoding="utf-8", errors="replace") if (root / sibling).is_file() else ""
    still = Counter(key(place) for place in places_of(sibling, now, settings))
    gone = []
    for place in places_of(sibling, before.decode(errors="replace"), settings):
        if still[key(place)]:
            still[key(place)] -= 1
        else:
            gone.append(place)
    return gone


def check(root: Path, base: str, settings: dict) -> tuple[list[str], int, int, int]:
    """The failures, then three counts: the files read, the places kept from the base, and
    the places that fail."""
    before_of = Base(root, base)
    failures = []
    files = kept = added = 0
    paths = tracked(root, "src-tauri/src", "src-tauri/tests", "src", "e2e")
    settings = {**settings, "repositories": repositories(root, paths), "component_folders": component_folders(paths)}
    for path in paths:
        if not (is_rust(path) or is_rust_test(path) or is_frontend(path) or is_frontend_test(path) or is_e2e(path)):
            continue
        files += 1
        text = (root / path).read_text(encoding="utf-8", errors="replace")
        for rule, places_of in RULES.items():
            if exempt(path, rule, settings):
                continue
            places = places_of(path, text, settings)
            if not places:
                continue
            before = before_of.read(path)
            old = places_of(path, before.decode(errors="replace"), settings) if before is not None else []
            old += left_the_sibling(root, path, places_of, before_of, settings)
            new = new_places(places, old)
            if not new:
                kept += len(places)
                continue
            kept += len(old)
            added += len(new)
            for number, message, _ in new:
                failures.append(f"{path}:{number}: {message} ({rule})")
            if old:
                failures.append(f"{path}: {rule} is broken {len(places)} times here, {len(old)} on the base: never more than on the base")
        for rule, places_of in CLEARED.items():
            places = [] if exempt(path, rule, settings) else places_of(path, text, settings)
            if not places:
                continue
            before = before_of.read(path)
            if before is not None and before.decode(encoding="utf-8", errors="replace") == text:
                kept += len(places)
                continue
            added += len(places)
            for number, message, _ in places:
                failures.append(f"{path}:{number}: {message} ({rule})")
            if before is not None:
                failures.append(f"{path}: the branch changes this file, so it leaves it with no missing `id` ({rule})")
    now = {path: (root / path).read_text(encoding="utf-8", errors="replace")
           for path in tracked(root, "src-tauri", "src") if read_together(path)}
    found = {rule: places_of(now) for rule, places_of in TOGETHER.items()}
    then = files_at(root, base, read_together) if any(found.values()) else {}
    for rule, places in found.items():
        before: dict[str, list[Place]] = {}
        for path, place in TOGETHER[rule](then) if places else []:
            before.setdefault("" if rule in ACROSS else path, []).append(place)
        left = Counter(key(place) for place in before.get("", []))
        for path in sorted({path for path, _ in places}):
            if exempt(path, rule, settings):
                continue
            here = [place for held, place in places if held == path]
            if rule in ACROSS:
                new = []
                for place in here:
                    left[key(place)] -= 1
                    new += [place] if left[key(place)] < 0 else []
            else:
                new = new_places(here, before.get(before_of.old_path(path), []))
            kept += len(here) - len(new)
            added += len(new)
            failures += [f"{path}:{number}: {message} ({rule})" for number, message, _ in new]
    return failures, files, kept, added


def main() -> int:
    parser = argparse.ArgumentParser(prog="arch-check.py", description="The common rules a script can decide.")
    parser.add_argument("--base", metavar="<ref>", help="the base branch (default `origin/main`, else `main`)")
    args = parser.parse_args()
    root = project_root()
    base = base_commit(root, args.base)
    failures, files, kept, added = check(root, base, settings_of(root, base))
    for failure in failures:
        print(failure)
    if failures:
        print(f"arch-check: {added} places to fix, in {files} files read.")
        return 1
    print(f"arch-check: no failure. {files} files read, {kept} places kept from the base and none added.")
    return 0


if __name__ == "__main__":
    sys.exit(guarded("arch-check", main))

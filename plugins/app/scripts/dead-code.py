#!/usr/bin/env python3
"""dead-code.py — what a Tauri app still holds and nothing reaches, so no one searches
names by hand. Run once a batch, at the batch sweep (`loop.md` § Batch sweep), not in CI.

  dead-code.py [--commands-only]
      the checkout's dead code, one line an item, the path first:
        a command the backend registers and no production frontend code calls
        a Rust item the compiler finds with no production caller, once the crate's
        modules are private and those commands are out of the registered list
      `--commands-only` leaves the compiler out: no build, a second at most.

Commands. Registered: every name in a `collect_commands![…]` or `generate_handler![…]`
of `src-tauri/src/`. Called: the name as a string (`invoke("place_order")`) or as a
member of `commands` (`commands.placeOrder`) in a tracked `src/**/*.ts(x)` file, tests,
`src/bindings.ts` and `__preview__` apart.

Rust. `dead_code` takes every item a library crate shows outside as used, and a Tauri
app's `lib.rs` says `pub mod` for its integration tests. So the compiler is run on a
copy of `src-tauri/`, made in `src-tauri/target/dead-code/checkout/` beside links to the
checkout's other entries, where `lib.rs` is changed: `pub mod x;` becomes `mod x;`; a `pub use` stays public only
for what `src/main.rs` and `src/bin/*.rs` take from the crate, which is also declared
(`pub use crate::shared::logger::BACKEND;`); the commands no frontend code calls leave the
registered lists. Then `cargo check --lib --message-format=json`, with no test: its
`dead_code` warnings are the result. The build stays in `src-tauri/target/dead-code/`
between runs; the first run builds every dependency. The copy has the same path at each
run: a build script that keeps its crate's path (`env!("CARGO_MANIFEST_DIR")`) is not
built again when only the path changes.

What it does not see: a command only a dead frontend function calls; a command called by
a name built at run time; frontend exports and translation keys nothing uses. What it
reports wrongly: an item only an integration test or another feature's binary uses. Each
such item, and a command reached another way, is named in `.claude/daneel.json`, key
`dead-code`: `keep`, an object of item name to the reason it stays; `cargo`, the
arguments added to `cargo check` (a list, default none). Read from the working tree: this
is a report, no gate.

It writes nothing in the checkout but `src-tauri/target/dead-code/`. Python 3.10 or
later. Exit codes: 0 nothing found; 1 at least one item, each printed; 2 it could not
run (no `src-tauri/`, a setting it does not know, a build that fails), the reason printed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

SETTINGS = {"keep", "cargo"}
CRATE = "src-tauri"
REGISTERED = re.compile(r"\b(?:collect_commands|generate_handler)\s*!\s*\[")
NAMED = re.compile(r"`([^`]+)`")  # the items a `dead_code` message names

# An item: where it is, and what to say of it.
Item = tuple[str, int, str]


class Stop(Exception):
    """The script cannot run; the message says why."""


def project_root() -> Path:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    if top.returncode != 0:
        raise Stop("not in a git checkout")
    return Path(top.stdout.strip())


def tracked(root: Path, folder: str) -> list[str]:
    """The files of the folder that git tracks or would track, and that exist."""
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", folder],
                            cwd=root, capture_output=True, check=False)
    paths = set(filter(None, listed.stdout.decode(errors="surrogateescape").split("\0")))
    return sorted(path for path in paths if (root / path).is_file())


def load_settings(root: Path) -> dict:
    path = root / ".claude" / "daneel.json"
    try:
        own = json.loads(path.read_text(encoding="utf-8")).get("dead-code", {}) if path.exists() else {}
    except (OSError, ValueError, AttributeError) as error:
        raise Stop(f"{path} cannot be read: {error}") from error
    if not isinstance(own, dict) or set(own) - SETTINGS:
        unknown = ", ".join(sorted(set(own) - SETTINGS)) if isinstance(own, dict) else "it is no object"
        raise Stop(f"unknown dead-code settings in {path}: {unknown}")
    keep, cargo = own.get("keep", {}), own.get("cargo", [])
    if not isinstance(keep, dict) or not all(isinstance(why, str) and why.strip() for why in keep.values()):
        raise Stop(f"dead-code.keep in {path} is not an object of item name to the reason it stays")
    if not isinstance(cargo, list) or not all(isinstance(argument, str) for argument in cargo):
        raise Stop(f"dead-code.cargo in {path} is not a list of arguments")
    return {"keep": keep, "cargo": cargo}


# ------------------------------------------------------------------ commands

def without_comments(rust: str) -> str:
    """The text with each `//` comment blanked, its length and lines kept."""
    return re.sub(r"//[^\n]*", lambda comment: " " * len(comment.group(0)), rust)


def registered_lists(rust: str) -> list[tuple[int, int]]:
    """Where each registered list's entries start and end, between its brackets."""
    code, found = without_comments(rust), []
    for opened in REGISTERED.finditer(code):
        depth, end = 1, opened.end()
        while end < len(code) and depth:
            depth += {"[": 1, "]": -1}.get(code[end], 0)
            end += 1
        found.append((opened.end(), end - 1))
    return found


def entries(listed: str) -> list[tuple[int, str]]:
    """The entries of a registered list, each with where it starts: cut at the commas
    that are inside no bracket (`export::<A, B>` is one entry)."""
    found, depth, start = [], 0, 0
    for index, character in enumerate(listed + ","):
        depth += {"<": 1, "(": 1, "[": 1, ">": -1, ")": -1, "]": -1}.get(character, 0)
        if character == "," and depth == 0:
            found.append((start, listed[start:index]))
            start = index + 1
    return found


def entry_name(entry: str) -> str | None:
    """`context::order::api::place_order` → `place_order`; none for what is no path."""
    path = re.sub(r"::<.*", "", entry.strip(), flags=re.DOTALL)
    return path.rsplit("::", 1)[-1] if re.fullmatch(r"[A-Za-z_]\w*(::[A-Za-z_]\w*)*", path) else None


def registered(root: Path, paths: list[str]) -> dict[str, tuple[str, int]]:
    """Each registered command: the file and the line that register it."""
    found = {}
    for path in paths:
        rust = (root / path).read_text(encoding="utf-8", errors="replace")
        code = without_comments(rust)
        for start, end in registered_lists(rust):
            for offset, entry in entries(code[start:end]):
                name = entry_name(entry)
                if name:
                    place = start + offset + len(entry) - len(entry.lstrip())
                    found.setdefault(name, (path, code.count("\n", 0, place) + 1))
    return found


def camel(name: str) -> str:
    first, *rest = name.split("_")
    return first + "".join(part[:1].upper() + part[1:] for part in rest)


def is_production_frontend(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (path.startswith("src/") and path.endswith((".ts", ".tsx")) and path != "src/bindings.ts"
            and ".test." not in name and ".spec." not in name and "/__preview__/" not in path)


def unreached(root: Path, commands: dict[str, tuple[str, int]], frontend: list[str]) -> list[str]:
    """The registered commands no production frontend file names."""
    text = "\n".join((root / path).read_text(encoding="utf-8", errors="replace") for path in frontend)
    return [name for name in commands
            if not re.search(rf"""["']{re.escape(name)}["']|\bcommands\s*\??\.\s*{re.escape(camel(name))}\b""", text)]


# ------------------------------------------------------------------ Rust

def crate_name(crate: Path) -> str:
    """The library crate's name: `[lib] name`, else the package's with `_` for `-`."""
    try:
        manifest = (crate / "Cargo.toml").read_text(encoding="utf-8")
    except OSError as error:
        raise Stop(f"{crate / 'Cargo.toml'} cannot be read: {error}") from error
    names = {}
    for section, body in re.findall(r"^\[([\w.-]+)\]\s*$(.*?)(?=^\[|\Z)", manifest, flags=re.MULTILINE | re.DOTALL):
        name = re.search(r"""^name\s*=\s*["']([^"']+)["']""", body, flags=re.MULTILINE)
        if name:
            names[section] = name[1]
    if "lib" not in names and "package" not in names:
        raise Stop(f"{crate / 'Cargo.toml'} names no package")
    return names.get("lib") or names["package"].replace("-", "_")


def use_paths(tree: str) -> list[str]:
    """The paths a `use` tree names: `a::{b, c::{d, e}}` → `a::b`, `a::c::d`, `a::c::e`."""
    tree = tree.strip()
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


def taken_by_the_binaries(crate: Path, name: str) -> set[str]:
    """The paths `src/main.rs` and `src/bin/*.rs` take from the library crate, each cut
    after its first type (`shared::Clock::now` → `shared::Clock`)."""
    taken = set()
    for binary in [crate / "src" / "main.rs", *sorted((crate / "src" / "bin").glob("*.rs"))]:
        if not binary.is_file():
            continue
        code = without_comments(binary.read_text(encoding="utf-8", errors="replace"))
        for tree in re.findall(rf"\buse\s+{name}::([^;]+);", code):
            taken.update(use_paths("".join(re.sub(r"\s+as\s+\w+", "", tree).split())))  # `x as y` is `x`
        taken.update(re.findall(rf"\b{name}::([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)(?!\w|::\{{)", re.sub(rf"\buse\s+{name}::[^;]+;", "", code)))
    cut = set()
    for path in taken:
        parts = [part for part in path.split("::") if part not in ("self", "*")]
        if not parts:
            continue
        first_type = next((index for index, part in enumerate(parts) if part[:1].isupper()), len(parts) - 1)
        cut.add("::".join(parts[:first_type + 1]))
    return cut


def private_root(root_file: str, taken: set[str]) -> str:
    """`lib.rs` with its modules private and public only what the binaries take."""
    modules = set(re.findall(r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;", root_file, flags=re.MULTILINE))
    top = {path for path in taken if "::" not in path}
    def reexport(found: re.Match) -> str:  # over several lines too
        named = any(re.search(rf"\b{re.escape(item)}\b", found[1]) for item in top)
        return found[0] if named else f"pub(crate) use {found[1]};"

    lines = []
    for line in re.sub(r"^pub\s+use\s+([^;]+);", reexport, root_file, flags=re.MULTILINE).splitlines():
        module = re.match(r"^(\s*)pub\s+mod\s+(\w+)\s*;", line)
        if module and module[2] not in top:  # a module a binary takes whole stays public
            line = f"{module[1]}mod {module[2]};"
        lines.append(line)
    taken_in = sorted(path for path in taken if "::" in path and path.split("::", 1)[0] in modules)
    # What the binaries take from this crate: the entries the compiler starts from, in a
    # module of their own so that no name is declared twice at the root.
    lines += ["", "/// The entries.", "#[allow(unused_imports, missing_docs)]", "pub mod dead_code_entries {"]
    lines += [f"    pub use crate::{path};" for path in taken_in]
    return "\n".join([*lines, "}"]) + "\n"


def without_commands(rust: str, names: set[str]) -> str:
    """The file with those commands out of its registered lists."""
    for start, end in reversed(registered_lists(rust)):
        left = [entry for _, entry in entries(rust[start:end]) if entry_name(without_comments(entry)) not in names]
        rust = rust[:start] + ",".join(left) + rust[end:]
    return rust


def copied(root: Path, folder: Path) -> Path:
    """The crate copied into `folder`, made anew, beside links to the checkout's other
    entries, so that a path leaving the crate (`../dist`) still leads where it did."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for entry in root.iterdir():
        if entry.name == CRATE:
            shutil.copytree(entry, folder / CRATE, ignore=shutil.ignore_patterns("target"), symlinks=True)
        elif entry.name != ".git":
            os.symlink(entry, folder / entry.name)
    return folder / CRATE


def compiler_items(crate: Path, copy: Path, target: Path, arguments: list[str]) -> list[Item]:
    """What `cargo check --lib` calls dead in the copy, each at its place in the crate."""
    if not shutil.which("cargo"):
        raise Stop("cargo is not installed")
    ran = subprocess.run(["cargo", "check", "--lib", "--message-format=json", *arguments], cwd=copy,
                         capture_output=True, text=True, env={**os.environ, "CARGO_TARGET_DIR": str(target)}, check=False)
    items, errors, read = [], [], 0
    for line in ran.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") if event.get("reason") == "compiler-message" else None
        if not message:
            continue
        read += 1
        code = (message.get("code") or {}).get("code")
        span = next((span for span in message.get("spans", []) if span.get("is_primary")), None)
        if code == "dead_code" and span:
            items.append((f"{CRATE}/{span['file_name']}", span["line_start"], message["message"]))
        elif message.get("level") == "error" and (code is None or re.fullmatch(r"E\d+", code)) and message.get("spans"):
            errors.append(message.get("rendered") or message["message"])  # a lint the crate denies is no error here
    if errors or (ran.returncode != 0 and not read):
        said = errors[0].strip() if errors else "\n".join(ran.stderr.strip().splitlines()[-12:]) or "no message"
        raise Stop(f"`cargo check --lib` fails on the copy with private modules ({counted(len(errors), 'error')}), the first:\n{said}")
    return sorted(set(items))


def dead_rust(root: Path, commands: set[str], arguments: list[str]) -> list[Item]:
    crate = root / CRATE
    if not (crate / "src" / "lib.rs").is_file():
        raise Stop(f"no {CRATE}/src/lib.rs: the crate has no library root to make private")
    work = crate / "target" / "dead-code"
    copy = copied(root, work / "checkout")
    try:
        root_file = copy / "src" / "lib.rs"
        root_file.write_text(private_root(root_file.read_text(encoding="utf-8"), taken_by_the_binaries(crate, crate_name(crate))), encoding="utf-8")
        for path in (copy / "src").rglob("*.rs"):
            rust = path.read_text(encoding="utf-8", errors="replace")
            if commands and REGISTERED.search(rust):
                path.write_text(without_commands(rust, commands), encoding="utf-8")
        return compiler_items(crate, copy, work / "target", arguments)
    finally:
        shutil.rmtree(work / "checkout", ignore_errors=True)


# ------------------------------------------------------------------ report

def kept(message: str, keep: dict) -> bool:
    """Every item the message names is one the project keeps."""
    names = NAMED.findall(message)
    return bool(names) and all(name in keep for name in names)


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def report(root: Path, settings: dict, commands_only: bool) -> tuple[list[str], int, int]:
    """The lines, then two counts: the commands and the Rust items."""
    if not (root / CRATE).is_dir():
        raise Stop(f"no {CRATE}/ in this checkout")
    rust_files = [path for path in tracked(root, f"{CRATE}/src") if path.endswith(".rs")]
    commands = registered(root, rust_files)
    frontend = [path for path in tracked(root, "src") if is_production_frontend(path)]
    uncalled = [name for name in unreached(root, commands, frontend) if name not in settings["keep"]]
    lines = [f"{commands[name][0]}:{commands[name][1]}: command `{name}` is registered and no frontend code calls it"
             for name in sorted(uncalled, key=lambda name: commands[name])]
    if commands_only:
        return lines, len(uncalled), 0
    items = [item for item in dead_rust(root, set(uncalled), settings["cargo"])
             if not kept(item[2], settings["keep"]) and not set(NAMED.findall(item[2])) <= set(uncalled)]
    return lines + [f"{path}:{number}: {message}" for path, number, message in items], len(uncalled), len(items)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--commands-only", action="store_true")
    args = parser.parse_args()

    def check() -> int:
        root = project_root()
        lines, commands, items = report(root, load_settings(root), args.commands_only)
        for line in lines:
            print(line)
        rust = "the compiler was not run" if args.commands_only else f"{counted(items, 'Rust item')} with no production caller"
        print(f"dead-code: {counted(commands, 'command')} no frontend code calls, {rust}.", file=sys.stderr)
        return 1 if lines else 0

    try:
        return check()
    except Stop as stop:
        print(f"dead-code: {stop}", file=sys.stderr)
    except Exception:  # noqa: BLE001 - whatever it is, the script did not run
        traceback.print_exc()
        print("dead-code: it stopped on the error above, which is this script's, not the project's", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

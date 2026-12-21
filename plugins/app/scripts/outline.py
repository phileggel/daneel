#!/usr/bin/env python3
"""outline.py — a folder's files with their sizes, and a file's items with their lengths, so no agent reads a large file whole to say what it holds.

  outline.py <path> [<path> ...]
      a folder: its Rust and TypeScript files that git tracks or would track, the
      longest first, one line a file: its lines, its lines outside tests, its ceiling
      and whether it is over it, its path from the folder.
      a file (`.rs`, `.ts`, `.tsx`): its top-level items and the functions inside them,
      in the file's order, one line each: the line it starts at, its length outside
      tests, what it is.

A path is read from the working directory. Lines and ceilings are `size-check.py`'s:
every line counted, the ceiling of a production file of `src-tauri/src/` (600) or of
`src/` (300), none for a test file, a generated file, an exempt file or a file
elsewhere. Outside tests: a Rust file without its `#[cfg(test)]` items, as
`arch-check.py` hides them; a test file (`*_tests.rs`, `*.test.ts(x)`) has none; any
other file, all of its lines.

An item is read by its line, with no parser:
  Rust        at the margin, a `fn`, `struct`, `enum`, `union`, `trait`, `impl`, `mod` or
              `macro_rules!`; indented, a `fn`
  TypeScript  at the margin, a `function`, `class`, `interface`, `type`, `enum`,
              `namespace`, `const`, `let` or `var`; indented, a `function`, or a `const`
              or `let` given an arrow function, `useCallback(` or `useMemo(`
An item's length runs to the next item listed, so it holds the comments and attributes
written above that one. What it does not see: an item a macro writes, a class's methods,
a declaration that does not start its line as the formatter leaves it.

It names no theme: grouping the names is the reader's.

The ceilings are read from the working tree's `.claude/daneel.json`, key `size-check`
(`rust`, `frontend`, `generated`, `exempt`): this is a report, no gate. It reads the
files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 printed; 2 usage
error, a setting it does not know, or a path it cannot read: not there, outside the
checkout, or a file that is neither Rust nor TypeScript.
"""

import argparse
import re
import sys
from pathlib import Path

from check_base import SIZE_SETTINGS, Stop, code_lines, guarded, kind_of, lines, local_settings, production_lines, project_root, size_settings, tracked

SOURCES = (".rs", ".ts", ".tsx")
QUALIFIERS = r'(?:pub(?:\([^)]*\))?\s+)?(?:(?:async|unsafe|const|default|extern(?:\s+"[^"]*")?)\s+)*'
RUST_ITEM = re.compile(rf"{QUALIFIERS}(fn|struct|enum|union|trait|impl|mod|macro_rules!)(?=[\s<!]).*")
RUST_INNER = re.compile(rf"\s+{QUALIFIERS}fn\s+\w+")
TS_ITEM = re.compile(
    r"(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:function\*?|class|interface|type|enum|namespace|const|let|var)\s+\w+"
)
TS_INNER = re.compile(
    r"\s+(?:(?:async\s+)?function\*?\s+\w+"
    r"|(?:const|let)\s+\w+\s*(?::[^=]+)?=\s*(?:(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::[^=]+)?=>|use(?:Callback|Memo)\())"
)


def is_test(path: str) -> bool:
    return path.endswith(("_tests.rs", ".test.ts", ".test.tsx"))


def outside_tests(path: str, text: str) -> list[tuple[int, str]]:
    """(line number, line without its comment) for the lines that are no test."""
    if is_test(path):
        return []
    return list(production_lines(text) if path.endswith(".rs") else code_lines(text))


def ceiling_of(path: str, settings: dict) -> int | None:
    kind = kind_of(path, settings["generated"])
    return settings[kind] if kind and path not in settings["exempt"] else None


def named(line: str) -> str:
    """The item as its line declares it, without its visibility, its body, its arguments
    or its value."""
    seen = re.sub(r"^(?:pub(?:\([^)]*\))?\s+|export\s+(?:default\s+)?)", "", line.strip())
    head = re.split(r"[({;=]|\swhere\b", seen, maxsplit=1)[0]
    return re.sub(r"\s+", " ", head).strip()


def items(path: str, kept: list[tuple[int, str]]) -> list[tuple[int, int, bool, str]]:
    """(first line, length outside tests, inside another item, what it is), in order."""
    top, inner = (RUST_ITEM, RUST_INNER) if path.endswith(".rs") else (TS_ITEM, TS_INNER)
    found = []
    for index, (number, line) in enumerate(kept):
        if top.match(line):
            found.append((index, number, False, named(line)))
        elif inner.match(line):
            found.append((index, number, True, named(line)))
    listed = []
    for place, (index, number, inside, name) in enumerate(found):
        later = [other for other, _, deep, _ in found[place + 1:] if inside or not deep]
        listed.append((number, (later[0] if later else len(kept)) - index, inside, name))
    return listed


def of_file(root: Path, path: str, settings: dict) -> list[str]:
    data = (root / path).read_bytes()
    kept = outside_tests(path, data.decode(errors="replace"))
    ceiling = ceiling_of(path, settings)
    count = lines(data)
    reason = settings["exempt"].get(path)
    limit = f"no ceiling, exempt: {reason}" if reason else "no ceiling" if ceiling is None else f"ceiling {ceiling}" + (", over it" if count > ceiling else "")
    out = [f"{path}: {count} lines, {len(kept)} outside tests, {limit}"]
    for number, length, inside, name in items(path, kept):
        out.append(f"{number:>7} {length:>6}  {'    ' if inside else ''}{name}")
    return out


def of_folder(root: Path, folder: str, settings: dict) -> list[str]:
    rows = []
    for path in tracked(root, folder or "."):
        if not path.endswith(SOURCES):
            continue
        data = (root / path).read_bytes()
        ceiling = ceiling_of(path, settings)
        count = lines(data)
        mark = "test" if is_test(path) else "exempt" if path in settings["exempt"] else "-" if ceiling is None else f"{ceiling} over" if count > ceiling else str(ceiling)
        rows.append((count, len(outside_tests(path, data.decode(errors="replace"))), mark, path[len(folder) + 1:] if folder else path))
    over = sum(1 for _, _, mark, _ in rows if mark.endswith("over"))
    out = [f"{folder or '.'}: {len(rows)} files, {sum(row[0] for row in rows)} lines, {over} over their ceiling"]
    for count, kept, mark, name in sorted(rows, key=lambda row: (-row[0], row[3])):
        out.append(f"{count:>7} {kept:>6}  {mark:<9} {name}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(prog="outline.py", description="A folder's files with their sizes, a file's items with their lengths.")
    parser.add_argument("paths", nargs="+", metavar="<path>", help="a folder, or a `.rs`, `.ts` or `.tsx` file")
    args = parser.parse_args()
    root = project_root()
    settings = size_settings(local_settings(root, "size-check", SIZE_SETTINGS))
    out = []
    for given in args.paths:
        there = Path(given).resolve()
        if not there.exists():
            raise Stop(f"{given} is not there")
        if root != there and root not in there.parents:
            raise Stop(f"{given} is outside the checkout")
        path = there.relative_to(root).as_posix()
        if there.is_dir():
            out += of_folder(root, "" if path == "." else path, settings)
        elif path.endswith(SOURCES):
            out += of_file(root, path, settings)
        else:
            raise Stop(f"{given} is neither a folder nor a Rust or TypeScript file")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(guarded("outline", main))

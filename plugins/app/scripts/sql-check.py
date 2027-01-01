#!/usr/bin/env python3
"""sql-check.py — what a script can decide about a SQLite migration, so no agent decides it by reading.

  sql-check.py <migration>...
      the findings of `app:reviewer-sql` that need no judgement, under each file, one per
      line with its line number:
        Transactions    a `-- no-transaction` migration with more than one statement
                        outside its own `BEGIN; … COMMIT;` 🔴
        Idempotency     `CREATE TABLE` or `CREATE INDEX` without `IF NOT EXISTS` 🟡; an
                        `UPDATE` or a `DELETE` that loses what a table held, with no
                        `-- IRREVERSIBLE:` comment in the migration 🟡
        Destructive     a migration `main` already has, edited 🔴 `[DECISION]`
        Foreign keys    a `REFERENCES` column with no index in the same migration 🟡
        Type affinity   `BOOLEAN`, `DATETIME`, `DATE`, `TIMESTAMP` 🟡; `VARCHAR(n)` 🔵
        Primary keys    a table without one 🔴
        NOT NULL        a new column `name`, `created_at` or `status` that may be null 🟡
      then, for the reviewer to judge: each `DROP TABLE`, `DROP COLUMN` and `RENAME
      COLUMN` of a migration that holds no `-- IRREVERSIBLE:` comment, and each key other
      than `id TEXT PRIMARY KEY`.

A column is indexed when it is the primary key, is `UNIQUE`, or comes first in a composite
primary key, in a `UNIQUE (...)` constraint or in a `CREATE INDEX` of the same migration,
on the table's name or on the name an `ALTER TABLE ... RENAME TO` of the migration gives
it. An `UPDATE` loses nothing when each column it sets is one the migration adds, or one its
`WHERE` says `IS NULL`; nor do an
`UPDATE` and a `DELETE` on a table the migration has created by then. A column that is always required under another name, an
`INSERT OR REPLACE`, and a statement inside a trigger are not seen. A temporary table and a `CREATE TABLE ... AS SELECT` have no column read. Comments
and quoted strings are not read as SQL.

The rebuild SQLite's documentation prescribes (https://www.sqlite.org/lang_altertable.html,
"Making Other Kinds Of Table Schema Changes") is no finding: `PRAGMA foreign_keys` off
before the transaction and on after it, when nothing else is outside; and a table created
under another name, then renamed in the same transaction, without `IF NOT EXISTS`, which
would fill a table left over a second time.

Of a migration `main` already has, only the findings the edit brings are printed, after
the edit itself. A path that is no file (a deleted migration) is skipped.

The findings are this plugin's defaults: where the project's SQL conventions say
otherwise, the agent drops the finding.

It reads the files and git, and writes nothing. Exit codes: 0 it ran, the findings or "No
finding." printed; 2 usage error.
"""

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

NAME = r'(?:"[^"]+"|`[^`]+`|\[[^\]]+\]|[\w.]+)'
TABLE = re.compile(rf"CREATE\s+(TEMP(?:ORARY)?\s+)?TABLE\s+(IF\s+NOT\s+EXISTS\s+)?({NAME})\s*(\(.*\))?", re.I | re.S)
INDEX = re.compile(rf"CREATE\s+(?:UNIQUE\s+)?INDEX\s+(IF\s+NOT\s+EXISTS\s+)?{NAME}\s+ON\s+({NAME})\s*\(\s*({NAME})", re.I | re.S)
ADD = re.compile(rf"ALTER\s+TABLE\s+({NAME})\s+ADD\s+(?:COLUMN\s+)?(.*)", re.I | re.S)
RENAME = re.compile(rf"ALTER\s+TABLE\s+({NAME})\s+RENAME\s+TO\s+({NAME})", re.I | re.S)
DESTRUCTIVE = re.compile(rf"\b(DROP\s+TABLE(?:\s+IF\s+EXISTS)?\s+{NAME}|DROP\s+COLUMN\s+{NAME}|RENAME\s+COLUMN\s+{NAME})", re.I)
TRIGGER = re.compile(r"\s*CREATE\s+(?:TEMP(?:ORARY)?\s+)?TRIGGER\b", re.I)
BEGIN = re.compile(r"BEGIN(\s+(DEFERRED|IMMEDIATE|EXCLUSIVE))?(\s+TRANSACTION)?$", re.I)
CLOSE = re.compile(r"(COMMIT|END|ROLLBACK)(\s+TRANSACTION)?$", re.I)
KEYS_SWITCH = re.compile(r"PRAGMA\s+foreign_keys\b", re.I)
CONSTRAINT = re.compile(r"(CONSTRAINT|PRIMARY|UNIQUE|FOREIGN|CHECK)\b", re.I)
AFTER_TYPE = re.compile(r"\b(CONSTRAINT|PRIMARY|NOT|NULL|UNIQUE|CHECK|DEFAULT|COLLATE|REFERENCES|GENERATED|AS)\b", re.I)
COLUMNS = re.compile(rf"\(\s*({NAME})")
AFFINITY = (
    (re.compile(r"BOOLEAN$", re.I), "🟡", "NUMERIC affinity: `INTEGER` 0/1"),
    (re.compile(r"(DATETIME|DATE|TIMESTAMP)$", re.I), "🟡", "NUMERIC affinity: `TEXT` ISO-8601"),
    (re.compile(r"VARCHAR\s*\(\s*\d+\s*\)$", re.I), "🔵", "the length is ignored: `TEXT`"),
)
REQUIRED = ("name", "created_at", "status")
CHANGE = re.compile(rf"(?:WITH\b.*?\)\s*)?(?:UPDATE\s+(?:OR\s+\w+\s+)?({NAME})(?:\s+AS\s+\w+)?\s+SET\s+(.*)|DELETE\s+FROM\s+({NAME}))", re.I | re.S)
IRREVERSIBLE = re.compile(r"--\s*IRREVERSIBLE:", re.I)


def bare(name: str) -> str:
    return name.strip().strip('"`[]').lower()


def masked(text: str) -> str:
    """The SQL with comments and quoted strings blanked, lines kept."""
    out, i = [], 0
    while i < len(text):
        if text.startswith("--", i):
            end = text.find("\n", i)
            end = len(text) if end == -1 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = len(text) if end == -1 else end + 2
        elif text[i] == "'":
            end = i + 1
            while end < len(text):
                if text[end] == "'":
                    if text.startswith("''", end):
                        end += 2
                        continue
                    break
                end += 1
            end += 1
        else:
            out.append(text[i])
            i += 1
            continue
        out.append(re.sub(r"[^\n]", " ", text[i:end]))
        i = end
    return "".join(out)


def split(text: str, at: str) -> list[tuple[int, str]]:
    """The pieces of text between `at` outside parentheses, each with its offset."""
    pieces, depth, start = [], 0, 0
    for i, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == at and depth <= 0:
            pieces.append((start, text[start:i]))
            start = i + 1
    pieces.append((start, text[start:]))
    return pieces


def statements(sql: str) -> list[tuple[int, str]]:
    """Each statement with its offset; a trigger's body stays in its statement."""
    found, pending = [], None
    for offset, piece in split(sql, ";"):
        if pending:
            pending = (pending[0], pending[1] + ";" + piece)
            if piece.strip().upper() == "END":
                found.append(pending)
                pending = None
        elif TRIGGER.match(piece):
            pending = (offset, piece)
        elif piece.strip():
            found.append((offset, piece))
    return found + ([pending] if pending else [])


def column(item: str) -> tuple[str, str, str]:
    """A column definition's name, type and what follows the type."""
    name = re.match(rf"\s*({NAME})", item)
    rest = item[name.end():]
    stop = AFTER_TYPE.search(rest)
    kind = rest[: stop.start()] if stop else rest
    return bare(name.group(1)), " ".join(kind.split()), rest[len(kind):]


def clauses(text: str) -> dict[str, str]:
    """What follows the `SET` of an `UPDATE`, cut at its own `FROM` and `WHERE`, not at one
    inside parentheses."""
    parts, part, depth = {"SET": "", "FROM": "", "WHERE": ""}, "SET", 0
    for piece in re.split(r"([()]|\b(?:FROM|WHERE)\b)", text, flags=re.I):
        depth += {"(": 1, ")": -1}.get(piece, 0)
        if not depth and piece.upper() in parts:
            part = piece.upper()
        else:
            parts[part] += piece
    return parts


def outside(text: str, sql: str) -> list[tuple[int, str]]:
    """The statements a `-- no-transaction` migration runs outside its own transaction, each
    with its offset; none when nothing but `PRAGMA foreign_keys` is there, or a single one."""
    if not text.startswith("-- no-transaction"):  # as SQLx reads it
        return []
    found, inside = [], False
    for offset, statement in statements(sql):
        words = statement.strip()
        if BEGIN.match(words) or CLOSE.match(words):
            inside = bool(BEGIN.match(words))
        elif not inside:
            found.append((offset + len(statement) - len(statement.lstrip()), words))
    return found if len(found) > 1 and not all(KEYS_SWITCH.match(words) for _, words in found) else []


def read(text: str) -> tuple[list[str], list[str]]:
    """One migration's findings and what is left to judge."""
    sql = masked(text)
    line = lambda offset: sql.count("\n", 0, offset) + 1  # noqa: E731
    found, judge = [], []
    renamed, indexed, foreign = {}, set(), []  # foreign: (line, table, column)
    created, added = set(), set()  # so far: the tables the migration creates, the columns it adds
    unguarded = {}  # the findings of the tables this transaction created, by name
    if loose := outside(text, sql):
        at = line(next(offset for offset, words in loose if not KEYS_SWITCH.match(words)))
        found.append(f"🔴 line {at} — {len(loose)} statements of a `-- no-transaction` migration are outside its own `BEGIN; … COMMIT;`")

    def typed(at: int, table: str, name: str, kind: str) -> None:
        for shape, sign, why in AFFINITY:
            if shape.match(kind):
                found.append(f"{sign} line {at} — `{table}.{name}` is `{kind.upper()}` ({why})")

    def nullable(at: int, table: str, name: str, rest: str) -> None:
        if name in REQUIRED and not re.search(r"\bNOT\s+NULL\b|\bPRIMARY\s+KEY\b|\bAS\s*\(", rest, re.I):
            found.append(f"🟡 line {at} — `{table}.{name}` may be null: `NOT NULL`")

    for offset, statement in statements(sql):
        start = offset + len(statement) - len(statement.lstrip())
        at = line(start)
        if move := RENAME.match(statement.strip()):
            renamed[bare(move.group(1))] = bare(move.group(2))
            if bare(move.group(1)) in created:
                created = created - {bare(move.group(1))} | {bare(move.group(2))}
            else:
                created.discard(bare(move.group(2)))
            if rebuilt := unguarded.pop(bare(move.group(1)), None):
                found.remove(rebuilt)
        elif BEGIN.match(statement.strip()) or CLOSE.match(statement.strip()):
            unguarded = {}
        elif index := INDEX.match(statement.strip()):
            if not index.group(1):
                found.append(f"🟡 line {at} — `CREATE INDEX` without `IF NOT EXISTS`")
            indexed.add((bare(index.group(2)), bare(index.group(3))))
        elif add := ADD.match(statement.strip()):
            table = bare(add.group(1))
            name, kind, rest = column(add.group(2))
            added.add((table, name))
            nullable(at, table, name, rest)
            typed(at, table, name, kind)
            if re.search(r"\bREFERENCES\b", rest, re.I) and not re.search(r"\b(UNIQUE|PRIMARY\s+KEY)\b", rest, re.I):
                foreign.append((at, table, name))
        elif table := TABLE.match(statement.strip()):
            temporary, guarded, name, body = table.groups()
            name = bare(name)
            created.add(name)
            if not guarded and not temporary:
                unguarded[name] = f"🟡 line {at} — `CREATE TABLE {name}` without `IF NOT EXISTS`"
                found.append(unguarded[name])
            if temporary or not body:
                continue
            inside = start + table.start(4) + 1
            key = None  # (line, text) of the primary key
            for where, item in split(body[1 : body.rindex(")")], ","):
                if not item.strip():
                    continue
                here = line(inside + where + len(item) - len(item.lstrip()))
                if CONSTRAINT.match(item.strip()):
                    first = COLUMNS.search(item)
                    if re.search(r"\b(PRIMARY\s+KEY|UNIQUE)\b", item, re.I) and first:
                        indexed.add((name, bare(first.group(1))))
                    if re.search(r"\bPRIMARY\s+KEY\b", item, re.I):
                        key = (here, " ".join(item.split()))
                    elif re.search(r"\bFOREIGN\s+KEY\b", item, re.I) and first:
                        foreign.append((here, name, bare(first.group(1))))
                    continue
                col, kind, rest = column(item)
                typed(here, name, col, kind)
                nullable(here, name, col, rest)
                if re.search(r"\b(PRIMARY\s+KEY|UNIQUE)\b", rest, re.I):
                    indexed.add((name, col))
                if re.search(r"\bPRIMARY\s+KEY\b", rest, re.I):
                    usual = col == "id" and kind.upper() == "TEXT" and not re.search(r"\bAUTOINCREMENT\b", rest, re.I)
                    key = None if usual else (here, " ".join(item.split()))
                    key = key or (here, "")
                if re.search(r"\bREFERENCES\b", rest, re.I):
                    foreign.append((here, name, col))
            if key is None:
                found.append(f"🔴 line {at} — `{name}` has no primary key")
            elif key[1]:
                judge.append(f"line {key[0]} — `{name}`'s key is `{key[1]}`, not `id TEXT PRIMARY KEY`")
        elif change := CHANGE.match(statement.strip()):
            columns = None
            if change.group(1):
                parts = clauses(change.group(2))
                columns = {bare(one) for _, item in split(parts["SET"], ",") for one in re.findall(NAME, item.split("=", 1)[0])}
                where = parts["WHERE"]
                while (flat := re.sub(r"\([^()]*\)", " ", where)) != where:      # a condition inside parentheses is none of its own
                    where = flat
                if not re.search(r"\bOR\b|(?<!\bIS )\bNOT\b", " ".join(where.split()), re.I) and all(
                    re.search(rf"\b{re.escape(one)}\b[\"`\]]?\s+IS\s+NULL\b", where, re.I) for one in columns
                ):
                    continue
            table = bare(change.group(1) or change.group(3))
            new = table in created or (columns is not None and all((table, one) in added for one in columns))
            if not new and not IRREVERSIBLE.search(text):
                found.append(f"🟡 line {at} — `{'DELETE' if columns is None else 'UPDATE'}` on `{table}` loses what it held, and no `-- IRREVERSIBLE: <reason>` comment")
        for hit in DESTRUCTIVE.finditer(statement):
            if not IRREVERSIBLE.search(text):
                judge.append(f"line {line(offset + hit.start())} — `{' '.join(hit.group(1).split())}`, and no `-- IRREVERSIBLE:` comment in the migration")

    for at, table, name in foreign:
        names = {table, renamed.get(table, table)}
        if not any((one, name) in indexed for one in names):
            found.append(f"🟡 line {at} — `{table}.{name}` references a table and has no index in this migration")
    order = lambda finding: int(re.search(r"line (\d+)", finding).group(1))  # noqa: E731
    return sorted(found, key=order), sorted(judge, key=order)


def brought(now: list[str], had: list[str]) -> list[str]:
    """The lines of now that had does not hold, whatever line of the migration each names."""
    what = lambda finding: re.sub(r"line \d+ — ", "", finding, count=1)  # noqa: E731
    left = Counter(what(finding) for finding in had)
    kept = []
    for finding in now:
        if left[what(finding)]:
            left[what(finding)] -= 1
        else:
            kept.append(finding)
    return kept


def on_main(path: Path) -> str | None:
    """The migration as `main` has it where the branch left it, or nothing."""

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(path.parent), *args], capture_output=True, check=False)

    top, fork = git("rev-parse", "--show-toplevel"), git("merge-base", "HEAD", "main")
    if top.returncode != 0 or fork.returncode != 0:
        return None
    inside = path.resolve().relative_to(Path(top.stdout.decode().rstrip("\n")).resolve()).as_posix()
    blob = git("cat-file", "blob", f"{fork.stdout.decode().strip()}:{inside}")
    return blob.stdout.decode("utf-8", errors="replace") if blob.returncode == 0 else None


def main(argv: list[str] | None = None) -> int:
    paths = sys.argv[1:] if argv is None else argv
    if not paths or any(path.startswith("-") for path in paths):
        print("usage: sql-check.py <migration>...", file=sys.stderr)
        return 2
    lines, judged = [], []
    for name in paths:
        path = Path(name)
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        found, judge = read(text)
        was = on_main(path)
        if was is not None and was != text:
            had, had_judge = read(was)
            found = ["🔴 `[DECISION]` a migration `main` already has, edited: fix forward with a new one", *brought(found, had)]
            judge = brought(judge, had_judge)
        if found:
            lines += [name, *(f"- {finding}" for finding in found)]
        if judge:
            judged += [name, *(f"- {one}" for one in judge)]
    print("\n".join(lines or ["No finding."]))
    if judged:
        print("\nTo judge:\n" + "\n".join(judged))
    return 0


if __name__ == "__main__":
    sys.exit(main())

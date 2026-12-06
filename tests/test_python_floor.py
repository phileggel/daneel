"""The plugins' scripts say "Python 3.10 or later". Python 3.12 let an f-string's expression
hold a backslash or the quote that opens the string; on 3.10 and 3.11 either is a syntax
error, and the script does not start. The tests run on one interpreter, so this reads the
scripts' tokens instead. Run with `python3 -m unittest discover -s tests`."""

import io
import sys
import tokenize
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted(path for path in (ROOT / "plugins").rglob("*.py") if "evals" not in path.relative_to(ROOT).parts)


def quote(start: str) -> str:
    """The quote that opens a string token, its prefix letters aside."""
    return start.lstrip("rRbBfFuU")[:3] if start.lstrip("rRbBfFuU")[:3] in ('"""', "'''") else start.lstrip("rRbBfFuU")[:1]


def newer_than_3_11(source: str) -> list[str]:
    """What an f-string of the source holds that Python 3.10 and 3.11 refuse, each with its line."""
    found, opened = [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.FSTRING_START:
            if opened and quote(token.string) == opened[-1]:
                found.append(f"line {token.start[0]}: an f-string inside an f-string, with the same quote")
            opened.append(quote(token.string))
        elif token.type == tokenize.FSTRING_END:
            opened.pop()
        elif opened and token.type != tokenize.FSTRING_MIDDLE:
            if "\\" in token.string:
                found.append(f"line {token.start[0]}: a backslash in an f-string's expression")
            elif token.type == tokenize.STRING and quote(token.string) == opened[-1]:
                found.append(f"line {token.start[0]}: the f-string's own quote in its expression")
    return found


@unittest.skipUnless(sys.version_info >= (3, 12), "an older Python refuses these scripts by itself")
class EveryScriptStartsOnPython310(unittest.TestCase):
    def test_no_f_string_needs_python_3_12(self):
        self.assertTrue(SCRIPTS)
        faults = [f"{path.relative_to(ROOT)}: {fault}" for path in SCRIPTS
                  for fault in newer_than_3_11(path.read_text(encoding="utf-8"))]
        self.assertEqual(faults, [], "Python 3.10 and 3.11 refuse the whole script")

    def test_it_sees_what_python_3_12_added_and_nothing_else(self):
        bad = ("a = f\"<{name}{' class=\\\\\"id\\\\\"' if x else ''}>\"\n"
               "b = f\"{d[\"key\"]}\"\n"
               "c = f\"{f\"{x}\"}\"\n")
        self.assertEqual(newer_than_3_11(bad), ["line 1: a backslash in an f-string's expression",
                                                "line 2: the f-string's own quote in its expression",
                                                "line 3: an f-string inside an f-string, with the same quote"])
        good = ("a = f\"{', '.join(names)} and {d['key']}\\n\"\n"
                "b = f'{x:>{width}} {f\"{y}\"}'\n"
                "c = f\"\"\"{d[\"key\"]}\"\"\"\n")
        self.assertEqual(newer_than_3_11(good), [])


if __name__ == "__main__":
    unittest.main()

"""One table of lane reports read by both copies of the findings' parser: run-entry's
merge.py, which asks a grade for each, and flow-audit.py, which counts them. Two plugins
share no code, so the table is what holds the copies together. Run with
`python3 -m unittest discover -s tests`."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PARSERS = {
    "merge.py": load("merge_parser", "plugins/app/skills/run-entry/scripts/merge.py").severe_findings,
    "flow-audit.py": load("audit_parser", "plugins/flow/skills/flow-audit/scripts/flow-audit.py").severe_findings,
}

# A reviewer says why it moved a rule's level (protocol, step 5), and names both signs.
MOVED_DOWN = """<!-- review:backend -->
## reviewer-backend — 🟡 2 warning(s), 🔵 1 suggestion(s) across 2 file(s).

### 🟡 Warning (should fix)
- `src/order/service.rs:40` the total is computed twice
- `src/order/repo.rs:12` the query has no limit

### 🔵 Suggestion (consider)
- `src/order/service.rs:55` a needless `.clone()` (🔵 rather than 🟡 because the path is small)
"""

# (what the case shows, the report, the findings' opening words)
REPORTS = [
    ("a 🔵 item that names 🟡 in its sentence is no finding", MOVED_DOWN,
     ["`src/order/service.rs:40` the total is c", "`src/order/repo.rs:12` the query has no "]),
    ("ℹ️ first, then 🔴 in the sentence: no finding",
     "### Notes\n- ℹ️ on an unchanged line, so not the 🔴 it would be\n", []),
    ("🔵 first on a plain line outside any section: no finding",
     "**B — Rule quality**: 🔵 a hint, 🟡 on a hot path\n", []),
    ("the first sign is 🟡 under a 🔵 heading: still a finding",
     "### 🔵 Suggestion (consider)\n- this would be 🟡 on a hot path\n- 🟡 the amount is a float\n",
     ["on a hot path", "the amount is a float"]),
    ("🟡 first, then 🔵 in the sentence: a finding",
     "**B — Rule quality**: 🟡 the scope is missing (🔵 in a draft)\n", ["the scope is missing (🔵 in a draft)"]),
    ("an item under a 🟡 heading that names 🔵 first is a finding, by its heading",
     "### 🟡 Warning (should fix)\n- the limit is missing (🔵 in a test, 🟡 here)\n  - 🔵 a side note, not 🟡\n",
     ["the limit is missing (🔵 in a test, 🟡 here)"[:40]]),
    ("a line that only counts findings is none, whatever comes first",
     "🔵 1 suggestion(s), 🟡 0 warning(s)\n🔴 1 critical, 🟡 2 warning(s), 🔵 0 suggestion(s) across 3 file(s).\n", []),
]


class TheFirstSignOfALineDecides(unittest.TestCase):
    def test_both_parsers_read_each_report_the_same(self):
        for name, parser in PARSERS.items():
            for case, report, findings in REPORTS:
                with self.subTest(parser=name, case=case):
                    self.assertEqual(parser(report), findings)


if __name__ == "__main__":
    unittest.main()

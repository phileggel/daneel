"""Tests for app's grades.py — every (b) and (c) grade of a PR body carries its source,
and each test it says was seen red is named — run with
`python3 -m unittest discover -s tests`. The script reads one local file and the
branch's diff, which the tests stand in for."""

import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/app/skills/run-entry/scripts/grades.py"
SPEC = importlib.util.spec_from_file_location("grades", SCRIPT)
grades = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(grades)


def lacking(body: str) -> list[tuple[int, str]]:
    return [(number, lacks) for number, lacks, _ in grades.unsourced(body)]


class ADeferredFinding(unittest.TestCase):
    def test_a_b_line_with_its_issue_passes(self):
        self.assertEqual(lacking("- (b) the retry has no ceiling — filed #412\n"), [])

    def test_a_b_line_dropped_with_its_reason_passes(self):
        for line in ("- (b) no test names ORD-020 — dropped — written with the rule's next change\n",
                     "- (b) a clearer name for `total` — Dropped - a wording, nothing a user sees\n"):
            self.assertEqual(lacking(line), [], line)

    def test_a_b_line_dropped_with_no_reason_is_refused(self):
        for line in ("- (b) no test names ORD-020 — dropped\n", "- (b) dropped: later\n",
                     "- (b) the retry has no ceiling — dropped —\n", "- (b) the dropped frames — not now\n"):
            self.assertEqual(lacking(line), [(1, grades.NO_ISSUE)], line)

    def test_a_b_line_with_no_issue_is_refused(self):
        self.assertEqual(lacking("- (b) the retry has no ceiling — in the spec's open questions\n"),
                         [(1, grades.NO_ISSUE)])


class ARejectedFinding(unittest.TestCase):
    def test_each_kind_of_citation_after_the_dash_passes(self):
        for source in ("src-tauri/src/auth/session.rs holds it", "decided in #380", "ADR keeps the code only",
                       "measured at 3 ms", "the owner said so", "see glossary.md"):
            with self.subTest(source):
                self.assertEqual(lacking(f"- (c) the error loses its cause — {source}\n"), [])

    def test_a_c_line_that_says_only_older_is_refused(self):
        self.assertEqual(lacking("- (c) older\n"), [(1, grades.NO_CITATION)])
        self.assertEqual(lacking("- (c) the error loses its cause — pre-existing\n"), [(1, grades.NO_CITATION)])

    def test_a_path_in_the_finding_is_not_its_citation(self):
        """The finding names the file it is about: only what follows the dash is the source."""
        self.assertEqual(lacking("- (c) src-tauri/src/auth/session.rs:42 unwraps — older\n"),
                         [(1, grades.NO_CITATION)])

    def test_a_hyphen_between_spaces_is_a_dash(self):
        self.assertEqual(lacking("- (c) the error loses its cause - ADR-009\n"), [])


class ARejectionOnTheBranchsOwnFiles(unittest.TestCase):
    """Daneel ticket #161: a (c) on what the branch adds stands on more than the branch's
    own files (loop § 5)."""

    CHANGED = ("ARCHITECTURE.md", "src-tauri/src/accounts/api.rs")
    FILES = {"src-tauri/src/accounts/api.rs": "pub fn create(dto: CreateDto) -> Result<Id, AccountError>"}

    def lacking(self, line):
        return [lacks for _, lacks, _ in grades.unsourced(line, self.CHANGED, self.FILES.get)]

    def test_a_citation_of_only_the_branch_s_files_is_refused(self):
        for line in ("- 🟡 logging (c) — ARCHITECTURE.md: no logger exists yet",
                     "- (c) the DTO is loose — `src-tauri/src/accounts/api.rs:12`, as it was",
                     "- (c) the DTO is loose — api.rs keeps it"):
            with self.subTest(line):
                self.assertEqual(self.lacking(line), [grades.BRANCH_ONLY])

    def test_what_lets_it_stand(self):
        for source in ("ARCHITECTURE.md, measured on this branch: 3 ms",
                       "ARCHITECTURE.md — the owner, 2026-11-29",
                       "ARCHITECTURE.md, as #38 asks", "ARCHITECTURE.md and ADR-004",
                       "api.rs: `-> Result<Id, AccountError>` already names it",
                       "docs/frontend-rules.md, which the branch leaves alone",
                       "ARCHITECTURE.md and docs/frontend-rules.md"):
            with self.subTest(source):
                self.assertEqual(self.lacking(f"- (c) the error loses its cause — {source}"), [])

    def test_a_quote_the_cited_file_does_not_hold_is_refused(self):
        self.assertEqual(self.lacking("- (c) the error loses its cause — api.rs: `-> Result<(), String>`"),
                         [grades.BRANCH_ONLY])


class ABody(unittest.TestCase):
    def test_only_b_and_c_lines_are_read(self):
        body = "Closes #12\n\n- (a) the amount is an integer of cents now\n- a line of prose\n"
        self.assertEqual(lacking(body), [])

    def test_each_refused_line_is_reported_with_its_number(self):
        body = "Closes #12\n- (b) too big for this PR\n- (a) fixed\n- (c) older\n"
        self.assertEqual(lacking(body), [(2, grades.NO_ISSUE), (4, grades.NO_CITATION)])


class ATestSeenRed(unittest.TestCase):
    """Daneel ticket #325: the loop asks a pull request's body where each test was seen
    red, and 25 of 53 merged `feat` and `fix` bodies of three projects did not say it."""

    CHANGED = ("src-tauri/src/invoice/split.rs", "src/features/invoice/Split.test.tsx", "docs/removed.md",
               "src-tauri/src/invoice/total.rs", "docs/invoice.md", "e2e/invoice.spec.ts", "tests/removed_test.rs")
    FILES = {"src-tauri/src/invoice/split.rs": "#[test]\nfn inv_031_a_refund_keeps_its_sign() {}\nfn main() {}",
             "src/features/invoice/Split.test.tsx": 'it("refuses a part over the total (#124)", () => {})',
             "src-tauri/src/invoice/total.rs": "pub fn total_of_the_parts() -> i64 { 0 }",
             "docs/invoice.md": "A refund keeps its sign, as the latest invoices show.",
             "e2e/invoice.spec.ts": 'it("pays in two parts", async () => {})'}

    def lacking(self, body, kind="fix", changed=None):
        found = grades.unproven(body, kind, self.CHANGED if changed is None else changed, self.FILES.get, "origin/main")
        return [(number, lacks) for number, lacks, _ in found]

    def test_a_test_named_as_a_changed_file_writes_it_passes(self):
        for line in ("- a refund keeps its sign — `inv_031_a_refund_keeps_its_sign`, seen red on `main`\n",
                     "- a part over the total is refused: `refuses a part over the total (#124)`. Seen red: accepted before.\n",
                     "- Seen red: `split.rs::inv_031_a_refund_keeps_its_sign` gave -3 for 3\n",
                     "- Seen red: without the guard, `inv_031_a_refund_…` keeps the minus\n",
                     "Tests first: five seen red (`src/features/invoice/Split.test.tsx`).\n",
                     "- the window pays in two parts: `invoice.spec.ts`, seen red\n"):
            self.assertEqual(self.lacking(line), [], line)

    def test_a_name_on_the_line_that_continues_the_item_passes(self):
        body = "- a refund keeps its sign (INV-031):\n  `inv_031_a_refund_keeps_its_sign`,\n  seen red on `main`\n"
        self.assertEqual(self.lacking(body), [])

    def test_seen_red_with_no_test_a_changed_file_holds_is_refused(self):
        for line in ("Tests first: five seen red. No `.tsx` changed.\n",
                     "- Seen red: flooring replaced by rounding up failed 3 of the core's 8 tests\n",
                     "- Six were seen red on `main`'s code\n",
                     "- seen red: `inv_099_no_such_test`\n",
                     "- seen red: `…`\n",
                     "- seen red: `fn`\n",
                     "- seen red: `docs/removed.md`\n",
                     "- seen red: `tests/removed_test.rs`\n"):
            self.assertEqual(self.lacking(line), [(1, grades.NOT_NAMED)], line)

    def test_what_a_file_with_no_test_holds_is_no_test(self):
        """A path counts when it is a test file's; a name, when a file that holds tests holds it."""
        for line in ("- seen red: `total_of_the_parts` gave 0\n",
                     "- seen red: `keeps its sign`\n",
                     "- seen red: `latest invoices`\n",
                     "- seen red: `src-tauri/src/invoice/split.rs`\n",
                     "- seen red: `docs/invoice.md`\n"):
            self.assertEqual(self.lacking(line), [(1, grades.NOT_NAMED)], line)

    def test_a_path_says_it_holds_tests_by_the_word_not_by_its_letters(self):
        for path in ("tests/a.rs", "src/a_test.py", "test_pay.py", "src/pay_tests.rs", "Split.test.tsx", "e2e/pay.spec.ts",
                     "InvoiceTest.kt", "TestHelper.java"):
            self.assertTrue(grades.TEST_PATH.search(path), path)
        for path in ("docs/latest.md", "docs/spec/invoice.md", "src/attestation.rs", "src/contest.rs", "docs/testing.md"):
            self.assertFalse(grades.TEST_PATH.search(path), path)

    def test_the_test_is_looked_for_in_its_own_item_only(self):
        body = "- `inv_031_a_refund_keeps_its_sign` guards INV-031\n- the total: seen red\n\n`inv_031_a_refund_keeps_its_sign`\n"
        self.assertEqual(self.lacking(body), [(2, grades.NOT_NAMED)])

    def test_a_feat_or_a_fix_that_says_nothing_of_its_tests_is_refused(self):
        for kind in ("feat", "fix"):
            self.assertEqual(self.lacking("Closes #124\n\nA refund keeps its sign.\n", kind), [(0, grades.NO_RED)], kind)
        for kind in ("refactor", "chore", "docs", ""):
            self.assertEqual(self.lacking("Closes #124\n\nA refund keeps its sign.\n", kind), [], kind)

    def test_no_test_with_its_reason_after_a_dash_passes(self):
        for line in ("- the guide's wording — no test — closed by its diff\n", "No test - a guide's wording only.\n"):
            self.assertEqual(self.lacking(line, "feat"), [], line)
        for line in ("- no test\n", "- no test —\n", "- no test: later\n", "- no tester — was free\n"):
            self.assertEqual(self.lacking(line, "feat"), [(0, grades.NO_RED)], line)


class TheExitCode(unittest.TestCase):
    def run_on(self, body: str, kind: str = "chore") -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "body.md"
            file.write_text(body, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), \
                    mock.patch.object(grades, "branch_kind", return_value=kind), \
                    mock.patch.object(grades, "branch_files", return_value=[]) as diff:
                code = grades.main([str(file)])
        diff.assert_called_once_with("origin/main")
        return code, out.getvalue()

    def test_one_when_a_fix_says_nothing_of_its_tests_and_zero_when_it_says_why_none(self):
        code, out = self.run_on("Closes #124\n", "fix")
        self.assertEqual(code, 1)
        self.assertIn("the body: a `feat` or `fix` whose body has no `seen red`", out)
        self.assertEqual(self.run_on("Closes #124\n- no test — a guide's wording\n", "fix")[0], 0)

    def test_two_when_the_branch_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "body.md"
            file.write_text("- (a) fixed\n", encoding="utf-8")
            err = io.StringIO()
            failed = subprocess.CalledProcessError(128, ["git", "branch"])
            with contextlib.redirect_stderr(err), mock.patch.object(grades, "branch_kind", side_effect=failed), \
                    mock.patch.object(grades, "branch_files", return_value=[]):
                self.assertEqual(grades.main([str(file)]), 2)
        self.assertIn("could not be read", err.getvalue())

    def test_zero_when_every_line_carries_its_source(self):
        code, _ = self.run_on("- (b) the retry has no ceiling — #412\n- (c) a shorter name — the owner keeps it\n")
        self.assertEqual(code, 0)

    def test_one_and_each_line_printed_when_a_source_lacks(self):
        code, out = self.run_on("- (c) older\n")
        self.assertEqual(code, 1)
        self.assertIn("line 1: (c) with no citation after a dash", out)
        self.assertIn("grades.py", out.splitlines()[-1])

    def test_two_when_the_branch_s_diff_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "body.md"
            file.write_text("- (a) fixed\n", encoding="utf-8")
            err = io.StringIO()
            failed = subprocess.CalledProcessError(128, ["git", "diff"])
            with contextlib.redirect_stderr(err), mock.patch.object(grades, "branch_kind", return_value="fix"), \
                    mock.patch.object(grades, "branch_files", side_effect=failed) as diff:
                self.assertEqual(grades.main([str(file), "origin/trunk"]), 2)
        diff.assert_called_once_with("origin/trunk")
        self.assertIn("diff against origin/trunk could not be read", err.getvalue())

    def test_two_when_the_file_cannot_be_read(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(grades.main(["/nonexistent/body.md"]), 2)
            self.assertEqual(grades.main([]), 2)
        self.assertIn("could not be read", err.getvalue())


if __name__ == "__main__":
    unittest.main()

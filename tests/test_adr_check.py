"""Tests for app's adr-check.py — what a script can decide about a folder of ADRs — run
with `python3 -m unittest discover -s tests`. Each test works in a temporary git checkout
of an invented project."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/app/scripts/adr-check.py"
README = """# ADRs

| ADR | Title | Status |
| --- | --- | --- |
| [ADR-001](001-one-queue.md) | One queue | Superseded by ADR-002 |
| [ADR-002](002-two-queues.md) | Two queues, shortened | Accepted — supersedes ADR-001 |
"""


def adr(number, title, date, status):
    return f"# ADR {number:03d} — {title}\n\n**Date**: {date}\n**Status**: {status}\n\n## Context\n\nWhy.\n\n## Decision\n\nWhat.\n\n## Consequences\n\nBoth.\n"


ONE = adr(1, "One queue", "2026-01-10", "Superseded by ADR-002")
TWO = adr(2, "Two queues for the two kinds of order", "2026-02-10", "Accepted — supersedes ADR-001")


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


class AdrCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        (self.repo / "docs/adr").mkdir(parents=True)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.write("README.md", README)
        self.write("001-one-queue.md", ONE)
        self.write("002-two-queues.md", TWO)

    def write(self, name, text):
        (self.repo / "docs/adr" / name).write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def check(self, *args):
        result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_a_folder_with_nothing_to_report_says_so_and_a_shortened_title_is_not_a_finding(self):
        self.assertEqual(self.check(), "No finding.\n")
        self.assertEqual(self.check("docs/adr/README.md"), "No finding.\n")

    def test_the_structure_is_the_readmes(self):
        self.write("002-two-queues.md", TWO.replace("# ADR 002 —", "# ADR 2 —").replace("## Decision", "## Choice"))
        self.assertEqual(self.check(), "A — Structure\n- 🔴 ADR-002 — its first line is not `# ADR 002 — {Title}`\n- 🔴 ADR-002 — no section `## Decision`\n")
        self.assertNotIn("no section", self.check("--sections", "Context,Consequences"))

    def test_a_number_no_adr_has_is_a_gap_unless_the_readme_names_it(self):
        row = "| [ADR-004](004-a.md) | A | Accepted |\n"
        self.write("004-a.md", adr(4, "A", "2026-03-10", "Accepted"))
        self.write("README.md", README + row)
        self.assertEqual(self.check(), "A — Structure\n- 🟡 ADR-003 — no such ADR, and the README does not say it was removed\n")
        self.write("README.md", README + row + "\nADR-003 was removed: a naming choice.\n")
        self.assertEqual(self.check(), "No finding.\n")

    def test_a_status_is_one_of_those_allowed(self):
        row = "| [ADR-003](003-a.md) | A | {} |\n"
        for status, allowed in (("Accepted (owner)", True), ("Accepted.", True), ("Proposed", False), ("Accepted, I think", False), ("Retired — the spec holds it", False)):
            with self.subTest(status):
                self.write("003-a.md", adr(3, "A", "2026-03-10", status))
                self.write("README.md", README + row.format(status))
                self.assertEqual("its status is none of those allowed" not in self.check(), allowed)
        self.assertNotIn("none of those", self.check("--statuses", "Retired"))

    def test_a_link_to_an_adr_that_does_not_exist_is_critical_in_both_directions(self):
        self.write("001-one-queue.md", ONE.replace("ADR-002", "ADR-009"))
        self.write("002-two-queues.md", TWO.replace("ADR-001", "ADR-008"))
        out = self.check()
        self.assertIn("- 🔴 ADR-001 — superseded by ADR-009, which does not exist\n", out)
        self.assertIn("- 🔴 ADR-002 — supersedes ADR-008, which does not exist\n", out)

    def test_a_link_the_other_adr_does_not_return_is_critical(self):
        self.write("002-two-queues.md", TWO.replace("Accepted — supersedes ADR-001", "Accepted"))
        self.assertIn("- 🔴 ADR-001 — superseded by ADR-002, whose status does not say it supersedes ADR-001\n", self.check())
        self.write("002-two-queues.md", TWO)
        self.write("001-one-queue.md", ONE.replace("Superseded by ADR-002", "Accepted"))
        self.assertIn("- 🔴 ADR-002 — supersedes ADR-001, whose status does not say it is superseded by ADR-002\n", self.check())

    def test_an_adr_itself_superseded_owes_no_link_back_and_one_may_supersede_several(self):
        self.write("002-two-queues.md", TWO.replace("Accepted — supersedes ADR-001", "Superseded by ADR-003"))
        self.write("003-no-queue.md", adr(3, "No queue", "2026-03-10", "Accepted — supersedes ADR-002, ADR-004"))
        self.write("004-a-cache.md", adr(4, "A cache", "2026-03-11", "Superseded by ADR-003"))
        self.write("README.md", README.replace("Accepted — supersedes ADR-001 |", "Superseded by ADR-003 |")
                   + "| ADR-003 | No queue | Accepted — supersedes ADR-002, ADR-004 |\n| ADR-004 | A cache | Superseded by ADR-003 |\n")
        self.assertEqual(self.check(), "No finding.\n")

    def test_a_date_in_the_future_or_before_the_adr_below_is_a_warning(self):
        self.write("002-two-queues.md", TWO.replace("2026-02-10", "2026-01-09"))
        self.assertEqual(self.check(), "C — Status and supersedes\n- 🟡 ADR-002 — dated 2026-01-09, before ADR-001's 2026-01-10\n")
        self.write("002-two-queues.md", TWO.replace("2026-02-10", "2999-01-01"))
        self.assertEqual(self.check(), "C — Status and supersedes\n- 🟡 ADR-002 — dated 2999-01-01, in the future\n")

    def test_the_index_is_compared_with_the_files(self):
        self.write("003-no-queue.md", adr(3, "No queue", "2026-03-10", "Accepted"))
        self.write("README.md", README.replace("| Superseded by ADR-002 |", "| Accepted |") + "| ADR-007 | Gone | Accepted |\n")
        self.assertEqual(self.check(), "D — Index\n- 🔴 ADR-003 — missing from the index\n"
                                       "- 🟡 ADR-001 — the index says `Accepted`, the file `Superseded by ADR-002`\n"
                                       "- 🔴 ADR-007 — a row of the index, and no such ADR\n")

    def test_a_status_is_the_file_s_when_its_first_words_and_its_adrs_are(self):
        self.write("003-old.md", adr(3, "Old", "2026-03-10", "Retired — `docs/rules.md` holds it (owner, 2026-03-12)"))
        self.write("README.md", README + "| ADR-003 | Old | Retired — the rules |\n")
        self.assertEqual(self.check("--statuses", "Retired"), "No finding.\n")

    def test_a_note_in_parentheses_after_a_row_s_status_is_no_difference(self):
        """Daneel ticket #326: a project's README may ask for a note after the status, as `Accepted (owner-asked)`."""
        self.write("003-no-queue.md", adr(3, "No queue", "2026-03-10", "Accepted") + "**Origin**: owner-asked\n")
        self.write("README.md", README + "| ADR-003 | No queue | Accepted (owner-asked) |\n")
        self.assertEqual(self.check(), "No finding.\n")

    def test_another_status_before_the_parenthesis_is_still_a_difference(self):
        self.write("003-no-queue.md", adr(3, "No queue", "2026-03-10", "Superseded by ADR-002"))
        self.write("README.md", README + "| ADR-003 | No queue | Accepted (owner-asked) |\n")
        self.assertIn("- 🟡 ADR-003 — the index says `Accepted (owner-asked)`, the file `Superseded by ADR-002`\n", self.check())

    def test_no_index_is_critical_and_another_table_a_suggestion(self):
        self.write("README.md", "# ADRs\n\nNone listed.\n")
        self.assertEqual(self.check(), "D — Index\n- 🔴 no index: the README holds no table whose rows name `ADR-{NNN}`\n")
        self.write("README.md", README.replace("| ADR | Title | Status |", "| Number | Decision | State |"))
        self.assertEqual(self.check(), "D — Index\n- 🔵 the index is not the table `ADR | Title | Status`\n")

    def test_a_status_written_as_a_section_is_read_and_an_adr_not_read_is_said(self):
        self.write("001-one-queue.md", "# ADR-001: One queue\n\n## Status\n\nSuperseded by ADR-002\n\n## Context\n\nWhy.\n\n## Decision\n\nWhat.\n\n## Consequences\n\nBoth.\n")
        self.assertEqual(self.check(), "No finding.\n\nNot read:\n- ADR-001 — no date read\n")
        self.write("001-one-queue.md", "# One queue\n")
        self.assertIn("Not read:\n- ADR-001 — no date and no status read\n", self.check())

    def test_only_what_the_change_brings_is_printed_and_all_prints_the_rest(self):
        self.write("002-two-queues.md", TWO.replace("2026-02-10", "2026-01-09"))
        self.write("001-one-queue.md", ONE.replace("**Date**: 2026-01-10\n", "**Date**: 2026-01-10\n").replace("Superseded by ADR-002", "Superseded by ADR-002"))
        self.commit("a folder with an old fault")
        self.assertIn("before ADR-001's", self.check())  # the folder as main has it: every finding
        git(self.repo, "checkout", "-q", "-b", "feat/3-no-queue")
        self.write("003-no-queue.md", adr(3, "No queue", "2026-03-10", "Accepted"))
        self.assertEqual(self.check(), "D — Index\n- 🔴 ADR-003 — missing from the index\n")
        self.assertEqual(self.check("--all"), "C — Status and supersedes\n- 🟡 ADR-002 — dated 2026-01-09, before ADR-001's 2026-01-10\n"
                                              "D — Index\n- 🔴 ADR-003 — missing from the index\n")

    def test_a_folder_that_is_not_there_is_a_usage_error_and_nothing_is_written(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "docs/decisions/README.md"], cwd=self.repo, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("docs/decisions is not a folder", result.stderr)
        self.commit("start")
        self.check()
        self.assertEqual(git(self.repo, "status", "--short"), "")


if __name__ == "__main__":
    unittest.main()

"""Tests for app's spec-check.py — what a script can decide about a spec — run with
`python3 -m unittest discover -s tests`. Each test works in a temporary git checkout of an
invented project."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/app/scripts/spec-check.py"
README = "# Specs\n\n| Trigram | Spec |\n| --- | --- |\n| ORD | orders.md |\n"
SPEC = """# Business Rules — Orders (ORD)

## Context

An order is what a customer asked for.

## Business Rules

**ORD-010 — Cancelling (backend)**

A customer cancels an order until it ships.

**ORD-020 — Refund (backend)**

A refund is paid within 14 days. The message reads "you may ask again".

- by the same means as the payment.

## Examples

| ID | Situation | Result |
| --- | --- | --- |
| ORD-010-E1 | An order placed, not packed | Cancelled; its lines go back to stock |
| ORD-020-E1 | A refund of 80 paid by card | Paid back on the card within 14 days |
"""


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


class Check(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        (self.repo / "docs/spec").mkdir(parents=True)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.spec = self.repo / "docs/spec/orders.md"
        self.write("docs/spec/README.md", README)
        self.write("docs/spec/orders.md", SPEC)
        self.commit("start")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def edit(self, old, new, path="docs/spec/orders.md"):
        text = (self.repo / path).read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.write(path, text.replace(old, new))

    def run_script(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True)

    def out(self, *args):
        result = self.run_script(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout


class Lint(Check):
    def lint(self, *args):
        return self.out("lint", "docs/spec/orders.md", *args)

    def test_a_spec_with_nothing_to_report_says_so(self):
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_required_section_missing_is_critical_and_the_readme_s_own_are_given(self):
        self.edit("## Context", "## Background")
        self.assertEqual(self.lint(), "A — Structure\n- 🔴 the section `Context` is missing\n")
        self.assertEqual(self.lint("--sections", "background, Business rules"), "No finding.\n")
        self.assertIn("- 🔴 the section `Entity Definition` is missing", self.lint("--sections", "Entity Definition", "--all"))

    def test_a_spec_with_no_rule_is_critical(self):
        self.write("docs/spec/orders.md", "# Orders (ORD)\n\n## Context\n\n## Business Rules\n\n- ORD-010 a rule with no bold title\n")
        self.assertIn("- 🔴 no rule: no ID in a bold title that begins a paragraph", self.lint())

    def test_an_id_outside_the_pattern_is_critical_and_the_readme_s_pattern_is_given(self):
        self.edit("**ORD-020 — Refund", "**ORD-20 — Refund")
        self.edit("| ORD-020-E1 |", "| ORD-20-E1 |")
        self.assertIn(r"- 🔴 ORD-20 — its ID is not in the pattern `[A-Z]{3}-\d{3}`", self.lint())
        self.assertEqual(self.lint("--id", r"[A-Z]{3}-\d{2,3}"), "No finding.\n")

    def test_a_trigram_the_readme_does_not_hold_is_critical(self):
        self.write("docs/spec/README.md", "# Specs\n\nThe ORDERS spec is orders.md; see FORD and ORD2.\n")
        self.assertIn("- 🔴 ORD — the trigram is not registered in README.md", self.lint())
        self.write("docs/guide.md", "Trigrams: ORD.\n")
        self.assertEqual(self.lint("--readme", "docs/guide.md"), "No finding.\n")

    def test_no_readme_is_said(self):
        (self.repo / "docs/spec/README.md").unlink()
        self.assertIn("- 🔴 ORD — no spec README at docs/spec/README.md: the trigram is registered nowhere", self.lint())

    def test_a_title_without_the_trigram_is_a_warning(self):
        self.edit("# Business Rules — Orders (ORD)", "# Business Rules — Orders")
        self.assertEqual(self.lint(), "A — Structure\n- 🟡 ORD — the trigram is missing from the title\n")

    def test_a_trigram_another_spec_of_the_folder_uses_is_a_warning(self):
        self.write("docs/spec/archive.md", "# Archive (ORD)\n\n**ORD-900 — Archiving (backend)**\n\nAn order is archived.\n")
        self.write("docs/spec/invoices.md", "# Invoices (INV)\n\n**INV-010 — Due date**\n\nSee ORD-010.\n")
        self.assertEqual(self.lint(), "D — DDD and architecture\n- 🟡 ORD — the trigram of archive.md too\n")

    def test_a_finding_the_spec_had_before_the_change_is_not_the_change_s(self):
        self.edit("# Business Rules — Orders (ORD)", "# Business Rules — Orders")
        self.edit("| ORD-020-E1 |", "| ORD-030-E1 | A parcel comes back | Put back in stock |\n| ORD-020-E1 |")
        self.commit("two old faults")
        self.assertIn("ORD-030-E1", self.lint())  # the spec as it stands: every finding
        self.edit("## Context", "## Background")
        self.assertEqual(self.lint(), "A — Structure\n- 🔴 the section `Context` is missing\n")
        self.assertEqual(self.lint("--all"), "A — Structure\n- 🔴 the section `Context` is missing\n"
                                             "- 🟡 ORD — the trigram is missing from the title\n"
                                             "H — Examples\n- 🔴 ORD-030-E1 — no rule ORD-030 in this spec\n")

    def test_should_and_may_are_left_to_the_reviewer(self):
        """Most rules that hold "may" state what is allowed: a script cannot tell."""
        self.edit("A customer cancels an order", "A customer may cancel an order, and should;")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_an_example_of_no_rule_is_critical(self):
        self.edit("| ORD-020-E1 |", "| ORD-030-E1 | A parcel comes back | Put back in stock |\n| ORD-020-E1 |")
        self.assertIn("H — Examples\n- 🔴 ORD-030-E1 — no rule ORD-030 in this spec\n", self.lint())

    def test_a_cell_of_more_than_one_sentence_is_a_warning_however_long_one_sentence_is(self):
        self.edit("An order placed, not packed", "The customer opens the order placed on Monday 12/01/2026, which nobody "
                  "packed yet (2.5 kg, i.e. one parcel), and cancels it.")
        self.assertEqual(self.lint(), "No finding.\n")
        self.edit("and cancels it.", "and cancels it. Then the customer leaves.")
        self.assertIn("- 🟡 ORD-010-E1 — a line of 2 sentences: one sentence a line, a step each (`<br>` between two)", self.lint())

    def test_a_use_case_s_steps_are_one_a_line_each_after_its_number(self):
        self.edit("An order placed, not packed", "1. The customer opens the order of 12/01/2026.<br>2. The customer cancels it.<BR/>"
                  "3) The customer confirms.")
        self.assertEqual(self.lint(), "No finding.\n")
        self.edit("2. The customer cancels it.", "2. The customer cancels it. The page reloads.")
        self.assertIn("- 🟡 ORD-010-E1 — a line of 2 sentences", self.lint())

    def test_what_a_cell_quotes_may_hold_several_sentences(self):
        self.edit("Cancelled; its lines go back to stock", 'Refused: "Too late. Call us." under the button, '
                  "« Trop tard. Appelez-nous. » in French, `a. b` in the log; nothing is cancelled.")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_rule_s_id_may_end_in_a_letter_and_its_example_adds_e_and_a_number(self):
        self.edit("**ORD-020 — Refund (backend)**", "**ORD-020A — Refund (backend)**")
        self.edit("| ORD-020-E1 |", "| ORD-020A-E1 |")
        self.assertEqual(self.lint("--id", r"[A-Z]{3}-\d{3}[A-Z]?"), "No finding.\n")
        self.edit("| ORD-020A-E1 |", "| ORD-020B-E1 |")
        self.assertIn("- 🔴 ORD-020B-E1 — no rule ORD-020B in this spec", self.lint("--id", r"[A-Z]{3}-\d{3}[A-Z]?"))

    def test_a_rule_s_id_may_end_in_a_small_letter_so_a_bare_letter_makes_no_example(self):
        """`ORD-020e` is a rule where the project's pattern says so; an example of it is `ORD-020e-E1`."""
        self.edit("**ORD-020 — Refund (backend)**", "**ORD-020e — Refund (backend)**")
        self.edit("| ORD-020-E1 |", "| ORD-020e-E1 |")
        self.assertEqual(self.lint("--id", r"[A-Z]{3}-\d{3}[a-z]?"), "No finding.\n")

    def test_an_example_written_with_a_bare_letter_is_told_the_form(self):
        self.edit("| ORD-020-E1 |", "| ORD-020a |")
        out = self.lint()
        self.assertIn("- 🔴 ORD-020a — its ID is not in the pattern `[A-Z]{3}-\\d{3}`; an example of ORD-020 is `ORD-020-E` and a number", out)
        self.assertIn("To judge: added or changed rules with no example: ORD-020a.", out)  # read as a rule: it proves none

    def test_more_than_12_examples_in_one_change_is_a_warning_counted_against_the_commit(self):
        rows = "".join(f"| ORD-010-E{number} | Situation {number} | Result {number} |\n" for number in range(2, 14))
        self.edit("| ORD-020-E1 |", rows + "| ORD-020-E1 |")
        self.assertNotIn("examples added or changed", self.lint())  # 12: the limit
        self.edit("| ORD-020-E1 | A refund of 80", "| ORD-020-E1 | A refund of 90")
        self.assertIn("- 🟡 13 examples added or changed: 12 at most in one change, the task splits", self.lint())
        self.commit("the examples")
        self.assertNotIn("examples added or changed", self.lint())  # nothing left uncommitted, and no branch
        self.assertIn("- 🟡 13 examples added or changed", self.lint("--base", "HEAD~1"))

    def test_on_a_branch_the_change_is_measured_from_where_it_left_main(self):
        git(self.repo, "checkout", "-q", "-b", "feat/x")
        rows = "".join(f"| ORD-010-E{number} | Situation {number} | Result {number} |\n" for number in range(2, 15))
        self.edit("| ORD-020-E1 |", rows + "| ORD-020-E1 |")
        self.commit("thirteen examples")
        self.assertIn("- 🟡 13 examples added or changed", self.lint())

    def test_the_added_or_changed_rules_with_no_example_are_listed_to_judge(self):
        self.edit("## Examples", "**ORD-030 — Returns (backend)**\n\nA parcel comes back within 30 days.\n\n## Examples")
        self.edit("until it ships", "until it is packed")
        self.assertEqual(self.lint(), "No finding.\n\nTo judge: added or changed rules with no example: ORD-030.\n")
        self.commit("the rules")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_rule_rewrapped_is_no_change(self):
        self.edit("| ORD-010-E1 | An order placed, not packed | Cancelled; its lines go back to stock |\n", "")
        self.commit("no example for ORD-010")
        self.edit("A customer cancels an order until it ships.", "A customer cancels an order\nuntil it ships.")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_heading_or_a_rule_inside_a_code_fence_is_none(self):
        self.edit("- by the same means as the payment.", "```text\n## Examples\n**ORD-999 — not a rule**\n| ORD-777-E1 | no | no |\n```")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_an_example_is_known_by_its_id_whatever_its_section_is_called(self):
        self.edit("## Examples", "## Cas d'usage")
        self.edit("| ORD-020-E1 |", "| ORD-030-E1 | A parcel comes back | Put back in stock |\n| ORD-020-E1 |")
        self.assertIn("- 🔴 ORD-030-E1 — no rule ORD-030 in this spec", self.lint())

    def test_a_table_row_whose_first_cell_is_an_id_is_a_rule(self):
        self.edit("## Examples", "| ID | From | To |\n| --- | --- | --- |\n| ORD-200 | draft | placed |\n| ORD-21 | placed | shipped |\n\n## Examples")
        self.edit("| ORD-020-E1 |", "| ORD-200-E1 | A draft the customer confirms | Placed |\n| ORD-020-E1 |")
        self.assertEqual(self.lint(), "A — Structure\n- 🔴 ORD-21 — its ID is not in the pattern `[A-Z]{3}-\\d{3}`\n\n"
                                      "To judge: added or changed rules with no example: ORD-21.\n")

    def test_what_cannot_be_read_is_exit_code_2(self):
        for args, why in ((("lint", "docs/spec/none.md"), "is not a file"),
                          (("lint", "docs/spec/orders.md", "--base", "nowhere"), "--base nowhere is not a commit here"),
                          (("lint", "docs/spec/orders.md", "--base=--output=x"), "--base --output=x is not a commit here"),
                          (("lint", "docs/spec/orders.md", "--id", "["), "--id is not a regular expression")):
            result = self.run_script(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertIn(why, result.stderr)
        self.assertEqual(self.run_script("lint").returncode, 2)
        self.assertEqual(self.run_script().returncode, 2)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_a_spec_outside_git_is_linted_with_nothing_before_it(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        spec = Path(folder.name) / "orders.md"
        spec.write_text(SPEC, encoding="utf-8")
        spec.with_name("README.md").write_text(README, encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT), "lint", str(spec)], cwd=folder.name, capture_output=True, text=True,
                                env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": folder.name})
        self.assertEqual((result.returncode, result.stdout), (0, "No finding.\n"), result.stderr)


class Tests(Check):
    def named(self, *args):
        return self.out("tests", "docs/spec/orders.md", *args)

    def test_each_rule_and_example_shows_the_places_that_name_it_or_that_none_does(self):
        self.write("src-tauri/src/orders/tests.rs", "#[test]\nfn ord_010_cancels_until_it_ships() {}\n\n#[test]\nfn ord_010_e1_placed_not_packed() {}\n")
        self.write("e2e/orders.test.ts", "test('ORD-020 a refund is paid within 14 days', async () => {})\n")
        self.assertEqual(self.named(),
                         "ORD-010     src-tauri/src/orders/tests.rs:2\n"
                         "ORD-020     e2e/orders.test.ts:1\n"
                         "ORD-010-E1  src-tauri/src/orders/tests.rs:5\n"
                         "ORD-020-E1  ❌ no file names it\n\n"
                         "Named: 3/4. A place is to read: only a test that exercises the behaviour counts.\n")

    def test_a_rule_is_not_named_by_its_example_nor_by_a_longer_id(self):
        self.write("tests/a.rs", "fn ord_010_e1() {}\nfn ord_0100() {}\nfn word_010() {}\nfn ORD010() {}\n")
        out = self.named("ORD-010", "ORD-010-E1")
        self.assertIn("ORD-010     tests/a.rs:4\n", out)
        self.assertIn("ORD-010-E1  tests/a.rs:1\n", out)

    def test_markdown_and_the_spec_s_folder_name_nothing(self):
        self.write("CHANGELOG.md", "ORD-010 shipped\n")
        self.write("docs/spec/fixtures/orders.json", '{"rule": "ORD-010"}\n')
        self.write("docs/contracts/orders.md", "ORD-010\n")
        self.assertIn("ORD-010     ❌ no file names it", self.named())

    def test_a_file_git_ignores_names_nothing_and_a_file_not_added_yet_does(self):
        self.write(".gitignore", "target/\n")
        self.write("target/debug/a.rs", "fn ord_010() {}\n")
        self.assertIn("ORD-010     ❌ no file names it", self.named())
        self.write("src/new.test.ts", "it('ORD-010 cancels')\n")
        self.assertIn("ORD-010     src/new.test.ts:1", self.named())

    def test_a_spec_in_a_repository_of_its_own_is_checked_against_the_project(self):
        """The spec folder is a clone the project ignores: the places are the project's."""
        git(self.repo, "rm", "-rq", "docs/spec")
        self.write(".gitignore", "docs/spec/\n")
        self.commit("the spec leaves")
        clone = self.repo / "docs/spec"
        clone.mkdir(parents=True)
        git(clone, "init", "-q", "-b", "main")
        git(clone, "config", "user.email", "t@example.com")
        git(clone, "config", "user.name", "t")
        self.write("docs/spec/orders.md", SPEC)
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", "the spec")
        self.write("e2e/orders.test.ts", "test('ORD-020 a refund is paid within 14 days', async () => {})\n")
        self.assertIn("ORD-020     e2e/orders.test.ts:1\n", self.named())
        self.assertEqual(self.out("lint", "docs/spec/orders.md"), "A — Structure\n- 🔴 ORD — no spec README at docs/spec/README.md: the trigram is registered nowhere\n")

    def test_many_places_are_cut_short_and_a_binary_file_is_skipped(self):
        self.write("tests/many.rs", "".join(f"fn ord_010_case_{n}() {{}}\n" for n in range(8)))
        (self.repo / "tests/blob.bin").write_bytes(b"\xff\xfeORD-010\x00")
        self.assertIn("ORD-010     tests/many.rs:1, tests/many.rs:2, tests/many.rs:3, tests/many.rs:4, tests/many.rs:5, and 3 more\n", self.named())

    def test_a_spec_with_no_rule_says_so_and_what_cannot_be_read_is_exit_code_2(self):
        self.write("docs/spec/empty.md", "# Empty\n")
        self.assertEqual(self.out("tests", "docs/spec/empty.md"), "No rule and no example in this spec.\n")
        result = self.run_script("tests", "docs/spec/none.md")
        self.assertEqual(result.returncode, 2)
        self.assertIn("is not a file", result.stderr)


if __name__ == "__main__":
    unittest.main()

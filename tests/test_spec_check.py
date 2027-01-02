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

## Scenarios

| ID | Scenario | What the owner sees | Rules |
| --- | --- | --- | --- |
| ORD-S1 | **A customer cancels in time**<br><br>1. The customer places an order.<br>2. The customer cancels it before it is packed. | The **order** reads `Cancelled`.<br>The **refund** is paid within 14 days. | ORD-010, ORD-020 |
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

    def scenario(self, ident, rules, steps="1. The customer opens the order.", title="**An order**<br><br>"):
        return f"| {ident} | {title}{steps} | The **order** reads `Open`. | {rules} |\n"

    def add(self, *rows):
        self.edit("| ORD-S1 |", "".join(rows) + "| ORD-S1 |")

    def test_a_rule_has_a_title_a_text_and_a_scope(self):
        for title, said in (("**ORD-020 — Refund**", "🔴 ORD-020 — its title ends with no scope the README allows: `(frontend)`, `(backend)`, `(frontend + backend)`"),
                            ("**ORD-020 — Refund (server)**", "🔴 ORD-020 — its title ends with no scope"),
                            ("**ORD-020 — Refund (backend + frontend)**", None), ("**ORD-020 (R2) — Refund (backend)**", None),
                            ("**ORD-020** — removed: no refund", None), ("**ORD-020 — Removed**", None), ("**ORD-020** — removed (#12)", None), ("**ORD-020** — removed in #12, no refund", None), ("**ORD-020** — removed by ADR-003", None),
                            ("**ORD-020 — Deleted-order retention**", "🔴 ORD-020 — its title ends with no scope"),
                            ("**ORD-020 — Deleted orders stay listed**", "🔴 ORD-020 — its title ends with no scope"), ("**ORD-020: Refund (backend)**", "🟡 ORD-020 — its bold title is not `ORD-020 — Title`")):
            with self.subTest(title):
                self.write("docs/spec/orders.md", SPEC.replace("**ORD-020 — Refund (backend)**", title))
                out = self.run_script("lint", "docs/spec/orders.md").stdout
                (self.assertIn(said, out) if said else self.assertNotIn("ORD-020 — ", out))
        for row, missing in (("| ORD-030 | backend | An order has a number. |", False), ("| ORD-030 | **Number (frontend)** | It has one. |", False),
                             ("| ORD-030 | An order has a number. |", True), ("| ORD-030 | server | An order has a number. |", True), ("| ORD-030 | removed | |", False), ("| ORD-030 | A deleted order stays listed. |", True), ("| ORD-030 | Deleted orders stay listed. |", True)):
            with self.subTest(row):
                self.write("docs/spec/orders.md", SPEC.replace("## Scenarios", f"| ID | A | B |\n| --- | --- | --- |\n{row}\n\n## Scenarios"))
                self.assertEqual("🔴 ORD-030 — no cell of its row holds a scope" in self.run_script("lint", "docs/spec/orders.md").stdout, missing)
                self.assertNotIn("holds a scope", self.run_script("lint", "docs/spec/orders.md", "--scopes", "").stdout)
        self.write("docs/spec/orders.md", SPEC.replace(" (backend)**", "**"))
        self.assertIn("B — Rule quality", self.run_script("lint", "docs/spec/orders.md").stdout)
        self.assertNotIn("no scope", self.run_script("lint", "docs/spec/orders.md", "--scopes", "").stdout)
        self.write("docs/spec/orders.md", SPEC.replace("A customer cancels an order until it ships.\n", ""))
        self.assertIn("🟡 ORD-010 — nothing after its title says what must be true", self.run_script("lint", "docs/spec/orders.md").stdout)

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
        self.edit("ORD-010, ORD-020 |", "ORD-010, ORD-20 |")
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
        self.add(self.scenario("ORD-S2", "ORD-030"))
        self.commit("two old faults")
        self.assertIn("ORD-S2", self.lint())  # the spec as it stands: every finding
        self.edit("## Context", "## Background")
        self.assertEqual(self.lint(), "A — Structure\n- 🔴 the section `Context` is missing\n")
        self.assertEqual(self.lint("--all"), "A — Structure\n- 🔴 the section `Context` is missing\n"
                                             "- 🟡 ORD — the trigram is missing from the title\n"
                                             "H — Scenarios\n- 🔴 ORD-S2 — names ORD-030, a rule of no spec of the folder\n")

    def test_should_and_may_are_left_to_the_reviewer(self):
        """Most rules that hold "may" state what is allowed: a script cannot tell."""
        self.edit("A customer cancels an order", "A customer may cancel an order, and should;")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_scenario_naming_a_rule_of_no_spec_is_critical_and_a_rule_of_another_spec_counts(self):
        self.add(self.scenario("ORD-S2", "ORD-020, INV-010"))
        self.assertIn("H — Scenarios\n- 🔴 ORD-S2 — names INV-010, a rule of no spec of the folder\n", self.lint())
        self.write("docs/spec/core/invoices.md", "# Invoices (INV)\n\n**INV-010 — Due date**\n\nAn invoice is due in 30 days.\n")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_scenario_whose_last_cell_holds_text_and_no_rule_is_critical(self):
        self.add(self.scenario("ORD-S2", "none"))
        refused = "- 🔴 ORD-S2 — its last cell holds no rule: the IDs of the rules it shows, or nothing when it says everything itself"
        self.assertIn(refused, self.lint())
        self.edit(self.scenario("ORD-S2", "none"), self.scenario("ORD-S2", "none").rsplit("|", 2)[0] + "|\n")  # the row without its Rules cell
        self.assertIn(refused, self.lint())
        self.edit(" | The **order** reads `Open`. |\n| ORD-S1 |", " ||\n| ORD-S1 |")  # nor what the owner sees
        self.assertIn(refused, self.lint())

    def test_a_scenario_that_says_everything_has_an_empty_rules_cell(self):
        self.add(self.scenario("ORD-S2", ""))
        self.assertEqual(self.lint(), "No finding.\n")
        self.edit(self.scenario("ORD-S2", ""), self.scenario("ORD-S2", "").rstrip().removesuffix("|").rstrip() + "|\n")  # written `||`
        self.assertIn("The **order** reads `Open`. ||\n", (self.repo / "docs/spec/orders.md").read_text(encoding="utf-8"))
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_scenario_with_no_title_is_a_warning(self):
        self.add(self.scenario("ORD-S2", "ORD-010", title=""), self.scenario("ORD-S3", "ORD-010", title="**A title**<br/><br/>"))
        self.assertEqual(self.lint(), "H — Scenarios\n- 🟡 ORD-S2 — no title: its first cell starts with it in bold, "
                                      "then a blank line (`**A title**<br><br>`)\n")

    def test_a_line_of_more_than_one_sentence_is_a_warning_however_long_one_sentence_is(self):
        self.edit("1. The customer places an order.", "1. The customer places the order of 12/01/2026 (2.5 kg, i.e. one parcel).")
        self.assertEqual(self.lint(), "No finding.\n")
        self.edit("one parcel).", "one parcel). Then the customer leaves.")
        self.assertIn("- 🟡 ORD-S1 — a line of 2 sentences: one sentence a line, a step each (`<br>` between two)", self.lint())

    def test_a_line_of_more_than_20_words_is_a_warning_what_it_quotes_aside(self):
        self.edit("The **order** reads `Cancelled`.", "The **order** reads `Cancelled by the customer before it was packed, the lines "
                  "going back to stock at once`.")
        self.assertEqual(self.lint(), "No finding.\n")
        self.edit("1. The customer places an order.", "1. The customer places an order of three books, two pens and a lamp, "
                  "paid by card on the morning of a Monday.")
        self.assertIn("- 🟡 ORD-S1 — a line of 22 words: 20 at most, short sentences", self.lint())

    def test_a_step_s_number_and_breaks_part_the_lines(self):
        self.edit("2. The customer cancels it before it is packed.", "2. The customer cancels it.<BR/>3) The customer confirms.")
        self.assertEqual(self.lint(), "No finding.\n")
        self.edit("2. The customer cancels it.", "2. The customer cancels it. The page reloads.")
        self.assertIn("- 🟡 ORD-S1 — a line of 2 sentences", self.lint())

    def test_what_a_cell_quotes_may_hold_several_sentences(self):
        self.edit("The **order** reads `Cancelled`.", "The **button** shows `Too late. Call us.` under it; nothing is cancelled.")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_text_of_the_screen_in_quotation_marks_is_a_warning_and_one_in_code_is_not(self):
        quoted = "- 🟡 ORD-S1 — a text in quotation marks: a text of the screen is in code (`Too late to cancel.`), with no quotation marks"
        for text in ('The **order** reads "Cancelled".', "The **order** reads « Annulée ».", "The **order** reads “Cancelled”."):
            self.write("docs/spec/orders.md", SPEC.replace("The **order** reads `Cancelled`.", text))
            self.assertIn(quoted, self.lint(), text)
        self.write("docs/spec/orders.md", SPEC.replace("`Cancelled`", '`"Cancelled" by the customer`'))   # a mark inside code is the screen's
        self.assertEqual(self.lint(), "No finding.\n")
        self.write("docs/spec/orders.md", SPEC.replace("2. The customer cancels it before", '2. The customer clicks "Cancel" before'))   # a step too
        self.assertIn(quoted, self.lint())

    def test_what_the_owner_sees_names_no_step(self):
        self.edit("The **order** reads `Cancelled`.", "After step 2 the **order** reads `Cancelled`.")
        self.assertIn("- 🟡 ORD-S1 — what the owner sees names a step: it holds what is seen once the last step is done; "
                      "what is seen on the way is a line `Note: …` under its step, and two results to judge are two scenarios", self.lint())
        self.write("docs/spec/orders.md", SPEC.replace("2. The customer cancels it before it is packed.",
                                                       "2. The customer cancels it.<br>Note: the order of step 1 reads `Cancelled`."))
        self.assertEqual(self.lint(), "No finding.\n")   # a note under its step, in the scenario's cell

    def test_each_line_of_what_the_owner_sees_has_one_object_in_bold_except_a_text_of_the_screen(self):
        none = ("- 🟡 ORD-S1 — a line of what the owner sees with no object in bold: the object to look at, a glossary word "
                "(`The **payment** is still 412.30.`); a line that is only a text of the screen has none")
        self.edit("The **refund** is paid within 14 days.", "The refund is paid within 14 days.")
        self.assertEqual(self.lint(), f"H — Scenarios\n{none}\n")
        self.write("docs/spec/orders.md", SPEC.replace("The **refund** is paid within 14 days.", "The **refund** of the **order** is paid."))
        self.assertEqual(self.lint(), "H — Scenarios\n- 🟡 ORD-S1 — a line of what the owner sees with several objects in bold: one object per line\n")
        for only_texts in ("`Too late to cancel.`", "`Too late to cancel`.", "`Orders`: 0, `2 skipped`."):
            self.write("docs/spec/orders.md", SPEC.replace("The **refund** is paid within 14 days.", only_texts))
            self.assertEqual(self.lint(), "No finding.\n", only_texts)
        self.write("docs/spec/orders.md", SPEC.replace("The **refund** is paid within 14 days.", "`Too late to cancel.` under the button."))
        self.assertEqual(self.lint(), f"H — Scenarios\n{none}\n")

    def test_a_rule_s_id_may_end_in_a_letter(self):
        self.edit("**ORD-020 — Refund (backend)**", "**ORD-020A — Refund (backend)**")
        self.edit("ORD-010, ORD-020 |", "ORD-010, ORD-020A |")
        self.assertEqual(self.lint("--id", r"[A-Z]{3}-\d{3}[A-Z]?"), "No finding.\n")
        self.edit("ORD-010, ORD-020A |", "ORD-010, ORD-020B |")
        self.assertIn("- 🔴 ORD-S1 — names ORD-020B, a rule of no spec of the folder", self.lint("--id", r"[A-Z]{3}-\d{3}[A-Z]?"))

    def test_a_former_example_s_row_is_neither_a_rule_nor_a_scenario(self):
        self.edit("## Scenarios", "## Examples\n\n| ID | Use case | Result |\n| --- | --- | --- |\n"
                  "| ORD-010-E1 | An order placed | Cancelled |\n\n## Scenarios")
        self.assertEqual(self.lint(), "No finding.\n")

    SPLIT = ("Propose to the owner a split of the task by behaviour, each part keeping its refusals and its losses of data. "
             "Not a finding: none is merged or dropped to fit.\n")

    def count(self, *args):
        return self.out("scenarios", "docs/spec/orders.md", *args)

    def test_the_lint_counts_no_scenario(self):
        self.add(*(self.scenario(f"ORD-S{number}", "ORD-010") for number in range(2, 12)))
        self.assertEqual(self.lint(), "No finding.\n")

    def test_the_scenarios_of_a_change_are_counted_and_a_split_proposed_with_no_number_to_reach(self):
        self.assertEqual(self.count(), "No scenario added or changed.\n")
        self.add(*(self.scenario(f"ORD-S{number}", "ORD-010") for number in range(2, 5)))
        self.assertEqual(self.count(), "3 scenarios added or changed, in 1 spec: orders.md 3.\n")
        self.edit("1. The customer places an order.", "1. The customer places two orders.")   # one changed
        self.assertEqual(self.count(), "4 scenarios added or changed, in 1 spec: orders.md 4.\n")
        self.add(self.scenario("ORD-S5", "ORD-010"))
        self.assertEqual(self.count(), "5 scenarios added or changed, in 1 spec: orders.md 5.\n" + self.SPLIT)
        self.assertNotRegex(self.SPLIT, r"\d")   # the line gives the agent no number to stay under
        self.commit("the scenarios")
        self.assertEqual(self.count(), "No scenario added or changed.\n")   # nothing left uncommitted, and no branch
        self.assertIn("5 scenarios added or changed", self.count("--base", "HEAD~1"))

    def test_the_count_is_over_every_spec_of_the_change_not_each_file(self):
        self.write("docs/spec/invoices.md", "# Invoices (INV)\n\n## Scenarios\n\n| ID | Scenario | What the owner sees | Rules |\n| --- | --- | --- | --- |\n"
                   + "".join(f"| INV-S{number} | **An invoice**<br><br>1. Ana sends it. | The **invoice** reads `Sent`. | |\n" for number in range(1, 4)))
        self.write("docs/spec/core.md", "# Core (COR)\n\nNo scenario here.\n")
        self.add(self.scenario("ORD-S2", "ORD-010"), self.scenario("ORD-S3", "ORD-010"))
        self.assertEqual(self.out("scenarios", "docs/spec/orders.md", "docs/spec/invoices.md", "docs/spec/core.md"),
                         "5 scenarios added or changed, in 2 specs: orders.md 2, invoices.md 3.\n" + self.SPLIT)
        self.assertEqual(self.out("scenarios", "docs/spec/orders.md"), "2 scenarios added or changed, in 1 spec: orders.md 2.\n")
        self.assertEqual(self.run_script("scenarios", "docs/spec/gone.md").returncode, 2)

    def test_on_a_branch_the_change_is_measured_from_where_it_left_main(self):
        git(self.repo, "checkout", "-q", "-b", "feat/x")
        self.add(*(self.scenario(f"ORD-S{number}", "ORD-010") for number in range(2, 8)))
        self.commit("six scenarios")
        self.assertIn("6 scenarios added or changed", self.count())

    def test_the_added_or_changed_rules_no_scenario_names_are_listed_to_judge(self):
        self.edit("## Scenarios", "**ORD-030 — Returns (backend)**\n\nA parcel comes back within 30 days.\n\n## Scenarios")
        self.edit("until it ships", "until it is packed")
        self.assertEqual(self.lint(), "No finding.\n\nTo judge: added or changed rules no scenario names: ORD-030.\n")
        self.write("docs/spec/views/orders-view.md", "# Orders view (ORV)\n\n**ORV-010 — The list**\n\nIt lists the orders.\n\n"
                   + self.scenario("ORV-S1", "ORV-010, ORD-030"))
        self.assertEqual(self.lint(), "No finding.\n")  # a view's scenario names it
        (self.repo / "docs/spec/views/orders-view.md").unlink()
        self.commit("the rules")
        self.assertEqual(self.lint(), "No finding.\n")

    CITING = ("- by the same means as the payment.\n\n**ORD-030 — Notice (backend)**\n\nThe notice of ORD-010 says the order ships.\n\n"
              "**ORD-040 — Archive (backend)**\n\nAn order is archived after ORD-0100 days, as ORD-010-E1 showed.")
    VIEW = "# Orders view (ORV)\n\n**ORV-010 — The list**\n\nIt lists the orders ORD-010 lets a customer cancel.\n"

    def test_a_rule_left_alone_that_cites_a_changed_rule_is_listed_to_read(self):
        """It may still say what the changed rule said before (#385)."""
        self.edit("- by the same means as the payment.", self.CITING)
        self.write("docs/spec/views/orders-view.md", self.VIEW)
        self.commit("rules that cite ORD-010")
        self.assertEqual(self.lint(), "No finding.\n")  # no rule changed: none to read
        self.edit("until it ships", "until it is packed")
        self.assertEqual(self.lint(), "No finding.\n\nTo read: rules the change leaves alone, each citing a rule it changes: "
                                      "ORD-030 (ORD-010), ORV-010 of views/orders-view.md (ORD-010).\n")
        self.commit("the change, on the branch's base")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_citing_rule_the_change_rewrites_is_read_already_and_a_removed_rule_counts(self):
        self.edit("- by the same means as the payment.", self.CITING)
        self.write("docs/spec/views/orders-view.md", self.VIEW)
        self.commit("rules that cite ORD-010")
        self.edit("until it ships", "until it is packed")
        self.edit("says the order ships", "says the order is packed")
        self.edit("It lists the orders", "It lists the packed orders", path="docs/spec/views/orders-view.md")
        self.assertNotIn("To read", self.lint())
        git(self.repo, "checkout", "-q", "--", ".")
        self.edit("**ORD-010 — Cancelling (backend)**\n\nA customer cancels an order until it ships.\n\n", "")
        self.assertIn("\nTo read: rules the change leaves alone, each citing a rule it changes: "
                      "ORD-030 (ORD-010), ORV-010 of views/orders-view.md (ORD-010).\n", self.lint())

    def test_a_spec_in_a_subfolder_is_read_against_the_whole_folder_with_its_readme(self):
        """Without `--readme` only the subfolder is searched: the skill gives it."""
        self.edit("- by the same means as the payment.", "- by the same means as the payment.\n\n**ORD-030 — Notice (backend)**\n\nThe notice follows ORV-010.")
        self.write("docs/spec/views/orders-view.md", self.VIEW)
        self.commit("a core rule cites a view's rule")
        self.edit("It lists the orders", "It lists the packed orders", path="docs/spec/views/orders-view.md")
        to_read = "To read: rules the change leaves alone, each citing a rule it changes: ORD-030 of orders.md (ORV-010).\n"
        self.assertTrue(self.out("lint", "docs/spec/views/orders-view.md", "--readme", "docs/spec/README.md").endswith(to_read))
        self.assertNotIn("To read", self.out("lint", "docs/spec/views/orders-view.md"))

    def test_another_spec_is_measured_from_the_commit_the_linted_one_is(self):
        """A citing rule another spec got earlier in the task, committed on the branch, is
        left alone by a correction made after it: measured from where the branch left
        `main`, it would count as written by the change."""
        git(self.repo, "checkout", "-q", "-b", "feat/x")
        self.write("docs/spec/views/orders-view.md", self.VIEW)
        self.commit("the view's rule, on the branch")
        self.edit("until it ships", "until it is packed")
        self.assertEqual(self.lint(), "No finding.\n\nTo read: rules the change leaves alone, each citing a rule it changes: "
                                      "ORV-010 of views/orders-view.md (ORD-010).\n")

    def test_a_rule_rewrapped_is_no_change(self):
        self.edit("ORD-010, ORD-020 |", "ORD-020 |")
        self.commit("no scenario for ORD-010")
        self.edit("A customer cancels an order until it ships.", "A customer cancels an order\nuntil it ships.")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_heading_or_a_rule_inside_a_code_fence_is_none(self):
        self.edit("- by the same means as the payment.", "```text\n## Scenarios\n**ORD-999 — not a rule**\n| ORD-S9 | no | no |\n```")
        self.assertEqual(self.lint(), "No finding.\n")

    def test_a_scenario_is_known_by_its_id_whatever_its_section_is_called(self):
        self.edit("## Scenarios", "## Cas d'usage")
        self.add(self.scenario("ORD-S2", "ORD-030"))
        self.assertIn("- 🔴 ORD-S2 — names ORD-030, a rule of no spec of the folder", self.lint())

    def test_a_table_row_whose_first_cell_is_an_id_is_a_rule(self):
        self.edit("## Scenarios", "| ID | From | To |\n| --- | --- | --- |\n| ORD-200 | draft | placed (backend) |\n| ORD-21 | placed | shipped (backend) |\n\n## Scenarios")
        self.add(self.scenario("ORD-S2", "ORD-200"))
        self.assertEqual(self.lint(), "A — Structure\n- 🔴 ORD-21 — its ID is not in the pattern `[A-Z]{3}-\\d{3}`\n\n"
                                      "To judge: added or changed rules no scenario names: ORD-21.\n")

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

    def test_each_rule_and_scenario_shows_the_places_that_name_it_or_that_none_does(self):
        self.write("src-tauri/src/orders/tests.rs", "#[test]\nfn ord_010_cancels_until_it_ships() {}\n")
        self.write("e2e/orders.test.ts", "test('ORD-020 a refund is paid within 14 days', async () => {})\n"
                   "test('ORD-S1 a customer cancels in time', async () => {})\n")
        self.assertEqual(self.named(),
                         "ORD-010  src-tauri/src/orders/tests.rs:2\n"
                         "ORD-020  e2e/orders.test.ts:1\n"
                         "ORD-S1   e2e/orders.test.ts:2\n\n"
                         "Named: 3/3. A place is to read: only a test that exercises the behaviour counts.\n")

    def test_a_rule_is_not_named_by_a_former_example_nor_by_a_longer_id(self):
        self.write("tests/a.rs", "fn ord_010_e1() {}\nfn ord_0100() {}\nfn word_010() {}\nfn ORD010() {}\n")
        out = self.named("ORD-010", "ORD-010-E1")
        self.assertIn("ORD-010     tests/a.rs:4\n", out)
        self.assertIn("ORD-010-E1  tests/a.rs:1\n", out)

    def test_markdown_and_the_spec_s_folder_name_nothing(self):
        self.write("CHANGELOG.md", "ORD-010 shipped\n")
        self.write("docs/spec/fixtures/orders.json", '{"rule": "ORD-010"}\n')
        self.write("docs/notes/orders.md", "ORD-010\n")
        self.assertIn("ORD-010  ❌ no file names it", self.named())

    def test_a_file_git_ignores_names_nothing_and_a_file_not_added_yet_does(self):
        self.write(".gitignore", "target/\n")
        self.write("target/debug/a.rs", "fn ord_010() {}\n")
        self.assertIn("ORD-010  ❌ no file names it", self.named())
        self.write("src/new.test.ts", "it('ORD-010 cancels')\n")
        self.assertIn("ORD-010  src/new.test.ts:1", self.named())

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
        self.assertIn("ORD-020  e2e/orders.test.ts:1\n", self.named())
        self.assertEqual(self.out("lint", "docs/spec/orders.md"), "A — Structure\n- 🔴 ORD — no spec README at docs/spec/README.md: the trigram is registered nowhere\n")

    def test_many_places_are_cut_short_and_a_binary_file_is_skipped(self):
        self.write("tests/many.rs", "".join(f"fn ord_010_case_{n}() {{}}\n" for n in range(8)))
        (self.repo / "tests/blob.bin").write_bytes(b"\xff\xfeORD-010\x00")
        self.assertIn("ORD-010  tests/many.rs:1, tests/many.rs:2, tests/many.rs:3, tests/many.rs:4, tests/many.rs:5, and 3 more\n", self.named())

    def test_a_spec_with_no_rule_says_so_and_what_cannot_be_read_is_exit_code_2(self):
        self.write("docs/spec/empty.md", "# Empty\n")
        self.assertEqual(self.out("tests", "docs/spec/empty.md"), "No rule and no scenario in this spec.\n")
        result = self.run_script("tests", "docs/spec/none.md")
        self.assertEqual(result.returncode, 2)
        self.assertIn("is not a file", result.stderr)


if __name__ == "__main__":
    unittest.main()

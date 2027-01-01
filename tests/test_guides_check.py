"""Tests for app's guides-check.py — what a guide names that does not exist — run on throwaway
repositories, with no remote."""

import unittest
from pathlib import Path

from test_infra_check import Checked

APP = Path(__file__).resolve().parents[1] / "plugins/app"
GUIDE = "docs/workflow.md"


class GuidesCheck(Checked, unittest.TestCase):
    script = APP / "scripts/guides-check.py"

    def start(self):
        self.write(GUIDE, "Read `docs/rules.md`, then run `just check`.\n")
        self.write("docs/rules.md", "# Rules\n")
        self.write("justfile", "alias c := check\nname := \"a\"\n\ncheck *args:\n    cargo test\n\n@lint: check\n    cargo clippy\n")
        self.write(".gitignore", "docs/out/\n")

    def check(self, text, *args):
        self.write(GUIDE, text)
        result = self.run_script(*args, GUIDE)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_what_does_not_exist_is_printed(self):
        text = ("Read `docs/gone.md:12` and `docs/old/`.\nSee [the rules](rules.md#one), [this](gone.md) and [that](../README.txt).\n"
                "Run `just lint`, `just c`, `just build --all`.\n\n```\njust ship\n```\n")
        self.assertEqual(self.check(text), [
            f"{GUIDE}:1: `docs/gone.md` does not exist", f"{GUIDE}:1: `docs/old/` does not exist", f"{GUIDE}:2: `docs/gone.md` does not exist",
            f"{GUIDE}:2: `README.txt` does not exist", f"{GUIDE}:3: the recipe `build` does not exist", f"{GUIDE}:6: the recipe `ship` does not exist"])

    def test_what_is_no_path_of_the_project_is_left(self):
        self.assertEqual(self.check("`docs/{name}.md`, `docs/NNN-a.md`, `docs/*.md`, `docs/out/page.html`, `docs/out`, `a/b`, `and/or`, "
                                    "[a](https://example.com/a.md), [b](#part), [c](../../other/a.md), it is just fine.\n"), ["No finding."])

    def test_what_the_base_names_already_is_left(self):
        self.on_main(GUIDE, "Read `docs/gone.md`.\n")
        self.assertEqual(self.check("Now, read `docs/gone.md`, and `docs/lost.md`.\n"), [f"{GUIDE}:1: `docs/lost.md` does not exist"])

    def test_recipes_are_left_when_they_cannot_all_be_known(self):
        self.write("justfile", "import 'more.just'\n\ncheck:\n    cargo test\n")
        self.assertEqual(self.check("Run `just ship`.\n"), ["No finding."])

    def test_a_deleted_guide_is_skipped_and_no_base_stops_it(self):
        (self.repo / GUIDE).unlink()
        self.assertEqual(self.run_script(GUIDE).stdout, "No finding.\n")
        self.assertEqual(self.run_script("--base", "nowhere", GUIDE).returncode, 2)

    def test_the_lane_runs_it(self):
        self.assertIn("scripts/guides-check.py {guides}", (APP / "agents/reviewer-guides.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

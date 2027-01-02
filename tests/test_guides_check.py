"""Tests for app's guides-check.py — what a guide names that does not exist — run on throwaway
repositories, with no remote."""

import os
import subprocess
import sys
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
        self.write("justfile", "alias c := check\nname := \"a\"\n\ncheck *args:\n    cargo test\n\n@lint: check\n    cargo clippy\n\ntest filter=\":all\" *rest='':\n    cargo test\n")
        self.write(".gitignore", "docs/out/\n")

    def run_script(self, *args, ci="false"):
        return subprocess.run([sys.executable, str(self.script), *args], cwd=self.repo, capture_output=True, text=True, env={**os.environ, "GITHUB_ACTIONS": ci})

    def check(self, text, *args):
        self.write(GUIDE, text)
        result = self.run_script(*args, GUIDE)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_what_does_not_exist_is_printed(self):
        text = ("Read `docs/gone.md:12` and `docs/old/`.\nSee [the rules](rules.md#one), [this](gone.md) and [that](../README.txt).\n"
                "Run `just lint`, `just test`, `just c`, `just build --all`.\n\n```\njust ship\n```\n")
        self.assertEqual(self.check(text), [
            f"{GUIDE}:1: `docs/gone.md` does not exist", f"{GUIDE}:1: `docs/old/` does not exist", f"{GUIDE}:2: `docs/gone.md` does not exist",
            f"{GUIDE}:2: `README.txt` does not exist", f"{GUIDE}:3: the recipe `build` does not exist", f"{GUIDE}:6: the recipe `ship` does not exist"])

    def test_what_is_no_path_of_the_project_is_left(self):
        self.assertEqual(self.check("`docs/{name}.md`, `docs/NNN-a.md`, `docs/*.md`, `docs/out/page.html`, `docs/out`, `a/b`, `and/or`, "
                                    "[a](https://example.com/a.md), [b](#part), [c](../../other/a.md), [d](..), [e](../..), it is\njust the owner who says.\n"), ["No finding."])

    def test_what_the_base_names_already_is_left(self):
        self.on_main(GUIDE, "Read `docs/gone.md`.\n")
        self.assertEqual(self.check("Now, read `docs/gone.md`, and `docs/lost.md`.\n"), [f"{GUIDE}:1: `docs/lost.md` does not exist"])

    def test_a_link_that_a_move_breaks_is_the_change_s(self):
        self.on_main(GUIDE, "See [the rules](rules.md).\n" + "A line of the workflow.\n" * 9)
        (self.repo / "docs/sub").mkdir()
        (self.repo / GUIDE).rename(self.repo / "docs/sub/workflow.md")
        self.commit("move it")
        self.assertEqual(self.run_script("docs/sub/workflow.md").stdout, "docs/sub/workflow.md:1: `docs/sub/rules.md` does not exist\n")

    def test_recipes_are_left_when_they_cannot_all_be_known(self):
        self.write("justfile", "import 'more.just'\n\ncheck:\n    cargo test\n")
        self.assertEqual(self.check("Run `just ship`.\n"), ["No finding.", "", "Not checked, with no `justfile` or one that imports another:", f"{GUIDE}:1: `just ship`"])

    def test_in_ci_the_branch_s_commit_is_read_and_not_the_base_s_copy_on_disk(self):
        self.write(GUIDE, "Read `docs/gone.md` and `docs/new.md`.\n")
        self.write("docs/new.md", "x\n")
        self.commit("the branch")
        self.write(GUIDE, "Read `docs/rules.md`.\n")
        (self.repo / "docs/new.md").unlink()
        self.assertEqual(self.run_script(GUIDE, ci="true").stdout, f"{GUIDE}:1: `docs/gone.md` does not exist\n")
        self.assertEqual(self.run_script(GUIDE).stdout, "No finding.\n")

    def test_a_deleted_guide_is_skipped_and_no_base_stops_it(self):
        (self.repo / GUIDE).unlink()
        self.assertEqual(self.run_script(GUIDE).stdout, "No finding.\n")
        self.assertEqual(self.run_script("--base", "nowhere", GUIDE).returncode, 2)

    def test_the_lane_runs_it(self):
        self.assertIn("scripts/guides-check.py {guides}", (APP / "agents/reviewer-guides.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

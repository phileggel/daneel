"""Tests for app's size-check.py — the size ceiling of the common rules — and for the action
that runs it, run with `python3 -m unittest discover -s tests`. Each test works in a
temporary git checkout of an invented project; the action's step is read as text and run
with bash, and no test runs a workflow."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "plugins/app"
SCRIPT = APP / "scripts/size-check.py"
ACTION = APP / "actions/size-check/action.yml"
SERVICE = "src-tauri/src/context/order/application/service.rs"
LIST = "src/features/order/order_list/OrderList.tsx"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def of(count: int) -> str:
    """A file of that many lines."""
    return "".join(f"// line {number}\n" for number in range(1, count + 1))


class SizeCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.write("README.md", "an invented project\n")
        self.write(SERVICE, of(900))   # over its ceiling since before the rule
        self.write(LIST, of(120))
        self.commit("start")
        git(self.repo, "checkout", "-q", "-b", "feat/1-orders")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def settings(self, **own):
        self.write(".claude/daneel.json", json.dumps({"size-check": own}))

    def run_script(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True)

    def assert_passes(self, *args):
        result = self.run_script(*args)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        return result.stdout

    def assert_fails(self, *lines):
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[:-1], list(lines))
        return result.stdout

    # ------------------------------------------------------------ what passes

    def test_a_branch_that_leaves_the_files_as_they_are_passes(self):
        self.assertEqual(
            self.assert_passes(),
            "size-check: no failure. 2 production files, 1 over their ceiling and no longer than on the base.\n")

    def test_a_file_over_its_ceiling_may_stay_or_shrink(self):
        self.write(SERVICE, of(899))
        self.commit("shrink")
        self.assert_passes()

    def test_a_file_exactly_at_its_ceiling_passes(self):
        self.write("src-tauri/src/context/order/domain/order.rs", of(600))
        self.write("src/features/order/shared/presenter.ts", of(300))
        self.commit("at the ceiling")
        self.assertIn("4 production files, 1 over", self.assert_passes())

    def test_test_files_and_generated_files_have_no_ceiling(self):
        self.write("src-tauri/src/context/order/domain/order_tests.rs", of(5000))
        self.write("src/features/order/order_list/OrderList.test.tsx", of(5000))
        self.write("src/features/order/order_list/useOrderList.test.ts", of(5000))
        self.write("src/bindings.ts", of(5000))
        self.write("src-tauri/tests/order_flow.rs", of(5000))
        self.write("e2e/order.e2e.ts", of(5000))
        self.write("src/locales/en.json", of(5000))
        self.commit("tests and generated")
        self.assertIn("2 production files", self.assert_passes())

    def test_the_last_line_counts_without_its_newline(self):
        self.write("src/features/order/shared/presenter.ts", of(300).rstrip("\n"))
        self.commit("no final newline")
        self.assert_passes()
        self.write("src/features/order/shared/presenter.ts", of(300) + "// one more")
        self.assert_fails("src/features/order/shared/presenter.ts: 301 lines, ceiling 300 (FE-27): split it before adding to it (FE-28)")

    # ------------------------------------------------------------- what fails

    def test_a_file_over_its_ceiling_that_grows_fails(self):
        self.write(SERVICE, of(901))
        self.commit("one more line")
        out = self.assert_fails(
            f"{SERVICE}: 901 lines, 900 on the base, ceiling 600 (BE-36): a file over its ceiling never grows; "
            "split it before adding to it (BE-37, BE-38)")
        self.assertTrue(out.endswith("size-check: 1 of 2 production files fail.\n"))

    def test_a_new_file_over_its_ceiling_fails(self):
        self.write("src-tauri/src/context/order/domain/order.rs", of(601))
        self.write("src/features/order/shared/presenter.ts", of(301))
        self.commit("two new files")
        self.assert_fails(
            "src-tauri/src/context/order/domain/order.rs: 601 lines, ceiling 600 (BE-36): split it before adding to it (BE-37, BE-38)",
            "src/features/order/shared/presenter.ts: 301 lines, ceiling 300 (FE-27): split it before adding to it (FE-28)")

    def test_a_file_that_passes_its_ceiling_fails(self):
        self.write(LIST, of(301))
        self.commit("past the ceiling")
        self.assert_fails(f"{LIST}: 301 lines, ceiling 300 (FE-27): split it before adding to it (FE-28)")

    def test_tests_still_inline_in_a_production_file_count(self):
        self.write("src-tauri/src/context/order/domain/order.rs", of(400) + "#[cfg(test)]\nmod tests {\n" + of(300) + "}\n")
        self.commit("inline tests")
        self.assert_fails(
            "src-tauri/src/context/order/domain/order.rs: 703 lines, ceiling 600 (BE-36): split it before adding to it (BE-37, BE-38)")

    def test_work_not_committed_yet_counts(self):
        self.write(SERVICE, of(950))
        self.write("src/features/order/shared/presenter.ts", of(400))   # untracked
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("950 lines, 900 on the base", result.stdout)
        self.assertIn("presenter.ts: 400 lines, ceiling 300", result.stdout)

    def test_a_file_git_ignores_is_not_read(self):
        self.write(".gitignore", "src/__preview__/\n")
        self.write("src/__preview__/main.tsx", of(5000))
        self.commit("ignore the preview")
        self.assertIn("2 production files", self.assert_passes())

    # -------------------------------------------------------------- the base

    def test_the_limit_is_what_the_branch_left_the_base_at(self):
        """`main` moved on and shrank the file: a branch that did not touch it still passes."""
        git(self.repo, "checkout", "-q", "main")
        self.write(SERVICE, of(700))
        self.commit("shrink on main")
        git(self.repo, "checkout", "-q", "feat/1-orders")
        self.assert_passes()

    def test_the_rest_of_a_file_being_split_passes_when_it_shrinks(self):
        (self.repo / "src-tauri/src/context/order/application/service").mkdir()
        git(self.repo, "mv", SERVICE, "src-tauri/src/context/order/application/service/mod.rs")
        self.write("src-tauri/src/context/order/application/service/mod.rs", of(700))
        self.write("src-tauri/src/context/order/application/queries.rs", of(200))
        self.commit("split")
        self.assert_passes()

    def test_a_moved_file_that_grows_fails(self):
        git(self.repo, "mv", SERVICE, "src-tauri/src/context/order/application/orders.rs")
        self.write("src-tauri/src/context/order/application/orders.rs", of(905))
        self.commit("move and grow")
        self.assert_fails(
            "src-tauri/src/context/order/application/orders.rs: 905 lines, 900 on the base, ceiling 600 (BE-36): "
            "a file over its ceiling never grows; split it before adding to it (BE-37, BE-38)")

    def test_origin_main_is_the_base_before_a_local_main(self):
        git(self.repo, "update-ref", "refs/remotes/origin/main", "main")
        git(self.repo, "checkout", "-q", "main")
        self.write(SERVICE, of(1000))   # a local `main` ahead of the remote's
        self.commit("local only")
        git(self.repo, "checkout", "-q", "feat/1-orders")
        self.write(SERVICE, of(950))
        self.commit("grow")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("950 lines, 900 on the base", result.stdout)

    def test_a_named_base_is_the_one_compared_with(self):
        git(self.repo, "branch", "-m", "main", "trunk")
        self.assert_passes("--base", "trunk")

    def test_no_base_stops_the_check(self):
        git(self.repo, "branch", "-m", "main", "trunk")
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("no base to compare with: origin/main or main is no commit here", result.stderr)
        result = self.run_script("--base", "nowhere")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nowhere is no commit here", result.stderr)

    def test_outside_a_checkout_it_stops(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(SCRIPT)], cwd=folder, capture_output=True, text=True,
                                    env=dict(os.environ, GIT_CEILING_DIRECTORIES=folder))
        self.assertEqual(result.returncode, 2)
        self.assertIn("not in a git checkout", result.stderr)

    # ---------------------------------------------------------- the settings

    def test_the_ceilings_are_the_base_s_settings(self):
        git(self.repo, "checkout", "-q", "main")
        self.settings(rust=1000, frontend=100, generated=["src/gen/*.ts"])
        self.commit("settings")
        git(self.repo, "checkout", "-q", "feat/1-orders")
        git(self.repo, "merge", "-q", "main")
        self.write("src/gen/api.ts", of(5000))
        self.write("src/bindings.ts", of(101))   # no longer named as generated
        self.commit("generated")
        self.assert_fails("src/bindings.ts: 101 lines, ceiling 100 (FE-27): split it before adding to it (FE-28)")

    def test_a_branch_cannot_loosen_its_own_ceiling(self):
        self.settings(rust=5000, frontend=5000, generated=["src/*"])
        self.write(LIST, of(301))
        self.commit("loosen and grow")
        self.assert_fails(f"{LIST}: 301 lines, ceiling 300 (FE-27): split it before adding to it (FE-28)")

    def test_a_setting_it_does_not_know_stops_the_check(self):
        for own, message in (
            ({"python": 400}, "unknown settings under size-check in .claude/daneel.json: python"),
            ({"rust": "600"}, "size-check.rust in .claude/daneel.json is not a number of lines"),
            ({"frontend": 0}, "size-check.frontend in .claude/daneel.json is not a number of lines"),
            ({"generated": "src/bindings.ts"}, "size-check.generated in .claude/daneel.json is not a list of paths"),
        ):
            with self.subTest(own):
                git(self.repo, "checkout", "-q", "main")
                self.settings(**own)
                self.commit("settings")
                git(self.repo, "checkout", "-q", "-B", "feat/1-orders", "main")
                result = self.run_script()
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn(message, result.stderr)

    def test_a_size_check_key_that_is_no_object_stops_the_check(self):
        for own in (None, 600, ["rust"]):
            with self.subTest(own):
                git(self.repo, "checkout", "-q", "main")
                self.write(".claude/daneel.json", json.dumps({"size-check": own}))
                self.commit("settings")
                git(self.repo, "checkout", "-q", "-B", "feat/1-orders", "main")
                result = self.run_script()
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn("size-check in .claude/daneel.json is not a JSON object", result.stderr)

    def test_settings_that_are_no_json_stop_the_check(self):
        self.write(".claude/daneel.json", "{")
        self.commit("broken")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "feat/1-orders")
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn(".claude/daneel.json on the base is not a JSON object", result.stderr)

    def test_other_pieces_settings_are_left_alone(self):
        git(self.repo, "checkout", "-q", "main")
        self.write(".claude/daneel.json", json.dumps({"review": {"rules": {}}, "run-entry": {"recipes": {}}}))
        self.commit("settings")
        git(self.repo, "checkout", "-q", "-B", "feat/1-orders", "main")
        self.assert_passes()

    # ------------------------------------------------- it reads, never writes

    def test_it_writes_nothing(self):
        self.write(SERVICE, of(950))
        self.commit("grow")
        before = git(self.repo, "status", "--porcelain=v2", "--branch")
        self.run_script()
        self.assertEqual(git(self.repo, "status", "--porcelain=v2", "--branch"), before)

    def test_a_project_with_no_such_folder_passes(self):
        git(self.repo, "rm", "-rq", "src", "src-tauri")
        self.commit("no app")
        self.assertIn("0 production files, 0 over", self.assert_passes())

    # ------------------------------------------------------------- the action

    def step(self, **env):
        shell = ACTION.read_text(encoding="utf-8").split("\n      run: ", 1)[1].strip()
        env = dict(os.environ, GITHUB_ACTION_PATH=str(ACTION.parent), **env)
        return subprocess.run(["bash", "-e", "-c", shell], cwd=self.repo, env=env, capture_output=True, text=True)

    def test_the_action_runs_this_release_s_script_against_the_remote_s_base(self):
        text = ACTION.read_text(encoding="utf-8")
        self.assertIn('run: python3 "$GITHUB_ACTION_PATH/../../scripts/size-check.py" --base "origin/$BASE"\n', text)
        self.assertEqual((ACTION.parent / "../../scripts/size-check.py").resolve(), SCRIPT)
        self.assertIn("BASE: ${{ inputs.base || github.base_ref || 'main' }}", text)
        git(self.repo, "branch", "-m", "main", "trunk")
        git(self.repo, "update-ref", "refs/remotes/origin/trunk", "trunk")
        self.assertEqual(self.step(BASE="trunk").returncode, 0)
        self.write(SERVICE, of(901))
        self.commit("grow")
        failed = self.step(BASE="trunk")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("901 lines, 900 on the base", failed.stdout)

    def test_the_action_s_step_holds_no_expression_no_secret_and_calls_no_other_action(self):
        runs = ACTION.read_text(encoding="utf-8").split("\nruns:\n", 1)[1]
        self.assertNotIn("${{", runs.split("\n      run: ", 1)[1])
        self.assertNotIn("secrets.", runs)
        self.assertNotIn("uses:", runs)


if __name__ == "__main__":
    unittest.main()

"""Tests for app's main-state.py — run with `python3 -m unittest discover -s tests`.

No network: `ask` is answered by a table of commands.
"""

import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

SPEC = importlib.util.spec_from_file_location("main_state", Path(__file__).resolve().parents[1] / "plugins/app/scripts/main-state.py")
state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(state)

ISSUE = "https://github.com/acme/shop/issues/12"


def run(number, conclusion, workflow="quality"):
    return {"id": number, "status": "completed" if conclusion else "in_progress", "name": workflow, "path": f".github/workflows/{workflow}.yml", "conclusion": conclusion, "head_sha": "abc12345",
            "created_at": f"2026-01-17T10:{number:02}:00Z", "html_url": f"https://github.com/acme/shop/actions/runs/{number}"}


class MainState(unittest.TestCase):
    def state(self, runs, *args, closes=(), issue="", fails=""):
        """(exit code, stderr, the gh commands) for these runs, newest first as GitHub lists them."""
        asked = []

        def ask(*command):
            if command[0] == "git":  # the branch's own files, whatever the checkout holds
                branch = args[args.index("--branch") + 1] if "--branch" in args else "main"
                self.assertEqual(command, ("git", "ls-tree", "-r", "--name-only", "--full-tree", f"origin/{branch}", ".github/workflows/"))
                return ".github/workflows/gate.yml\n.github/workflows/quality.yml\n"
            asked.append(command)
            if fails and fails in command:
                raise state.Unreadable("HTTP 502")
            if command[1] == "api":
                return "".join(json.dumps(one) + "\n" for one in reversed(runs))
            return "".join(f"{url}\n" for url in closes) if command[1] == "pr" else issue

        said = io.StringIO()
        with mock.patch.object(state, "ask", ask), mock.patch("sys.argv", ["main-state.py", *args]), contextlib.redirect_stderr(said):
            return state.main(), said.getvalue(), asked

    def test_a_green_branch_costs_one_call(self):
        code, said, asked = self.state([run(1, "success")], "--fixed-by", "7")
        self.assertEqual((code, said), (0, ""))
        self.assertEqual([command[:3] for command in asked],
                         [("gh", "api", "repos/{owner}/{repo}/actions/runs?branch=main&event=push&per_page=100")])

    def test_the_branch_named_is_the_one_read(self):
        self.assertIn("?branch=next&", self.state([], "--branch", "next")[2][0][2])

    def test_a_branch_with_no_run_is_not_red(self):
        self.assertEqual(self.state([])[0], 0)

    def test_the_last_finished_run_decides(self):
        for conclusion in ("failure", "timed_out", "startup_failure"):
            code, said, _ = self.state([run(1, "success"), run(2, conclusion)])
            self.assertEqual(code, 1)
            self.assertIn("main is red: quality failed on abc1234: https://github.com/acme/shop/actions/runs/2\n", said)
            self.assertIn("do not re-run it", said)
        self.assertEqual(self.state([run(1, "failure"), run(2, "success")])[0], 0)

    def test_a_cancelled_or_skipped_run_hides_no_failure(self):
        self.assertEqual(self.state([run(1, "failure"), run(2, "cancelled"), run(3, "skipped")])[0], 1)
        self.assertEqual(self.state([run(1, "success"), run(2, "cancelled")])[0], 0)

    def test_a_run_in_progress_is_named_and_not_waited_for(self):
        code, said, _ = self.state([run(1, "success"), run(2, None)])
        self.assertEqual((code, said), (0, "main: quality is not finished on abc1234, not waited for: https://github.com/acme/shop/actions/runs/2\n"))
        self.assertEqual(self.state([run(1, "failure"), run(2, None)])[0], 1)
        self.assertEqual(self.state([run(1, None), run(2, "success")])[1], "")  # a newer run has told the state

    def test_a_green_workflow_hides_no_other(self):
        code, said, _ = self.state([run(1, "failure", "gate"), run(2, "success")])
        self.assertEqual(code, 1)
        self.assertIn("main is red: gate failed", said)

    def test_a_workflow_whose_file_is_gone_from_the_branch_is_not_read(self):
        self.assertEqual(self.state([run(1, "failure", "old"), run(2, "success")])[0], 0)

    def test_the_pull_request_that_closes_the_issue_citing_the_run_passes(self):
        code, _, asked = self.state([run(21, "failure")], "--fixed-by", "7", closes=[ISSUE],
                                    issue="It fails: https://github.com/acme/shop/actions/runs/21.\n")
        self.assertEqual(code, 0)
        self.assertEqual([command[:4] for command in asked[1:]], [("gh", "pr", "view", "7"), ("gh", "issue", "view", ISSUE)])

    def test_any_other_pull_request_does_not(self):
        red = [run(21, "failure")]
        self.assertEqual(self.state(red, "--fixed-by", "7")[0], 1)  # closes nothing
        self.assertEqual(self.state(red, "--fixed-by", "7", closes=[ISSUE], issue="No link.")[0], 1)
        self.assertEqual(self.state(red, "--fixed-by", "7", closes=[ISSUE], issue="…/actions/runs/210")[0], 1)  # another run

    def test_each_failed_run_is_cited(self):
        red = [run(21, "failure"), run(22, "failure", "gate")]
        code, said, _ = self.state(red, "--fixed-by", "7", closes=[ISSUE], issue="…/actions/runs/21")
        self.assertEqual(code, 1)
        self.assertNotIn("quality failed", said)
        self.assertIn("gate failed", said)

    def test_what_cannot_be_read_is_not_green(self):
        self.assertEqual(self.state([], fails="api")[0], 2)
        self.assertEqual(self.state([run(1, "failure")], "--fixed-by", "7", fails="pr")[0], 2)


if __name__ == "__main__":
    unittest.main()

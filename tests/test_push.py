"""Tests for run-entry's push.py — run with `python3 -m unittest discover -s tests`. Git and
GitHub are stand-ins that answer from a table and record each command: no test talks to a
remote."""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

SPEC = importlib.util.spec_from_file_location(
    "push", Path(__file__).resolve().parents[1] / "plugins/app/skills/run-entry/scripts/push.py"
)
push = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(push)

BRANCH = ["git", "branch", "--show-current"]
ON_REMOTE = ["git", "ls-remote", "--exit-code", "origin", "refs/heads/feat/124-refund"]
PULLS = ["gh", "pr", "list", "--state", "open", "--limit", "100", "--json", "number,title,headRefName,author"]
PUSH = ["git", "push", "-u", "origin", "HEAD"]
CHECKS = [sys.executable, str(Path(__file__).resolve().parents[1] / "plugins/app/scripts/checks.py")]
AGAIN = f"python3 {SPEC.origin}"


def pull(number, title="feat: an invoice is paid in two parts", branch="feat/123-two-parts", login="owner"):
    return {"number": number, "title": title, "headRefName": branch, "author": {"login": login}}


class Push(unittest.TestCase):
    def push(self, *args, branch="feat/124-refund", on_remote=False, pulls=(), answers=None):
        """Runs the script with its stand-ins; returns its exit code, what it printed and the commands it ran."""
        table = {
            tuple(BRANCH): (0, branch + "\n", ""),
            tuple(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"]): (0 if on_remote else 2, "", ""),
            tuple(PULLS): (0, json.dumps(list(pulls)), ""),
            tuple(CHECKS): (0, "size-check: 0 failure(s)\n", ""),
            tuple(PUSH): (0, "", "To origin\n * [new branch] HEAD -> feat/124-refund\n"),
            **(answers or {}),
        }
        ran = []

        def run(command):
            ran.append(command)
            answer = table[tuple(command)]
            if isinstance(answer, Exception):
                raise answer
            return subprocess.CompletedProcess(command, *answer)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(push, "run", run), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = push.main(list(args))
        return code, out.getvalue() + err.getvalue(), ran

    def test_a_first_push_with_no_pull_request_open_is_made(self):
        code, said, ran = self.push()
        self.assertEqual(code, 0)
        self.assertEqual(ran, [BRANCH, ON_REMOTE, PULLS, CHECKS, PUSH])
        self.assertIn("[new branch]", said)

    def test_a_first_push_beside_an_open_pull_request_is_held_and_says_what_to_do(self):
        """Daneel ticket #294: the rule was written, read and not followed in four batches running."""
        code, said, ran = self.push(pulls=[pull(123)])
        self.assertEqual(code, 1)
        self.assertNotIn(PUSH, ran)
        self.assertNotIn(CHECKS, ran)
        self.assertIn("`feat/124-refund` is not on the remote yet, and a pull request is open:", said)
        self.assertIn("  #123 feat: an invoice is paid in two parts (feat/123-two-parts)", said)
        self.assertIn(f"    git pull --rebase origin main\n    {AGAIN}\n", said)
        self.assertIn(f"    {AGAIN} --beside 123\n", said)

    def test_dependabot_s_pull_requests_hold_nothing(self):
        code, _, ran = self.push(pulls=[pull(7, login="app/dependabot"), pull(8, login="dependabot[bot]")])
        self.assertEqual(code, 0)
        self.assertEqual(ran[-1], PUSH)

    def test_a_pull_request_named_beside_holds_nothing_and_another_still_does(self):
        code, _, ran = self.push("--beside", "123", pulls=[pull(123)])
        self.assertEqual((code, ran[-1]), (0, PUSH))
        code, said, ran = self.push("--beside", "123", pulls=[pull(123), pull(125, "fix: a refund's sign", "fix/125-sign")])
        self.assertEqual(code, 1)
        self.assertNotIn(PUSH, ran)
        self.assertIn("#125 fix: a refund's sign (fix/125-sign)", said)
        self.assertNotIn("#123", said)
        self.assertIn(f"    {AGAIN} --beside 125\n", said)

    def test_a_later_push_is_made_without_a_look_at_the_pull_requests(self):
        code, _, ran = self.push(on_remote=True, pulls=[pull(123)])
        self.assertEqual(code, 0)
        self.assertEqual(ran, [BRANCH, ON_REMOTE, CHECKS, PUSH])

    def test_a_branch_the_checks_refuse_is_not_pushed_on_a_first_push_nor_on_a_later_one(self):
        """Daneel ticket #324: a `fixup!` pushed after the first push reached CI with a fault
        the checks of the common rules find."""
        refused = {tuple(CHECKS): (1, "FAIL  src/pay.rs: 412 lines, over its limit of 400\n", "")}
        for on_remote in (False, True):
            with self.subTest(on_remote=on_remote):
                code, said, ran = self.push(on_remote=on_remote, answers=refused)
                self.assertEqual(code, 3)
                self.assertEqual(ran[-1], CHECKS)
                self.assertNotIn(PUSH, ran)
                self.assertIn("FAIL  src/pay.rs: 412 lines, over its limit of 400", said)
                self.assertIn(f"push.py: not pushed: the checks refuse the branch. Fix each line above as it says, commit, then:\n    {AGAIN}\n", said)

    def test_a_branch_is_not_pushed_when_the_checks_did_not_run(self):
        answers = {tuple(CHECKS): (2, "", "size-check: no base to compare with\n")}
        code, said, ran = self.push("--beside", "123", pulls=[pull(123)], answers=answers)
        self.assertEqual(code, 3)
        self.assertNotIn(PUSH, ran)
        self.assertIn("no base to compare with", said)
        self.assertIn(f"push.py: not pushed: the checks did not run. Fix what they name above, then:\n    {AGAIN} --beside 123\n", said)
        code, said, ran = self.push(answers={tuple(CHECKS): push.Unread("`checks.py` did not run: no python")})
        self.assertEqual(code, 2)
        self.assertNotIn(PUSH, ran)

    def test_the_checks_it_runs_are_the_plugin_s_own_script(self):
        self.assertEqual(push.CHECKS, CHECKS)
        self.assertTrue(Path(push.CHECKS[1]).is_file())

    def test_main_and_no_branch_are_never_pushed(self):
        for branch, named in (("main", "`main` is checked out"), ("", "no branch is checked out")):
            code, said, ran = self.push(branch=branch)
            self.assertEqual(code, 2)
            self.assertEqual(ran, [BRANCH])
            self.assertIn(named, said)

    def test_nothing_is_pushed_when_git_or_github_cannot_be_read(self):
        unread = {
            "the remote": {tuple(ON_REMOTE): (128, "", "fatal: unable to access origin")},
            "the pull requests": {tuple(PULLS): (1, "", "error connecting to api.github.com")},
            "what is no list": {tuple(PULLS): (0, '{"message": "Bad credentials"}', "")},
            "a command that does not run": {tuple(BRANCH): push.Unread("`git branch --show-current` did not run: no git")},
        }
        for case, answers in unread.items():
            with self.subTest(case):
                code, said, ran = self.push(answers=answers)
                self.assertEqual(code, 2)
                self.assertNotIn(PUSH, ran)
                self.assertIn("push.py: not pushed:", said)

    def test_a_push_git_refuses_is_said_with_git_s_own_words(self):
        code, said, ran = self.push(answers={tuple(PUSH): (1, "", "! [rejected] HEAD -> feat/124-refund (fetch first)\n")})
        self.assertEqual(code, 2)
        self.assertEqual(ran[-1], PUSH)
        self.assertIn("(fetch first)", said)
        self.assertIn("push.py: not pushed: git refused the push", said)


if __name__ == "__main__":
    unittest.main()

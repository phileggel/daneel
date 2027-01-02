"""Tests for run-entry's push.py — run with `python3 -m unittest discover -s tests`. Git and
GitHub are stand-ins that answer from a table and record each command: no test talks to a
remote."""

import contextlib
import fnmatch
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SPEC = importlib.util.spec_from_file_location(
    "push", Path(__file__).resolve().parents[1] / "plugins/app/skills/run-entry/scripts/push.py"
)
push = importlib.util.module_from_spec(SPEC)
with mock.patch.object(sys, "path", [str(Path(SPEC.origin).parent), *sys.path]):  # as when it is run
    SPEC.loader.exec_module(push)

BRANCH = ["git", "branch", "--show-current"]
ON_REMOTE = ["git", "ls-remote", "--exit-code", "origin", "refs/heads/feat/124-refund"]
PULLS = ["gh", "pr", "list", "--state", "open", "--limit", "100", "--json", "number,title,headRefName,author"]
FETCH = ["git", "fetch", "--quiet", "origin", "main"]
MISSING = ["git", "rev-list", "--count", "HEAD..origin/main"]
PUSH = ["git", "push", "-u", "origin", "HEAD"]
CHECKS = [sys.executable, str(Path(__file__).resolve().parents[1] / "plugins/app/scripts/checks.py")]
AGAIN = f"python3 {SPEC.origin}"
REBASE = "git -c sequence.editor=true -c core.editor=true rebase"
BASE = ["git", "merge-base", "origin/main", "HEAD"]
TITLES = ["git", "log", "--format=%s", "ba5e..HEAD"]


def pull(number, title="feat: an invoice is paid in two parts", branch="feat/123-two-parts", login="owner"):
    return {"number": number, "title": title, "headRefName": branch, "author": {"login": login}}


class Push(unittest.TestCase):
    def push(self, *args, branch="feat/124-refund", on_remote=False, pulls=(), answers=None):
        """Runs the script with its stand-ins; returns its exit code, what it printed and the commands it ran."""
        table = {
            tuple(BRANCH): (0, branch + "\n", ""),
            tuple(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"]): (0 if on_remote else 2, "", ""),
            tuple(PULLS): (0, json.dumps(list(pulls)), ""),
            tuple(FETCH): (0, "", ""),
            tuple(MISSING): (0, "0\n", ""),
            tuple(BASE): (0, "ba5e\n", ""),
            tuple(TITLES): (0, "feat: a refund\n", ""),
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
        self.assertEqual(ran, [BRANCH, ON_REMOTE, PULLS, FETCH, MISSING, BASE, TITLES, CHECKS, PUSH])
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
            "the head of `main`": {tuple(FETCH): (128, "", "fatal: unable to access origin")},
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


class Folds(unittest.TestCase):
    """Real git, in a temporary repository with no remote: `origin/main` is a local ref, and
    what would reach a remote is a stand-in."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        for command in (("init", "-q", "-b", "main"), ("config", "user.name", "Ana"), ("config", "user.email", "ana@example.com"),
                        ("config", "commit.gpgsign", "false")):
            self.git(*command)
        self.commit("chore: start", "start")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "feat/124-refund")

    def git(self, *args):
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, title, name, text="one\n"):
        Path(name).write_text(text, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-q", "-m", title)

    def titles(self):
        return self.git("log", "--reverse", "--format=%s", "origin/main..HEAD").splitlines()

    def push(self, *args, on_remote=False, checks=0, pushed=0):
        """`on_remote` is the head the remote holds, True for one that is not said, False for no branch."""
        real, ran = push.run, []

        def run(command):
            ran.append(command)
            if command == ON_REMOTE:
                held = f"{on_remote}\trefs/heads/feat/124-refund\n" if isinstance(on_remote, str) else ""
                return subprocess.CompletedProcess(command, 0 if on_remote else 2, held, "")
            if command == FETCH:
                return subprocess.CompletedProcess(command, 0, "", "")
            if command == PULLS:
                return subprocess.CompletedProcess(command, 0, "[]", "")
            if command == CHECKS:
                return subprocess.CompletedProcess(command, checks, "", "")
            if command[:2] == ["git", "push"]:
                return subprocess.CompletedProcess(command, pushed, "", "")
            self.assertEqual(command[0], "git")
            return real(command)

        out = io.StringIO()
        with mock.patch.object(push, "run", run), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = push.main(list(args))
        return code, out.getvalue(), ran


class BehindMain(Folds):
    """Daneel ticket #514: a branch pushed one commit behind `main` was rebased once green,
    and CI ran a second time."""

    def moved(self, *names):
        """`main` moves by one commit that changes these files; the branch has one of its own."""
        self.commit("feat: a refund", "pay")
        self.git("checkout", "-q", "main")
        for name in names:
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text("x\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fix: later")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "feat/124-refund")

    def test_a_first_push_behind_main_is_held_and_says_the_rebase(self):
        self.moved("src/a.rs", "docs/adr/001.md")
        head = self.git("rev-parse", "HEAD")
        code, said, ran = self.push("--beside", "123")
        self.assertEqual(code, 1, said)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertNotIn(CHECKS, ran)
        self.assertNotIn(PUSH, ran)
        self.assertIn("`feat/124-refund` lacks 1 commit(s) of `main`", said)
        self.assertIn(f"    git pull --rebase origin main\n    {AGAIN} --beside 123\n", said)
        self.git("rebase", "-q", "origin/main")
        code, said, ran = self.push()
        self.assertEqual((code, ran[-1]), (0, PUSH), said)

    def test_a_main_that_moved_by_record_files_alone_holds_nothing(self):
        self.moved("docs/adr/001.md")
        code, said, ran = self.push()
        self.assertEqual((code, ran[-1]), (0, PUSH), said)

    def test_the_record_files_are_the_project_s_own(self):
        self.moved("docs/log.md")
        self.assertEqual(self.push()[0], 1)
        Path(".claude").mkdir()
        Path(".claude/daneel.json").write_text('{"run-entry": {"record_paths": ["docs/log.md"]}}', encoding="utf-8")
        self.assertEqual(self.push()[0], 0)
        Path(".claude/daneel.json").write_text('{"run-entry": {"record_path": []}}', encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            code, _, ran = self.push()
        self.assertEqual(code, 2)
        self.assertNotIn(PUSH, ran)

    def test_a_later_push_behind_main_is_made(self):
        self.moved("src/a.rs")
        code, said, ran = self.push(on_remote=self.git("rev-parse", "HEAD"))
        self.assertEqual((code, ran[-1]), (0, PUSH), said)
        self.assertNotIn(FETCH, ran)


class FirstPushFolds(Folds):
    """Daneel ticket #351: fixups pushed on a first push were folded at the landing, and CI
    ran again on a tree it had passed."""

    def test_each_fixup_goes_into_the_commit_it_names_and_the_tree_stays(self):
        self.commit("refactor: move the refund", "refund")
        self.commit("feat: a refund", "pay")
        self.commit("fixup! refactor: move the refund", "refund", "two\n")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        tree, base = self.git("rev-parse", "HEAD^{tree}"), self.git("rev-parse", "origin/main")
        # `main` moved since: the fold does not rebase the branch onto it.
        self.git("update-ref", "refs/remotes/origin/main", self.git("commit-tree", "-p", base, "-m", "chore: later", f"{base}^{{tree}}"))
        code, said, ran = self.push()
        self.assertEqual(code, 0, said)
        self.assertEqual(self.titles(), ["refactor: move the refund", "feat: a refund"])
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}"), tree)
        self.assertEqual(self.git("rev-parse", "HEAD~2"), base)
        self.assertEqual(ran[-2:], [CHECKS, PUSH])
        self.assertIn("2 fixup! commit(s) folded", said)

    def test_a_later_push_folds_nothing(self):
        self.commit("feat: a refund", "pay")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        head = self.git("rev-parse", "HEAD")
        code, _, ran = self.push(on_remote=True)
        self.assertEqual((code, self.git("rev-parse", "HEAD")), (0, head))
        self.assertEqual(ran, [BRANCH, ON_REMOTE, CHECKS, PUSH])

    def refused(self, *said_too, args=()):
        """The push is refused, the branch and the files are as they were, and no check ran."""
        head, status = self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")
        code, said, ran = self.push(*args)
        self.assertEqual(code, 2)
        self.assertNotIn(PUSH, ran)
        self.assertNotIn(CHECKS, ran)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("branch", "--show-current"), "feat/124-refund")
        self.assertEqual(self.git("status", "--porcelain"), status)
        for text in ("push.py: not pushed:", *said_too):
            self.assertIn(text, said)

    def test_a_fixup_that_names_no_commit_is_refused(self):
        self.commit("feat: a refund", "pay")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        self.commit("fixup! feat: another", "other")
        self.refused("  fixup! feat: another\n", f"    {AGAIN} --beside 9\n", args=("--beside", "9"))

    def test_a_squash_or_amend_commit_is_refused(self):
        self.commit("feat: a refund", "pay")
        self.commit("squash! feat: a refund", "pay", "two\n")
        self.refused("  squash! feat: a refund\n", f"    {AGAIN}\n")

    def test_a_fold_that_conflicts_is_undone(self):
        self.commit("feat: a refund", "pay")
        self.commit("feat: its sign", "pay", "two\n")
        self.commit("fixup! feat: a refund", "pay", "three\n")
        self.refused("could not be folded", "The branch is as it was.",
                     f"    {REBASE} --interactive --autosquash --keep-base origin/main\n", f"    {REBASE} --continue\n")
        # The commands it prints fold the branch, with no editor to answer.
        def rebase(*args):
            return subprocess.run([*REBASE.split(), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                  env={k: v for k, v in os.environ.items() if k not in ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR")} | {"EDITOR": "false", "VISUAL": "false"})
        result = rebase("--interactive", "--autosquash", "--keep-base", "origin/main")
        for text in ("three\n", "two\n"):
            self.assertNotEqual(result.returncode, 0)
            Path("pay").write_text(text, encoding="utf-8")
            self.git("add", "pay")
            result = rebase("--continue")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.titles(), ["feat: a refund", "feat: its sign"])
        self.assertEqual(self.push()[0], 0)

    def test_run_entry_may_run_the_two_rebases_it_prints_and_no_other(self):
        """A wider right would let any rebase run with no question, `--onto` or `--exec` included."""
        skill = (Path(SPEC.origin).parents[1] / "SKILL.md").read_text(encoding="utf-8")
        patterns = [p for p in re.findall(r"^  - Bash\((.*)\)$", skill, re.MULTILINE) if "rebase" in p and p.startswith("git -c")]

        def may(command):
            return any(fnmatch.fnmatchcase(command, pattern) for pattern in patterns)

        self.assertTrue(may(f"{push.REBASE} --interactive --autosquash --keep-base origin/main"))
        self.assertTrue(may(f"{push.REBASE} --continue"))
        for other in ("--interactive --autosquash --exec true main", "--interactive --autosquash --keep-base origin/main --exec true", "--onto main side", "--exec true main", "--skip", "main"):
            self.assertFalse(may(f"{push.REBASE} {other}"), other)

    def test_a_change_only_a_merge_commit_holds_is_not_lost(self):
        self.commit("feat: a refund", "pay")
        self.git("checkout", "-q", "-b", "side", "origin/main")
        self.commit("feat: aside", "aside")
        self.git("checkout", "-q", "feat/124-refund")
        self.git("merge", "-q", "--no-ff", "--no-commit", "side")
        Path("aside").write_text("edited in the merge\n", encoding="utf-8")
        self.git("add", "aside")
        self.git("commit", "-q", "-m", "chore: merge")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        self.refused("the fold would change the files", "Stop and report it to the owner.", f"    {AGAIN}\n")
        self.assertEqual(Path("aside").read_text(encoding="utf-8"), "edited in the merge\n")

    def test_uncommitted_changes_are_kept(self):
        self.commit("feat: a refund", "pay")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        Path("pay").write_text("not committed\n", encoding="utf-8")
        self.refused("could not be folded", "Changes not committed: commit them")
        self.assertEqual(Path("pay").read_text(encoding="utf-8"), "not committed\n")

    def test_uncommitted_changes_are_kept_when_git_is_set_to_stash_them(self):
        """With `rebase.autoStash` git would start, and the reset after a refused fold lose them."""
        self.git("config", "rebase.autoStash", "true")
        self.commit("feat: a refund", "pay")
        self.commit("fixup! feat: another", "other")
        Path("pay").write_text("not committed\n", encoding="utf-8")
        self.refused("could not be folded", "Changes not committed: commit them")
        self.assertEqual(Path("pay").read_text(encoding="utf-8"), "not committed\n")


class LaterPushFolds(Folds):
    """Daneel ticket #372: on a branch of several commits, a fix pushed after the first
    push was folded at the landing, and CI ran again on a tree it had passed."""

    def split_then_fixed(self):
        """A branch of two commits, pushed, then a fix of each; returns the head the remote holds."""
        self.commit("refactor: move the refund", "refund")
        self.commit("feat: a refund", "pay")
        pushed = self.git("rev-parse", "HEAD")
        self.commit("fixup! refactor: move the refund", "refund", "two\n")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        return pushed

    def lease(self, head):
        return ["git", "push", f"--force-with-lease=feat/124-refund:{head}", "origin", "feat/124-refund"]

    def test_a_branch_of_several_commits_is_folded_and_pushed_with_a_lease_on_the_remote_s_head(self):
        pushed = self.split_then_fixed()
        tree = self.git("rev-parse", "HEAD^{tree}")
        code, said, ran = self.push(on_remote=pushed)
        self.assertEqual(code, 0, said)
        self.assertEqual(self.titles(), ["refactor: move the refund", "feat: a refund"])
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}"), tree)
        self.assertEqual(ran[-2:], [CHECKS, self.lease(pushed)])
        self.assertEqual([command for command in ran if command[:2] == ["git", "push"]], [self.lease(pushed)])

    def test_a_branch_of_one_commit_keeps_its_fixups(self):
        self.commit("feat: a refund", "pay")
        pushed = self.git("rev-parse", "HEAD")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        head = self.git("rev-parse", "HEAD")
        code, _, ran = self.push(on_remote=pushed)
        self.assertEqual((code, self.git("rev-parse", "HEAD"), ran[-1]), (0, head, PUSH))

    def test_a_branch_with_nothing_to_fold_is_pushed_as_before(self):
        self.commit("refactor: move the refund", "refund")
        pushed = self.git("rev-parse", "HEAD")
        self.commit("feat: a refund", "pay")
        code, _, ran = self.push(on_remote=pushed)
        self.assertEqual((code, ran[-1]), (0, PUSH))
        self.assertFalse([command for command in ran if "rebase" in command])

    def test_nothing_is_folded_when_the_branch_does_not_hold_the_remote_s_head(self):
        """Folded then, the push would drop the commits only the remote holds."""
        self.split_then_fixed()
        head = self.git("rev-parse", "HEAD")
        elsewhere = self.git("commit-tree", "-p", "origin/main", "-m", "feat: pushed by another", "origin/main^{tree}")
        for remote_head in (elsewhere, "0" * 40):
            code, _, ran = self.push(on_remote=remote_head)
            self.assertEqual((code, self.git("rev-parse", "HEAD"), ran[-1]), (0, head, PUSH), remote_head)

    def test_a_fold_that_fails_stops_nothing_and_the_branch_is_pushed_as_it_is(self):
        """Folded by hand, the branch would no longer hold the remote's head, and only a
        forced push would take it: the landing script folds instead."""
        self.commit("feat: a refund", "pay")
        self.commit("feat: its sign", "pay", "two\n")
        pushed = self.git("rev-parse", "HEAD")
        self.commit("fixup! feat: a refund", "pay", "three\n")  # conflicts with the second commit
        head = self.git("rev-parse", "HEAD")
        code, said, ran = self.push(on_remote=pushed)
        self.assertEqual((code, self.git("rev-parse", "HEAD"), ran[-2:]), (0, head, [CHECKS, PUSH]), said)
        self.assertIn("push.py: not folded, so `merge.py` folds at the landing: the fixup! commits could not be folded", said)
        self.assertNotIn("--keep-base", said)
        # A `squash!` commit and a fixup that names no commit are pushed as they are too.
        for title in ("squash! feat: a refund", "fixup! feat: another"):
            self.git("reset", "-q", "--hard", pushed)
            self.commit(title, "other")
            code, said, ran = self.push(on_remote=pushed)
            self.assertEqual((code, ran[-1]), (0, PUSH), said)
            self.assertIn("push.py: not folded", said)

    def test_a_branch_of_one_commit_that_merged_main_keeps_its_fixups(self):
        self.commit("feat: a refund", "pay")
        base = self.git("rev-parse", "origin/main")
        self.git("update-ref", "refs/remotes/origin/main", self.git("commit-tree", "-p", base, "-m", "chore: later", f"{base}^{{tree}}"))
        self.git("merge", "-q", "--no-ff", "-m", "chore: merge main", "origin/main")
        pushed = self.git("rev-parse", "HEAD")
        self.commit("fixup! feat: a refund", "pay", "two\n")
        head = self.git("rev-parse", "HEAD")
        code, said, ran = self.push(on_remote=pushed)
        self.assertEqual((code, self.git("rev-parse", "HEAD"), ran[-1]), (0, head, PUSH), said)
        self.assertFalse([command for command in ran if "rebase" in command])

    def test_a_later_push_that_is_not_made_leaves_the_branch_as_it_was(self):
        pushed = self.split_then_fixed()
        head = self.git("rev-parse", "HEAD")
        for answers, code in (({"checks": 1}, 3), ({"checks": 2}, 3), ({"pushed": 1}, 2)):
            got, said, ran = self.push(on_remote=pushed, **answers)
            self.assertEqual((got, self.git("rev-parse", "HEAD")), (code, head), said)
            self.assertEqual(self.git("status", "--porcelain"), "")
            if "checks" in answers:
                self.assertFalse([command for command in ran if command[:2] == ["git", "push"]])


if __name__ == "__main__":
    unittest.main()

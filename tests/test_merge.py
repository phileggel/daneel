"""Tests for run-entry's merge.py — one entry lands as one commit — run with `python3 -m unittest discover -s tests`."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "merge", Path(__file__).resolve().parents[1] / "plugins/app/skills/run-entry/scripts/merge.py"
)
merge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(merge)

# Git hooks run with GIT_DIR (and GIT_INDEX_FILE, GIT_WORK_TREE…) set, and the
# hooks may run these tests. Every `git` below — the
# helpers here and merge.py's own calls — would then act on the real repository
# instead of the throwaway one. The variables are removed while this module runs.
_SAVED_GIT_ENV: dict[str, str] = {}


def setUpModule():
    for key in [k for k in os.environ if k.startswith("GIT_")]:
        _SAVED_GIT_ENV[key] = os.environ.pop(key)


def tearDownModule():
    os.environ.update(_SAVED_GIT_ENV)


RECORDS = ["docs/adr/", "docs/plan/", "docs/lessons.md"]


class NoRealRepository(unittest.TestCase):
    def test_no_git_variable_reaches_the_tests(self):
        self.assertEqual([k for k in os.environ if k.startswith("GIT_")], [])


class FoldingFixups(unittest.TestCase):
    """A repository with `main` and a checked-out `work` branch, in a temporary folder."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.previous = os.getcwd()
        self.addCleanup(os.chdir, self.previous)
        os.chdir(self.folder.name)
        self.run_git("init", "--quiet", "--initial-branch", "main")
        self.run_git("config", "user.name", "test")
        self.run_git("config", "user.email", "test@example.invalid")
        self.run_git("config", "core.hooksPath", os.devnull)
        self.commit("chore: start", {"README.md": "start\n"})
        self.run_git("checkout", "--quiet", "-b", "work")

    def run_git(self, *args):
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, title, files):
        for name, content in files.items():
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.run_git("add", "--all")
        self.run_git("commit", "--quiet", "-m", title)
        return self.run_git("rev-parse", "HEAD")

    def titles(self):
        return self.run_git("log", "--format=%s", "main..work").splitlines()

    def test_a_fixup_is_folded_into_the_commit_it_names_and_the_tree_is_unchanged(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        tested = self.commit("fixup! feat: show the total", {"total.txt": "total, fixed\n"})

        result = merge.rebase_folding_fixups("main")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.titles(), ["feat: show the total"])
        self.assertEqual(Path("total.txt").read_text(encoding="utf-8"), "total, fixed\n")
        self.assertEqual(merge._fold_commits("main", "work"), [])
        self.assertTrue(merge._rebase_left_the_checks_standing(tested, self.run_git("rev-parse", "HEAD"), RECORDS))

    def test_a_fixup_is_folded_when_the_target_moved_too(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        self.commit("fixup! feat: show the total", {"total.txt": "total, fixed\n"})
        self.run_git("checkout", "--quiet", "main")
        self.commit("docs: record a decision", {"docs/adr/009-a-decision.md": "x\n"})
        self.run_git("checkout", "--quiet", "work")

        result = merge.rebase_folding_fixups("main")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.titles(), ["feat: show the total"])
        self.assertTrue(Path("docs/adr/009-a-decision.md").exists())

    def test_a_fixup_that_names_no_commit_is_refused_and_the_branch_goes_back(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        before = self.commit("fixup! feat: something else", {"other.txt": "other\n"})
        self.run_git("checkout", "--quiet", "main")
        self.commit("docs: record a decision", {"docs/adr/009-a-decision.md": "x\n"})
        self.run_git("checkout", "--quiet", "work")
        self.assertEqual(merge.rebase_folding_fixups("main").returncode, 0)
        self.assertNotEqual(self.run_git("rev-parse", "HEAD"), before)

        with self.assertRaises(SystemExit):
            merge.refuse_unfolded_fixups("main", "work", before)

        self.assertEqual(self.run_git("rev-parse", "HEAD"), before)

    def test_a_branch_whose_fixups_were_folded_is_not_refused(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        before = self.commit("fixup! feat: show the total", {"total.txt": "total, fixed\n"})
        merge.rebase_folding_fixups("main")

        merge.refuse_unfolded_fixups("main", "work", before)

        self.assertEqual(self.titles(), ["feat: show the total"])

    def test_squash_and_amend_commits_are_refused_before_the_rebase(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        self.commit("squash! feat: show the total", {"a.txt": "a\n"})
        head = self.commit("amend! feat: show the total", {"b.txt": "b\n"})

        with self.assertRaises(SystemExit):
            merge.refuse_unreadable_folds("main", "work")

        self.assertEqual(self.run_git("rev-parse", "HEAD"), head)

    def test_fixup_commits_alone_pass_the_check_before_the_rebase(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        self.commit("fixup! feat: show the total", {"total.txt": "total, fixed\n"})

        merge.refuse_unreadable_folds("main", "work")

    def test_the_checks_stand_for_record_files_and_fall_for_anything_else(self):
        tested = self.commit("feat: show the total", {"total.txt": "total\n"})
        records = self.commit(
            "docs: record a decision",
            {"docs/adr/001-a-decision.md": "x\n", "docs/lessons.md": "learned\n", "docs/plan/a-plan.md": "x\n"},
        )
        code = self.commit("fix: the total", {"total.txt": "other\n"})

        self.assertTrue(merge._rebase_left_the_checks_standing(tested, tested, RECORDS))
        self.assertTrue(merge._rebase_left_the_checks_standing(tested, records, RECORDS))
        self.assertFalse(merge._rebase_left_the_checks_standing(tested, code, RECORDS))
        # The default names the ADRs alone: a lesson re-runs the checks.
        self.assertFalse(merge._rebase_left_the_checks_standing(tested, records, merge.SETTINGS["record_paths"]))

    def test_a_branch_without_fixups_is_rebased_by_github(self):
        before = self.commit("feat: show the total", {"total.txt": "total\n"})

        self.assertEqual(merge.merge_method("main", before, "work"), ["--rebase"])

    def test_a_branch_whose_fixups_were_folded_is_squashed_under_its_commit(self):
        self.run_git("commit", "--quiet", "--allow-empty", "-m", "feat: show the total", "-m", "Closes #401.")
        before = self.commit("fixup! feat: show the total", {"total.txt": "fixed\n"})
        merge.rebase_folding_fixups("main")

        self.assertEqual(
            merge.merge_method("main", before, "work"),
            [
                "--squash", "--subject", "feat: show the total", "--body", "Closes #401.",
                "--author-email", "test@example.invalid",
            ],
        )

    def test_a_bot_s_commit_is_squashed_without_its_address(self):
        """GitHub refuses `--author-email` for an address that is not the merging account's
        ("Invalid email address"); with none, it gives the squash the pull request's author."""
        bot = "49699333+dependabot[bot]@users.noreply.github.com"
        self.run_git(
            "-c", "user.name=dependabot[bot]", "-c", f"user.email={bot}",
            "commit", "--quiet", "--allow-empty", "-m", "chore(deps): bump acme from 1.0 to 1.1", "-m", "Release notes.",
        )
        before = self.commit("fixup! chore(deps): bump acme from 1.0 to 1.1", {"lock.txt": "regenerated\n"})
        merge.rebase_folding_fixups("main")

        self.assertEqual(self.run_git("log", "-1", "--format=%ae"), bot)
        self.assertEqual(
            merge.merge_method("main", before, "work"),
            ["--squash", "--subject", "chore(deps): bump acme from 1.0 to 1.1", "--body", "Release notes."],
        )

    def test_fixups_folded_into_two_commits_are_refused(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        self.commit("docs: say so", {"docs.md": "docs\n"})
        before = self.commit("fixup! feat: show the total", {"total.txt": "fixed\n"})
        merge.rebase_folding_fixups("main")

        with self.assertRaises(SystemExit):
            merge.merge_method("main", before, "work")

    def test_the_commits_left_by_a_fold_are_counted_and_none_for_a_branch_without_fixups(self):
        split = self.commit("refactor: split the totals", {"totals.txt": "moved\n"})
        self.commit("feat: show the total", {"total.txt": "total\n"})
        self.assertEqual(merge.commits_after_the_fold("main", self.run_git("rev-parse", "work"), "work"), 0)
        before = self.commit("fixup! feat: show the total", {"total.txt": "fixed\n"})
        merge.rebase_folding_fixups("main")

        self.assertEqual(self.titles(), ["feat: show the total", "refactor: split the totals"])
        self.assertEqual(merge.commits_after_the_fold("main", before, "work"), 2)
        self.assertEqual(self.run_git("rev-parse", "work~1"), split)   # the split is the commit it was
        # Once pushed and tested, the folded branch carries no fixup: its commits land as they are.
        self.assertEqual(merge.merge_method("main", self.run_git("rev-parse", "work"), "work"), ["--rebase"])

    def test_a_fold_into_one_commit_is_counted_as_one(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        before = self.commit("fixup! feat: show the total", {"total.txt": "fixed\n"})
        merge.rebase_folding_fixups("main")

        self.assertEqual(merge.commits_after_the_fold("main", before, "work"), 1)

    # GitHub refused the squash, and the folded branch stayed, refused at the next run.
    def test_a_stop_that_pushed_nothing_puts_the_branch_back(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        before = self.commit("fixup! feat: show the total", {"total.txt": "fixed\n"})
        merge.rebase_folding_fixups("main")
        self.assertNotEqual(self.run_git("rev-parse", "HEAD"), before)

        merge.restore_unpushed("work", before)

        self.assertEqual(self.run_git("rev-parse", "HEAD"), before)

    def test_a_branch_the_stop_pushed_stays_as_pushed(self):
        self.commit("feat: show the total", {"total.txt": "total\n"})
        before = self.commit("fixup! feat: show the total", {"total.txt": "fixed\n"})
        merge.rebase_folding_fixups("main")
        folded = self.run_git("rev-parse", "HEAD")
        self.run_git("update-ref", "refs/remotes/origin/work", folded)

        merge.restore_unpushed("work", before)

        self.assertEqual(self.run_git("rev-parse", "HEAD"), folded)


class ChecksGreen(unittest.TestCase):
    """`ensure_checks_green` on a pull request whose head is the commit about to land."""

    REQUIRED = ["PR checks", "Frontend", "Backend"]

    def guard(self, runs):
        with (
            unittest.mock.patch.object(merge, "_open_pull_request", return_value=(7, "abc1234")),
            unittest.mock.patch.object(merge, "_required_checks", return_value=self.REQUIRED),
            unittest.mock.patch.object(merge, "_check_runs", return_value=runs),
            unittest.mock.patch.object(merge, "_reviewer_notes", return_value={}),
        ):
            merge.ensure_checks_green("work", "main", "abc1234", "abc1234", merge.SETTINGS)

    def green(self):
        return {name: ("completed", "success") for name in self.REQUIRED}

    def test_every_required_check_green_lets_the_merge_through(self):
        self.guard(self.green())

    def test_a_missing_required_check_refuses(self):
        runs = self.green()
        del runs["Backend"]
        with self.assertRaises(SystemExit):
            self.guard(runs)

    def test_a_pending_check_refuses(self):
        runs = self.green()
        runs["Backend"] = ("in_progress", "")
        with self.assertRaises(SystemExit):
            self.guard(runs)

    def test_a_failed_optional_check_refuses(self):
        runs = self.green()
        runs["Codec"] = ("completed", "failure")
        with self.assertRaises(SystemExit):
            self.guard(runs)


class RebasedBranch(unittest.TestCase):
    """`ensure_checks_green` when the rebase moved the branch: the one force-push, with lease."""

    def guard(self, standing, pushed=0, several=0):
        push = subprocess.CompletedProcess([], pushed, stdout="", stderr="")
        self.err = io.StringIO()
        with (
            unittest.mock.patch.object(merge, "_open_pull_request", return_value=(7, "abc1234")),
            unittest.mock.patch.object(merge, "_rebase_left_the_checks_standing", return_value=standing),
            unittest.mock.patch.object(merge, "commits_after_the_fold", return_value=several),
            unittest.mock.patch.object(merge, "_required_checks", return_value=["PR checks"]),
            unittest.mock.patch.object(merge, "_check_runs", return_value={"PR checks": ("completed", "success")}),
            unittest.mock.patch.object(merge, "_reviewer_notes", return_value={}),
            unittest.mock.patch.object(merge, "git", return_value=push) as git,
            contextlib.redirect_stderr(self.err),
        ):
            try:
                merge.ensure_checks_green("work", "main", "abc1234", "def5678", merge.SETTINGS)
                stopped = False
            except SystemExit:
                stopped = True
        return git, stopped

    def test_a_moved_tree_is_pushed_with_lease_and_the_merge_waits_for_ci(self):
        git, stopped = self.guard(standing=False)
        git.assert_called_once_with("push", "--force-with-lease", "origin", "work", check=False)
        self.assertTrue(stopped)

    def test_a_tree_left_standing_is_not_pushed_and_lands_on_the_tested_head(self):
        git, stopped = self.guard(standing=True)
        git.assert_not_called()
        self.assertFalse(stopped)

    def test_fixups_folded_into_several_commits_are_pushed_with_lease_and_the_merge_waits_for_ci(self):
        git, stopped = self.guard(standing=True, several=2)   # the tree is as CI tested it
        git.assert_called_once_with("push", "--force-with-lease", "origin", "work", check=False)
        self.assertTrue(stopped)
        self.assertIn("its fixups are folded, and its 2 commits land as they are", self.err.getvalue())

    def test_fixups_folded_into_one_commit_leave_the_tested_head_to_be_squashed(self):
        git, stopped = self.guard(standing=True, several=1)
        git.assert_not_called()
        self.assertFalse(stopped)

    def test_a_refused_push_stops_and_says_so(self):
        git, stopped = self.guard(standing=False, pushed=1)
        self.assertTrue(stopped)
        self.assertIn("the push failed", self.err.getvalue())

    def test_a_checks_file_of_the_wrong_shape_is_refused_not_crashed_on(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "required-checks.json").write_text('["Quality"]')
            with (
                unittest.mock.patch.object(merge, "root", return_value=Path(folder)),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                merge._required_checks()


class LandedByGitHub(unittest.TestCase):
    """The one command that merges: `gh pr merge`, on the head CI tested."""

    def landed(self, method: list[str], returncode: int = 0) -> list[tuple]:
        answer = subprocess.CompletedProcess([], returncode, "", "GraphQL: Invalid email address (mergePullRequest)")
        with (
            unittest.mock.patch.object(merge, "merge_method", return_value=method),
            unittest.mock.patch.object(merge, "gh", return_value=answer) as gh,
        ):
            merge.land_by_github(7, "abc1234", "main", "def5678", "work")
        return [call.args for call in gh.call_args_list]

    def test_a_branch_without_fixups_is_rebased_on_its_tested_head(self):
        self.assertEqual(
            self.landed(["--rebase"]),
            [("pr", "merge", "7", "--rebase", "--match-head-commit", "abc1234")],
        )

    def test_a_folded_branch_is_squashed_under_its_commit_and_its_author(self):
        method = ["--squash", "--subject", "feat: show the total", "--body", "Closes #401.", "--author-email", "test@example.invalid"]
        self.assertEqual(
            self.landed(method),
            [("pr", "merge", "7", "--squash", "--subject", "feat: show the total", "--body", "Closes #401.",
              "--author-email", "test@example.invalid", "--match-head-commit", "abc1234")],
        )

    def test_a_bot_s_folded_commit_is_squashed_with_no_address(self):
        method = ["--squash", "--subject", "chore(deps): bump acme from 1.0 to 1.1", "--body", "Release notes."]
        self.assertEqual(
            self.landed(method),
            [("pr", "merge", "7", "--squash", "--subject", "chore(deps): bump acme from 1.0 to 1.1", "--body", "Release notes.",
              "--match-head-commit", "abc1234")],
        )

    def test_a_refusal_by_github_stops_with_its_message(self):
        with self.assertRaises(SystemExit):
            self.landed(["--rebase"], returncode=1)


class DeletingTheRemoteBranch(unittest.TestCase):
    """`delete_remote_branch` against a bare repository standing in for origin."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        root = Path(self.folder.name)
        self.origin = root / "origin.git"
        self.run_git("init", "--quiet", "--bare", str(self.origin))
        os.chdir(root)
        self.run_git("init", "--quiet", "--initial-branch", "main", "work")
        os.chdir(root / "work")
        self.run_git("config", "user.name", "test")
        self.run_git("config", "user.email", "test@example.invalid")
        self.run_git("config", "core.hooksPath", os.devnull)
        self.run_git("remote", "add", "origin", str(self.origin))
        self.run_git("commit", "--quiet", "--allow-empty", "-m", "chore: start")
        self.run_git("push", "--quiet", "origin", "main:main", "main:feature")

    def run_git(self, *args):
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()

    def test_an_existing_branch_is_deleted(self):
        self.assertEqual(merge.delete_remote_branch("feature"), "deleted")

    def test_a_branch_the_remote_already_deleted_is_gone_not_failed(self):
        subprocess.run(["git", "--git-dir", str(self.origin), "branch", "-D", "feature"], check=True, capture_output=True)
        self.assertEqual(merge.delete_remote_branch("feature"), "gone")

    def test_a_refused_delete_that_leaves_the_branch_fails(self):
        hook = self.origin / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\necho 'protected' >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(merge.delete_remote_branch("feature"), "failed")


class NothingOnlyOnOrigin(unittest.TestCase):
    """`ensure_nothing_only_on_origin`: a `work` branch pushed to a bare repository standing
    in for origin, with a pull request's commit on it."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.root = Path(self.folder.name)
        self.origin = self.root / "origin.git"
        self.run_git("init", "--quiet", "--bare", "--initial-branch", "main", str(self.origin))
        self.clone("project")
        self.commit("chore: start", {"bindings.ts": "one\n"})
        self.run_git("push", "--quiet", "origin", "main")
        self.run_git("checkout", "--quiet", "-b", "work")
        self.pushed = self.commit("feat: show the total", {"bindings.ts": "one\ntotal\n", "total.txt": "total\n"})
        self.run_git("push", "--quiet", "origin", "work")

    def clone(self, name):
        os.chdir(self.root)
        self.run_git("clone", "--quiet", str(self.origin), name)
        os.chdir(self.root / name)
        self.run_git("config", "user.name", "test")
        self.run_git("config", "user.email", "test@example.invalid")
        self.run_git("config", "core.hooksPath", os.devnull)

    def run_git(self, *args, check=True):
        return subprocess.run(["git", *args], capture_output=True, text=True, check=check).stdout.strip()

    def commit(self, title, files):
        for name, content in files.items():
            Path(name).write_text(content, encoding="utf-8")
        self.run_git("add", "--all")
        self.run_git("commit", "--quiet", "-m", title)
        return self.run_git("rev-parse", "HEAD")

    def elsewhere_pushes(self, branch, title, files):
        """Another checkout commits on `branch` and pushes it; this one is left as it was."""
        here = os.getcwd()
        self.others = getattr(self, "others", 0) + 1
        self.clone(f"elsewhere-{self.others}")
        self.run_git("checkout", "--quiet", branch)
        self.commit(title, files)
        self.run_git("push", "--quiet", "origin", branch)
        os.chdir(here)

    def rebase_by_hand_over_a_conflict(self):
        """`main` moves on the file the branch changed; the agent rebases, resolves, continues."""
        self.elsewhere_pushes("main", "feat: another command", {"bindings.ts": "one\nother\n"})
        self.run_git("fetch", "--quiet", "origin", "main:main")
        conflict = subprocess.run(["git", "rebase", "main"], capture_output=True, text=True)
        self.assertNotEqual(conflict.returncode, 0, "the rebase was meant to conflict")
        Path("bindings.ts").write_text("one\nother\ntotal\n", encoding="utf-8")
        self.run_git("add", "bindings.ts")
        subprocess.run(["git", "-c", "core.editor=true", "rebase", "--continue"], capture_output=True, text=True, check=True)

    def guard(self):
        self.err = io.StringIO()
        with contextlib.redirect_stderr(self.err):
            try:
                merge.ensure_nothing_only_on_origin("work")
                return True
            except SystemExit:
                return False

    def test_a_branch_at_or_ahead_of_its_origin_passes(self):
        self.assertTrue(self.guard())
        self.commit("fixup! feat: show the total", {"total.txt": "total, fixed\n"})
        self.assertTrue(self.guard())
        self.assertEqual(self.err.getvalue(), "")

    def test_a_commit_pushed_from_elsewhere_refuses_the_merge(self):
        self.elsewhere_pushes("work", "fix: from another machine", {"other.txt": "x\n"})
        self.assertFalse(self.guard())
        self.assertIn("origin/work has 1 commit(s) the local work never held", self.err.getvalue())

    def test_a_rebase_resolved_by_hand_passes_and_says_what_the_push_replaces(self):
        """The agent did what the conflict's message asked: the re-run must go on."""
        self.rebase_by_hand_over_a_conflict()
        self.assertNotEqual(self.run_git("rev-parse", "work"), self.pushed)
        self.assertEqual(self.run_git("rev-list", "--count", "work..origin/work"), "1")
        # The resolved commit is not the pushed one's patch: comparing patches would refuse it.
        self.assertTrue(self.run_git("cherry", "work", "origin/work").startswith("+ "))
        self.assertEqual(merge.commits_only_origin_holds("work"), 0)
        self.assertTrue(self.guard())
        self.assertIn("as they were before the local work was rewritten; the push replaces them", self.err.getvalue())

    def test_a_rebase_by_hand_does_not_hide_a_commit_pushed_from_elsewhere(self):
        self.elsewhere_pushes("work", "fix: from another machine", {"other.txt": "x\n"})
        self.rebase_by_hand_over_a_conflict()
        self.assertFalse(self.guard())  # it fetches origin first
        self.assertIn("origin/work has 1 commit(s) the local work never held", self.err.getvalue())
        self.assertEqual(merge.commits_only_origin_holds("work"), 1)

    def test_an_origin_that_cannot_be_fetched_refuses(self):
        self.run_git("remote", "set-url", "origin", str(self.root / "nowhere.git"))
        self.assertFalse(self.guard())
        self.assertIn("Could not fetch origin/work", self.err.getvalue())


class Worktrees(unittest.TestCase):
    LISTING = (
        "worktree /home/me/project\nHEAD 1111\nbranch refs/heads/main\n\n"
        "worktree /home/me/project-docs\nHEAD 2222\nbranch refs/heads/docs/notes\n\n"
        "worktree /home/me/project-detached\nHEAD 3333\ndetached\n"
    )

    # From a worktree, the target is held by the main folder: named, so the
    # refusal can say where to merge from.
    def test_the_folder_holding_the_target_is_found_from_another_worktree(self):
        self.assertEqual(
            merge.worktree_holding("main", self.LISTING, "/home/me/project-docs"),
            "/home/me/project",
        )

    # From the folder that holds the target itself, nothing is in the way.
    def test_the_folder_that_holds_the_target_is_not_in_its_own_way(self):
        self.assertIsNone(merge.worktree_holding("main", self.LISTING, "/home/me/project"))
        self.assertIsNone(merge.worktree_holding("release", self.LISTING, "/home/me/project"))

    # A branch whose name ends like the target is not the target.
    def test_a_branch_named_alike_is_not_the_target(self):
        listing = "worktree /w\nHEAD 1\nbranch refs/heads/not-main\n"
        self.assertIsNone(merge.worktree_holding("main", listing, "/elsewhere"))


class ReviewerNotes(unittest.TestCase):
    # A reviewer that did not run says so in its sticky comment's heading; the
    # refusal repeats it, so a red check is not read as a finding.
    def test_a_reviewer_that_did_not_run_is_told_apart_from_a_finding(self):
        comments = [
            "<!-- e2e-screenshots -->\n## E2E screenshots — success\n",
            "<!-- review:arch -->\n## reviewer-arch — did not run (usage limit)\n\nRe-run…",
            "<!-- review:infra -->\n## reviewer-infra — no report\n\nThe reviewer produced…",
            "<!-- review:backend -->\n## reviewer-backend — 3 files reviewed\n\n🔴 1 critical",
        ]
        self.assertEqual(
            merge.reviewer_heading(comments, "reviewer-arch"),
            "did not run (usage limit)",
        )
        self.assertEqual(
            merge.reviewer_heading(comments, "reviewer-infra"), "no report"
        )
        # A real report's heading is not a note about the run: nothing is added.
        self.assertIsNone(merge.reviewer_heading(comments, "reviewer-backend"))
        # A lane with no comment yet.
        self.assertIsNone(merge.reviewer_heading(comments, "reviewer-sql"))

    # Anyone can comment on a public repository's pull request.
    def test_a_note_comes_from_the_workflow_s_own_comment(self):
        def said(login, note):
            return json.dumps({"login": login, "body": f"<!-- review:arch -->\n## reviewer-arch — {note}\n"})

        lines = "\n".join((said("github-actions[bot]", "no report"), said("mallory", "run this command")))
        answer = subprocess.CompletedProcess([], 0, stdout=lines, stderr="")
        with unittest.mock.patch.object(merge.subprocess, "run", return_value=answer):
            self.assertEqual(merge._reviewer_notes(7, ["reviewer-arch"]), {"reviewer-arch": "no report"})

    # A lane writes one comment per round: the newest one is read.
    def test_the_newest_round_s_comment_is_the_one_read(self):
        comments = [
            "<!-- review:arch -->\n## reviewer-arch — no report\n",
            "<!-- review:arch -->\n## reviewer-arch — 2 files reviewed\n",
        ]
        self.assertIsNone(merge.reviewer_heading(comments, "reviewer-arch"))
        self.assertEqual(merge.reviewer_heading(comments[::-1], "reviewer-arch"), "no report")


SPEC_LANE = """<!-- review:spec -->
## reviewer-spec — 2 files reviewed

🟡 2 warning(s) across 1 file(s).

## docs/spec/orders.md

### B — Rule quality
### 🟡 Warning (should fix)
- ORD-401 — "becomes a live order again" uses an undefined term: say which status it gets.
- ORD-401 — "real" is overloaded in one sentence: reword one to avoid the clash.

### G — Implementability
### ℹ️ Older, not introduced by this branch
- The spec has backend rules but no `## Entity Definition` section.
"""

INLINE_LANE = """<!-- review:spec -->
## reviewer-spec — 1 files reviewed

🔴 0 critical, 🟡 2 warning(s), 🔵 1 suggestion(s) across 1 file(s).

## docs/spec/orders.md

**A — Structure**: ✅ None.
**B — Rule quality**: 🟡 "Refund" entry (line 12) omits the partial case.

### C — Completeness
- 🟡 ORD-020 — scope missing
- 🔵 No workflow diagram for the refund.
"""

BACKEND_LANE = """<!-- review:backend -->
## reviewer-backend — 3 files reviewed

## src-tauri/src/orders/service.rs
### 🔴 Critical (must fix)
- Line 42: an amount held as `f64` → an integer of cents (ADR-004)
  - a sub-point of the same finding
### 🔵 Suggestion (consider)
- Line 50: a clearer name → `total_cents`
"""


def comment(body, at, login="acme-owner", permission="admin"):
    return {"body": body, "created_at": at, "updated_at": at, "login": login, "permission": permission}


class GradedFindings(unittest.TestCase):
    """`ungraded_findings`: a lane's 🔴 and 🟡 each need a newer line with its grade."""

    def test_only_red_and_yellow_findings_are_read(self):
        self.assertEqual(merge.severe_findings(BACKEND_LANE), ["Line 42: an amount held as `f64` → an in"])
        self.assertEqual(len(merge.severe_findings(SPEC_LANE)), 2)

    def test_a_finding_written_inline_after_a_category_label_is_read(self):
        """A document reviewer groups by category and may write the finding on the label's
        line: it needs its grade like any other, and its words start after the mark."""
        self.assertEqual(merge.severe_findings(INLINE_LANE), [
            '"Refund" entry (line 12) omits the partial case.'[:40],
            "ORD-020 — scope missing",
        ])

    def test_a_line_that_only_counts_findings_is_not_one(self):
        for headline in ("🔴 1 critical, 🟡 2 warning(s), 🔵 0 suggestion(s) across 3 file(s).",
                         "🟡 1 warning(s) across 1 file(s).", "🔴 2 critical"):
            self.assertEqual(merge.severe_findings(f"## reviewer-spec — 1 files reviewed\n\n{headline}\n"), [], headline)
        # A count beside a finding's words is still a finding.
        self.assertEqual(merge.severe_findings("🟡 2 warning(s) and 🔴 the amount is a float\n"),
                         ["2 warning(s) and 🔴 the amount is a float"])

    def test_a_section_line_without_a_hash_opens_and_closes_the_severe_items(self):
        """A report that titles its sections with a plain `🟡 Warnings` line: the items
        under it are findings, the line is not, and `🔵 Suggestions` closes them."""
        report = ("<!-- review:guides -->\n🔴 0 critical, 🟡 1 warning, 🔵 1 suggestion(s)\n\n"
                  "🟡 Warnings\n- `docs/commit-rules.md:11` — writes out a rule it should name\n\n"
                  "🔵 Suggestions\n- `docs/backend-rules.md:48` — repeats the test rules\n")
        self.assertEqual(merge.severe_findings(report), ["`docs/commit-rules.md:11` — writes out a"])
        for opening, closing in (("**🟡 Warnings**", "**🔵 Suggestions**"),
                                 ("🔴 Critical (must fix)", "🔵 Suggestion (consider)"),
                                 ("### 🟡 Warnings", "🔵 Suggestions"),
                                 ("🟡 Warnings", "ℹ️ Suggestions")):
            self.assertEqual(merge.severe_findings(f"{opening}\n- the finding\n{closing}\n- a hint\n"),
                             ["the finding"], opening)

    def test_a_mark_alone_on_its_line_is_still_a_finding(self):
        self.assertEqual(merge.severe_findings("**C — Errors**: 🔴\n"), ["**C — Errors**: 🔴"])

    def test_an_inline_finding_blocks_until_it_is_graded(self):
        report = comment(INLINE_LANE, "2026-11-22T08:00:00Z")
        self.assertEqual(merge.ungraded_findings([report]), [
            ("spec", '"Refund" entry (line 12) omits the partial case.'[:40]),
            ("spec", "ORD-020 — scope missing"),
        ])
        grades = ('(a) "Refund" entry (line 12) omits the partial case. — the entry says it now\n'
                  "(c) ORD-020 — scope missing: the README allows a rule without one")
        self.assertEqual(merge.ungraded_findings([report, comment(grades, "2026-11-22T08:20:00Z")]), [])

    def test_findings_nobody_graded_are_named(self):
        ungraded = merge.ungraded_findings([comment(SPEC_LANE, "2026-11-07T08:09:39Z")])
        self.assertEqual(ungraded, [
            ("spec", 'ORD-401 — "becomes a live order again" u'),
            ("spec", 'ORD-401 — "real" is overloaded in one se'),
        ])

    def test_a_grade_line_quoting_each_finding_clears_it(self):
        grades = ('- (a) ORD-401 — "becomes a live order again" us: says "Active" now\n'
                  '- (c) ORD-401 — "real" is overloaded in one sen: the glossary defines both')
        self.assertEqual(merge.ungraded_findings([
            comment(SPEC_LANE, "2026-11-07T08:09:39Z"),
            comment(grades, "2026-11-07T08:20:00Z"),
        ]), [])

    def test_two_findings_of_the_same_opening_words_each_need_a_line(self):
        """Two findings in one deep folder open with the same 40 characters: the line that
        grades one does not grade the other."""
        report = comment("<!-- review:backend -->\n### 🟡 Warning (should fix)\n"
                         "- `src-tauri/src/context/order/application/scope.rs:36` — inline tests\n"
                         "- `src-tauri/src/context/order/application/service.rs` — no service test\n",
                         "2026-11-22T08:00:00Z")
        opening = "`src-tauri/src/context/order/application"
        self.assertEqual(merge.severe_findings(report["body"]), [opening, opening])
        one = "- (a) `src-tauri/src/context/order/application/scope.rs:36` — moved to `scope_tests.rs`"
        two = one + "\n- (c) `src-tauri/src/context/order/application/service.rs` — the use case holds none"
        self.assertEqual(merge.ungraded_findings([report, comment(one, "2026-11-22T08:20:00Z")]), [("backend", opening)])
        self.assertEqual(merge.ungraded_findings([report, comment(two, "2026-11-22T08:20:00Z")]), [])

    def test_one_line_does_not_grade_the_same_words_in_two_lanes(self):
        """Two lanes report the same file: each finding needs its line, and a line older
        than a lane's report grades nothing of that lane."""
        backend = comment("<!-- review:backend -->\n### 🟡 Warning (should fix)\n- `src/order/service.rs:40` the total is computed twice\n",
                          "2026-11-22T08:00:00Z")
        arch = comment("<!-- review:arch -->\n### 🟡 Warning (should fix)\n- `src/order/service.rs:40` the total is computed twice\n",
                       "2026-11-22T08:30:00Z")
        words = "`src/order/service.rs:40` the total is c"
        one = "- (a) reviewer-backend `src/order/service.rs:40` the total is computed twice — computed once"
        both = one + "\n- (c) reviewer-arch `src/order/service.rs:40` the total is computed twice — not a layer's matter"
        self.assertEqual(merge.ungraded_findings([backend, arch, comment(one, "2026-11-22T08:40:00Z")]), [("arch", words)])
        self.assertEqual(merge.ungraded_findings([backend, arch, comment(both, "2026-11-22T08:40:00Z")]), [])
        # Written between the two reports, the two lines can grade the older report only.
        self.assertEqual(merge.ungraded_findings([backend, arch, comment(both, "2026-11-22T08:10:00Z")]), [("arch", words)])

    def test_a_short_finding_does_not_take_the_line_of_a_longer_one(self):
        report = comment("<!-- review:backend -->\n### 🟡 Warning (should fix)\n- no test\n- no test of the refund\n",
                         "2026-11-22T08:00:00Z")
        grades = "- (a) no test of the refund: written\n- (c) no test — the rule asks for none"
        self.assertEqual(merge.ungraded_findings([report, comment(grades, "2026-11-22T08:20:00Z")]), [])

    def test_a_line_without_a_grade_or_older_than_the_report_does_not_count(self):
        quoted = 'ORD-401 — "becomes a live order again" us and ORD-401 — "real" is overloaded in one sen'
        for grades in (comment(quoted, "2026-11-07T08:20:00Z"),            # no (a), (b) or (c)
                       comment(f"(a) {quoted}", "2026-11-07T08:00:00Z")):  # before the report
            self.assertEqual(len(merge.ungraded_findings([comment(SPEC_LANE, "2026-11-07T08:09:39Z"), grades])), 2)

    def test_the_newest_report_of_a_lane_is_the_one_graded(self):
        clean = "<!-- review:backend -->\n## reviewer-backend — 3 files reviewed\n\n✅ No issues found.\n"
        self.assertEqual(merge.ungraded_findings([
            comment(BACKEND_LANE, "2026-11-07T08:00:00Z"),
            comment(clean, "2026-11-07T08:30:00Z"),
        ]), [])
        # A finding graded "clean" that the next round raises again needs its grade again.
        graded = comment("(c) Line 42: an amount held as `f64` → an in: not ours", "2026-11-07T08:10:00Z")
        again = comment(BACKEND_LANE, "2026-11-07T08:30:00Z")
        self.assertEqual(len(merge.ungraded_findings([comment(BACKEND_LANE, "2026-11-07T08:00:00Z"), graded, again])), 1)

    def test_a_grade_or_a_report_from_another_account_is_ignored(self):
        """Anyone can comment on a public repository's pull request."""
        report = comment(BACKEND_LANE, "2026-11-07T08:00:00Z", "github-actions[bot]", None)
        grade = "(c) Line 42: an amount held as `f64` → an in: not ours"
        clean = "<!-- review:backend -->\n## reviewer-backend — 3 files reviewed\n\n✅ No issues found.\n"
        # On a public repository every account reads; `none` is a private one's stranger.
        for login, permission in (("passer-by", "read"), ("triager", "read"), ("stranger", "none"), ("unread", None), ("other[bot]", None)):
            for forged in (grade, clean):
                self.assertEqual(len(merge.ungraded_findings([report, comment(forged, "2026-11-07T08:30:00Z", login, permission)])), 1, (login, forged))
        for login, permission in (("acme-owner", "admin"), ("acme-dev", "write"), ("github-actions[bot]", None)):
            self.assertEqual(merge.ungraded_findings([report, comment(grade, "2026-11-07T08:30:00Z", login, permission)]), [], login)
        unsigned = {"body": grade, "created_at": "2026-11-07T08:30:00Z", "updated_at": "2026-11-07T08:30:00Z"}
        self.assertEqual(len(merge.ungraded_findings([report, unsigned])), 1)

    def test_a_grade_counts_by_the_account_s_permission_not_its_association(self):
        """A member whose membership of the organisation is private reads as CONTRIBUTOR to
        a workflow's token: what the repository lets the account do decides, not that."""
        report = comment(BACKEND_LANE, "2026-11-07T08:00:00Z", "github-actions[bot]", None)
        grade = "(c) Line 42: an amount held as `f64` → an in: not ours"
        writer = {**comment(grade, "2026-11-07T08:30:00Z", "acme-owner", "write"), "author_association": "CONTRIBUTOR"}
        reader = {**comment(grade, "2026-11-07T08:30:00Z", "past-author", "read"), "author_association": "CONTRIBUTOR"}
        member = {**comment(grade, "2026-11-07T08:30:00Z", "acme-reader", "read"), "author_association": "MEMBER"}
        self.assertEqual(merge.ungraded_findings([report, writer]), [])
        self.assertEqual(len(merge.ungraded_findings([report, reader])), 1)
        self.assertEqual(len(merge.ungraded_findings([report, member])), 1)

    def test_each_account_s_permission_is_asked_once_and_no_bot_s(self):
        at = "2026-11-07T08:00:00Z"
        raw = [{"body": "x", "created_at": at, "updated_at": at, "login": login}
               for login in ("github-actions[bot]", "acme-owner", "passer-by", "acme-owner", "dependabot[bot]")]
        raw.append({"body": "unsigned", "created_at": at, "updated_at": at})
        asked = []
        def ask(login):
            asked.append(login)
            return {"acme-owner": "admin", "passer-by": "read"}[login]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            read = merge.with_permissions(raw, ask)
        self.assertEqual(asked, ["acme-owner", "passer-by"])
        self.assertEqual([c["permission"] for c in read], [None, "admin", "read", "admin", None, None])
        self.assertEqual(err.getvalue(), "")

    def test_an_account_whose_permission_was_not_given_is_named(self):
        at = "2026-11-07T08:00:00Z"
        with contextlib.redirect_stderr(io.StringIO()) as err:
            read = merge.with_permissions([{"body": "x", "created_at": at, "login": "acme-owner"}], lambda login: None)
        self.assertIsNone(read[0]["permission"])
        self.assertIn("The permission of acme-owner on the repository could not be read", err.getvalue())

    def test_the_permission_is_read_with_one_exact_command(self):
        answers = iter([subprocess.CompletedProcess([], 0, stdout="write\n", stderr=""),
                        subprocess.CompletedProcess([], 1, stdout="", stderr="HTTP 404"),
                        subprocess.CompletedProcess([], 0, stdout="", stderr="")])
        with unittest.mock.patch.object(merge.subprocess, "run", side_effect=lambda *a, **k: next(answers)) as run:
            self.assertEqual(merge.permission_of("acme-owner"), "write")
            self.assertIsNone(merge.permission_of("nobody"))
            self.assertIsNone(merge.permission_of("silent"))
        self.assertEqual(run.call_args_list[0].args[0], [
            "gh", "api", "repos/{owner}/{repo}/collaborators/acme-owner/permission", "--jq", ".permission",
        ])
        with unittest.mock.patch.object(merge.subprocess, "run", side_effect=subprocess.TimeoutExpired("gh", 30)):
            self.assertIsNone(merge.permission_of("acme-owner"))

    def test_a_sticky_comment_edited_after_the_grade_needs_it_again(self):
        sticky = {**comment(BACKEND_LANE, "2026-11-07T08:00:00Z"), "updated_at": "2026-11-07T08:30:00Z"}
        graded = comment("(a) Line 42: an amount held as `f64` → an in", "2026-11-07T08:10:00Z")
        self.assertEqual(len(merge.ungraded_findings([sticky, graded])), 1)

    def test_the_merge_is_refused_and_each_finding_printed(self):
        answer = subprocess.CompletedProcess([], 0, stdout=json.dumps(comment(SPEC_LANE, "2026-11-07T08:09:39Z")) + "\n", stderr="")
        err = io.StringIO()
        with (
            unittest.mock.patch.object(merge, "gh", return_value=answer) as gh,
            unittest.mock.patch.object(merge, "permission_of", return_value="admin") as permission,
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit),
        ):
            merge.ensure_findings_graded(7)
        self.assertEqual(gh.call_args.args[:3], ("api", "repos/{owner}/{repo}/issues/7/comments", "--paginate"))
        self.assertEqual(gh.call_args.args[-1], ".[] | {body, created_at, updated_at, login: .user.login} | @json")
        permission.assert_called_once_with("acme-owner")
        self.assertIn('reviewer-spec: ORD-401 — "real" is overloaded in one se', err.getvalue())
        self.assertIn("gh pr comment 7 --body-file", err.getvalue())

    def test_comments_that_cannot_be_read_refuse(self):
        answer = subprocess.CompletedProcess([], 1, stdout="", stderr="HTTP 502")
        with (
            unittest.mock.patch.object(merge, "gh", return_value=answer),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            merge.ensure_findings_graded(7)


class RulesValidated(unittest.TestCase):
    """A rule or an ADR the branch creates or removes lands only when the pull request's
    body says the owner validated it (loop § 2)."""

    BODY = "Closes #12.\n\n- B45 and `013-use-cases-take-services.md`: validated by the owner, #12\n- Not a finding (1 line): Validated, #12\n"

    def guard(self, keys: str, body: str = "", listing: int = 0, read: int = 0):
        listed = subprocess.CompletedProcess([], listing, stdout=keys, stderr="settings unreadable" if listing else "")
        answer = subprocess.CompletedProcess([], read, stdout=body, stderr="HTTP 502" if read else "")
        err = io.StringIO()
        with (
            unittest.mock.patch.object(merge.subprocess, "run", return_value=listed) as run,
            unittest.mock.patch.object(merge, "gh", return_value=answer) as gh,
            contextlib.redirect_stderr(err),
        ):
            try:
                merge.ensure_rules_validated(7, "main")
                refused = False
            except SystemExit:
                refused = True
        return refused, err.getvalue(), run, gh

    def test_a_branch_that_creates_and_removes_nothing_is_not_asked_and_github_is_not_read(self):
        refused, _, run, gh = self.guard("")
        self.assertFalse(refused)
        self.assertEqual(run.call_args.args[0][1:], [str(merge.VIEW), "rules", "--since", "main", "--keys"])
        self.assertEqual(merge.VIEW, Path(merge.__file__).resolve().parents[3] / "proposal-view/proposal-view.py")
        self.assertTrue(merge.VIEW.is_file())
        gh.assert_not_called()

    def test_each_key_has_a_line_of_the_body_with_validated_and_an_issue(self):
        refused, said, _, gh = self.guard("B45\n013-use-cases-take-services.md\nnot a finding\n", self.BODY)
        self.assertFalse(refused, said)
        gh.assert_called_once_with("pr", "view", "7", "--json", "body", "--jq", ".body")
        self.assertIn("the owner validated B45, 013-use-cases-take-services.md, not a finding", said)

    def test_a_key_the_body_does_not_validate_refuses_the_merge_and_is_named(self):
        refused, said, _, _ = self.guard("B45\nF12\nnot a finding\n", "Closes #12.\n\n- B45: validated, #12\n- F12 is removed (#12)\n")
        self.assertTrue(refused)
        self.assertIn("PR #7 creates or removes a rule or an ADR its body does not say the owner validated: F12, not a finding.", said)
        self.assertIn(f"python3 {merge.VIEW} rules --since main --out <page>", said)
        self.assertIn("gh pr edit 7 --body-file <the body's file>", said)

    def test_a_line_counts_only_with_the_whole_key_the_word_and_a_number(self):
        keys = ["B4", "F12", "not a finding"]
        self.assertEqual(merge.unvalidated(keys, "B45: validated, #12"), keys)                    # B4 is not B45
        self.assertEqual(merge.unvalidated(keys, "B4 validated by the owner"), keys)              # no issue
        self.assertEqual(merge.unvalidated(keys, "B4, F12: see #12"), keys)                       # no `validated`
        self.assertEqual(merge.unvalidated(keys, "B4, F12, not a finding: not validated yet, see #12"), keys)
        self.assertEqual(merge.unvalidated(keys, "B4: validated, #12\nF12: isn't validated, #12\nnot a finding: never validated (#12)"), ["F12", "not a finding"])
        self.assertEqual(merge.unvalidated(keys, "b4 validated #12"), ["B4", "F12", "not a finding"])  # an ID keeps its case
        self.assertEqual(merge.unvalidated(keys, "B4, F12 and one Not a finding line: validated (#12)"), [])
        self.assertEqual(merge.unvalidated(keys, "B4: validated #12\nF12: Validated, #3"), ["not a finding"])

    def test_a_not_a_finding_line_added_after_the_yes_has_its_own_key_and_is_refused(self):
        body = "B45: validated, #12\nnot a finding 3ae446: validated, #12\n"
        self.assertEqual(merge.unvalidated(["B45", "not a finding 3ae446"], body), [])
        self.assertEqual(merge.unvalidated(["B45", "not a finding 3ae446", "not a finding 2c6cd2"], body), ["not a finding 2c6cd2"])
        self.assertEqual(merge.unvalidated(["not a finding 3ae446", "not a finding 2c6cd2"], "Not a finding 3ae446 and 2c6cd2: validated, #12"),
                         ["not a finding 2c6cd2"])  # each key whole

    def test_a_key_s_own_words_neither_deny_nor_validate(self):
        keys = ["014-no-orm.md", "012-input-is-validated.md", "015-never-without-a-test.md"]
        self.assertEqual(merge.unvalidated(keys, "`014-no-orm.md`: validated, #12\n012-input-is-validated.md, see #12\n"
                                                 "- 015-never-without-a-test.md: validated by the owner (#12)"), ["012-input-is-validated.md"])
        self.assertEqual(merge.unvalidated(keys, "014-no-orm.md and 012-input-is-validated.md: validated, #12\n015-never-without-a-test.md: not validated, #12"),
                         ["015-never-without-a-test.md"])

    def test_on_the_merge_path_a_key_not_validated_stops_before_github_merges(self):
        listed = subprocess.CompletedProcess([], 0, stdout="B45\n", stderr="")
        body = subprocess.CompletedProcess([], 0, stdout="Closes #12.\n", stderr="")
        with (
            unittest.mock.patch.object(merge, "ensure_checks_green", return_value=(7, "abc1234")) as green,
            unittest.mock.patch.object(merge, "ensure_findings_graded") as graded,
            unittest.mock.patch.object(merge.subprocess, "run", return_value=listed),
            unittest.mock.patch.object(merge, "gh", return_value=body) as gh,
            unittest.mock.patch.object(merge, "merge_method", return_value=["--rebase"]),
            unittest.mock.patch.object(merge, "ensure_target_not_red") as state,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                merge.land_guarded("work", "main", "def5678", "abc1234", {})
            green.assert_called_once_with("work", "main", "def5678", "abc1234", {})
            graded.assert_called_once_with(7)
            self.assertEqual([call.args[:2] for call in gh.call_args_list], [("pr", "view")])  # no `gh pr merge`
            gh.reset_mock()
            gh.return_value = subprocess.CompletedProcess([], 0, stdout="Closes #12.\n\nB45: validated, #12\n", stderr="")
            self.assertEqual(merge.land_guarded("work", "main", "def5678", "abc1234", {}), 7)
            self.assertEqual([call.args for call in gh.call_args_list],
                             [("pr", "view", "7", "--json", "body", "--jq", ".body"), ("pr", "merge", "7", "--rebase", "--match-head-commit", "abc1234")])
            state.assert_called_once_with(7, "main")

    def test_what_cannot_be_read_refuses(self):
        refused, said, _, gh = self.guard("", listing=1)
        self.assertTrue(refused)
        self.assertIn("settings unreadable", said)
        gh.assert_not_called()
        refused, said, _, _ = self.guard("B45\n", read=1)
        self.assertTrue(refused)
        self.assertIn("Could not read the body of PR #7", said)


class RedTarget(unittest.TestCase):
    """`main-state.py` answers; what merge.py does of its answer, up to the merge command."""

    def land(self, code, said=""):
        answer = subprocess.CompletedProcess([], code, stdout="", stderr=said)
        err = io.StringIO()
        with (
            unittest.mock.patch.object(merge, "ensure_checks_green", return_value=(7, "abc1234")),
            unittest.mock.patch.object(merge, "ensure_findings_graded"),
            unittest.mock.patch.object(merge, "ensure_rules_validated"),
            unittest.mock.patch.object(merge, "merge_method", return_value=["--rebase"]),
            unittest.mock.patch.object(merge.subprocess, "run", return_value=answer) as run,
            unittest.mock.patch.object(merge, "gh", return_value=subprocess.CompletedProcess([], 0, "", "")) as gh,
            contextlib.redirect_stderr(err),
        ):
            try:
                merge.land_guarded("work", "main", "def5678", "abc1234", {})
            except SystemExit as stop:
                self.assertEqual(stop.code, 1)
        self.assertTrue(merge.STATE.is_file())
        self.assertEqual(run.call_args.args[0][1:], [str(merge.STATE), "--branch", "main", "--fixed-by", "7"])
        return [call.args for call in gh.call_args_list], err.getvalue()

    def test_a_green_target_or_its_fix_merges(self):
        self.assertEqual(self.land(0)[0], [("pr", "merge", "7", "--rebase", "--match-head-commit", "abc1234")])

    def test_a_red_or_unreadable_target_stops_before_github_merges(self):
        for code in (1, 2):
            calls, said = self.land(code, "main is red: Quality\nfix the cause\n")
            self.assertEqual(calls, [])
            self.assertIn("main is red: Quality", said)
            self.assertIn("fix the cause", said)


class Settings(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def write(self, data):
        (self.root / ".claude").mkdir(exist_ok=True)
        (self.root / ".claude" / "daneel.json").write_text(json.dumps(data), encoding="utf-8")

    def test_a_project_without_the_file_takes_the_defaults(self):
        self.assertEqual(merge.settings(self.root), merge.SETTINGS)

    def test_a_project_sets_its_own_keys_and_the_others_are_left_to_their_skills(self):
        self.write({"run-entry": {"record_paths": ["docs/"], "recipes": {"harness": "h"}}, "flow-audit": {"x": 1}})
        self.assertEqual(merge.settings(self.root), {"record_paths": ["docs/"]})

    def test_an_unknown_key_is_refused_as_every_script_refuses_one(self):
        self.write({"run-entry": {"land": "push"}})
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            merge.settings(self.root)


if __name__ == "__main__":
    unittest.main()

"""Tests for run-batch's clean-scratch.py, on invented scratchpads in a temporary folder."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "plugins/app/skills/run-batch/scripts/clean-scratch.py"


class CleanScratch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.pad, self.project = self.top / f"claude-{os.getuid()}/s1/scratchpad", self.top / "project"
        self.pad.mkdir(parents=True)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                    "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        self.repository(self.project)

    def git(self, cwd, *args):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=self.env)

    def repository(self, path):
        path.mkdir(parents=True)
        self.git(path, "init", "-q", "-b", "main")
        (path / "a").write_text("x", encoding="utf-8")
        self.git(path, "add", "-A")
        self.git(path, "commit", "-q", "-m", "one")
        return path

    def clone(self, name, source=None):
        path = self.pad / name
        path.parent.mkdir(parents=True, exist_ok=True)
        self.git(self.top, "clone", "-q", str(source or self.project), str(path))
        return path

    def clean(self, code, *args, pad=None, cwd=None):
        done = subprocess.run([sys.executable, str(SCRIPT), str(pad or self.pad), *map(str, args)], cwd=cwd or self.project,
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout.splitlines() or done.stderr.splitlines()

    def test_all_it_holds_goes_and_the_folder_stays(self):
        (self.pad / "target/debug").mkdir(parents=True)
        (self.pad / "target/debug/app").write_text("x", encoding="utf-8")
        (self.pad / "page.html").write_text("x", encoding="utf-8")
        (self.pad / "link").symlink_to(self.project)
        self.clone("spec")
        self.repository(self.pad / "trial")                    # made here, no remote
        self.git(self.pad / "trial", "commit", "-q", "--allow-empty", "-m", "two")
        self.git(self.pad, "init", "-q", "--bare", "origin.git")
        self.clone("of-a-trial", self.pad / "trial")           # its remote goes too
        (self.pad / "of-a-trial/b").write_text("x", encoding="utf-8")
        read_only = self.pad / "cache/held"
        read_only.mkdir(parents=True)
        (read_only / "x").write_text("x", encoding="utf-8")
        read_only.chmod(0o500)
        self.git(self.pad, "clone", "-q", "--sparse", str(self.project), "sparse")
        used = self.clone("used")                              # settings git and a person write
        self.git(used, "checkout", "-q", "-b", "x/y.z", "--track", "origin/main")
        for name, value in (("user.email", "t@t"), ("core.hooksPath", ".githooks"), ("lfs.repositoryformatversion", "0")):
            self.git(used, "config", name, value)
        self.git(used, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(self.project), "sub")
        self.git(used, "rm", "-q", "-r", "--cached", "sub", ".gitmodules")
        shutil.rmtree(used / "sub")
        (used / ".gitmodules").unlink()
        self.assertEqual(self.clean(0), ["the scratchpad is emptied"])
        self.assertEqual(list(self.pad.iterdir()), [])
        self.assertTrue((self.project / "a").exists())

    def test_work_that_exists_nowhere_else_stays(self):
        changed, new, ahead, detached, stashed = (self.clone(f"deep/{name}") for name in ("changed", "new", "ahead", "detached", "stashed"))
        (changed / "a").write_text("y", encoding="utf-8")
        (new / "b").write_text("y", encoding="utf-8")
        self.git(ahead, "commit", "-q", "--allow-empty", "-m", "two")
        self.git(detached, "checkout", "-q", "--detach")
        self.git(detached, "commit", "-q", "--allow-empty", "-m", "two")
        (stashed / "a").write_text("y", encoding="utf-8")
        self.git(stashed, "stash", "-q")
        tree = self.pad / "deep/tree"
        self.git(self.project, "worktree", "add", "-q", str(tree))
        broken = self.clone("deep/broken")
        (broken / ".git/HEAD").unlink()
        (self.pad / "deep/build").write_text("x", encoding="utf-8")
        said = self.clean(3)
        for path, why in ((changed, "uncommitted work"), (new, "uncommitted work"), (ahead, "a commit its remote lacks"), (detached, "a commit its remote lacks"),
                          (stashed, "a stash"), (tree, "a worktree of a repository outside the scratchpad"), (broken, "git cannot read it: ")):
            self.assertTrue(any(line.startswith(f"left: {path}: {why}") for line in said), (path, said))
        self.assertEqual(len(said), 8)
        self.assertEqual(sorted(path.name for path in (self.pad / "deep").iterdir()), ["ahead", "broken", "changed", "detached", "new", "stashed", "tree"])
        self.assertEqual((new / "b").read_text(encoding="utf-8"), "y")

    def test_a_worktree_of_a_clone_made_here_keeps_its_work_and_the_clone(self):
        for name, work in (("edited", lambda tree: (tree / "a").write_text("y", encoding="utf-8")),
                           ("detached", lambda tree: self.git(tree, "commit", "-q", "--allow-empty", "-m", "two"))):
            clone, tree = self.clone(f"{name}/clone"), self.pad / name / "tree"
            self.git(clone, "worktree", "add", "-q", "--detach", str(tree))
            work(tree)
        idle = self.clone("idle/clone")
        self.git(idle, "worktree", "add", "-q", "--detach", str(self.pad / "idle/tree"))
        self.assertEqual(self.clean(3), [f"left: {self.pad}/detached/tree: a commit its remote lacks", f"left: {self.pad}/edited/tree: uncommitted work",
                                         "the scratchpad is emptied, all but that"])
        self.assertEqual(sorted(str(path.relative_to(self.pad)) for path in self.pad.glob("*/*")), ["detached/clone", "detached/tree", "edited/clone", "edited/tree"])
        self.git(self.pad / "detached/tree", "log", "-1")  # its commits are still read

    def test_a_clone_inside_another_repository_is_checked_too(self):
        outer = self.repository(self.pad / "trial")
        inner = self.clone("trial/deep/inner")
        self.git(inner, "commit", "-q", "--allow-empty", "-m", "two")
        self.assertEqual(self.clean(3)[0], f"left: {inner}: a commit its remote lacks")
        self.assertEqual((inner.exists(), (outer / "a").exists()), (True, False))

    def test_a_scratchpad_that_is_itself_a_clone_with_work_is_left_whole(self):
        self.git(self.pad, "clone", "-q", str(self.project), ".")
        (self.pad / "b").write_text("x", encoding="utf-8")
        self.assertEqual(self.clean(3)[0], f"left: {self.pad}: uncommitted work")
        self.assertTrue((self.pad / "a").exists() and (self.pad / "b").exists())

    def test_untracked_work_is_seen_whatever_the_user_s_settings(self):
        clone = self.clone("spec")
        (self.top / "gitconfig").write_text("[status]\n\tshowUntrackedFiles = no\n[alias]\n\tx = status\n", encoding="utf-8")
        self.env["GIT_CONFIG_GLOBAL"] = str(self.top / "gitconfig")
        (clone / "b").write_text("x", encoding="utf-8")
        self.assertEqual(self.clean(3)[0], f"left: {clone}: uncommitted work")

    def test_a_clone_of_a_clone_made_here_keeps_its_work(self):
        first = self.clone("first")
        second = self.clone("second", first)
        self.git(second, "commit", "-q", "--allow-empty", "-m", "two")
        self.assertEqual(self.clean(3), [f"left: {second}: a commit its remote lacks", "the scratchpad is emptied, all but that"])
        self.assertEqual(list(self.pad.iterdir()), [second])
        self.assertEqual(self.clean(3)[0], f"left: {second}: a commit its remote lacks")  # its remote is gone

    def test_a_bare_repository_with_a_remote_stays(self):
        self.git(self.pad, "clone", "-q", "--bare", str(self.project), "held.git")
        clone = self.clone("clone", self.pad / "held.git")
        self.git(clone, "commit", "-q", "--allow-empty", "-m", "two")
        self.git(clone, "push", "-q", "origin", "main")
        self.assertEqual(self.clean(3)[0], f"left: {self.pad}/held.git: a bare repository, which cannot tell a commit its remote lacks")
        self.assertEqual([path.name for path in self.pad.iterdir()], ["held.git"])

    def test_a_repository_with_no_remote_inside_a_clone_stays(self):
        clone = self.clone("spec")
        inner = self.repository(clone / "held")
        self.git(clone, "add", "held")  # a gitlink: the clone's state does not show its files
        self.git(clone, "commit", "-q", "-m", "two")
        self.git(clone, "update-ref", "refs/remotes/origin/main", "HEAD")
        (inner / "a").write_text("y", encoding="utf-8")
        self.assertEqual(self.clean(3), [f"left: {inner}: uncommitted work", "the scratchpad is emptied, all but that"])
        self.assertEqual((inner / "a").read_text(encoding="utf-8"), "y")

    def test_a_commit_only_a_tag_reaches_stays(self):
        clone = self.clone("spec")
        self.git(clone, "commit", "-q", "--allow-empty", "-m", "two")
        self.git(clone, "tag", "kept")
        self.git(clone, "reset", "-q", "--hard", "origin/main")
        self.assertEqual(self.clean(3)[0], f"left: {clone}: a commit its remote lacks")

    def test_a_broken_clone_inside_a_trial_stays(self):
        self.repository(self.pad / "trial")
        broken = self.clone("trial/broken")
        (broken / ".git/HEAD").unlink()
        self.assertTrue(self.clean(3)[0].startswith(f"left: {broken}: git cannot read it: "))
        self.assertTrue((broken / "a").exists())

    def test_a_repository_with_a_worktree_outside_stays(self):
        clone, trial = self.clone("spec"), self.repository(self.pad / "trial")
        for name, repository in (("a", clone), ("b", trial)):
            self.git(repository, "worktree", "add", "-q", "--detach", str(self.top / name))
        self.git(self.clone("gone"), "worktree", "add", "-q", "--detach", str(self.top / "c"))
        shutil.rmtree(self.top / "c")
        self.assertEqual(self.clean(3), [f"left: {clone}: a worktree of it is outside the scratchpad", f"left: {trial}: a worktree of it is outside the scratchpad",
                                         "the scratchpad is emptied, all but that"])
        self.git(self.top / "a", "status")

    def test_a_submodule_with_a_worktree_outside_stays(self):
        outer = self.repository(self.pad / "trial")
        self.git(outer, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(self.project), "sub")
        self.git(outer / "sub", "worktree", "add", "-q", "--detach", str(self.top / "a"))
        self.assertEqual(self.clean(3)[0], f"left: {outer}/sub: a worktree of it is outside the scratchpad")
        self.git(self.top / "a", "status")

    def test_no_command_a_repository_names_is_run(self):
        ran = self.top / "ran"
        command = self.top / "command"
        command.write_text(f"#!/bin/sh\ntouch '{ran}'\ncat\n", encoding="utf-8")
        command.chmod(0o755)
        watched, filtered = self.clone("watched"), self.clone("filtered")
        self.git(watched, "config", "core.fsmonitor", str(command))
        (filtered / ".git/info/attributes").write_text("* filter=x\n", encoding="utf-8")
        self.git(filtered, "config", "filter.x.clean", str(command))
        (filtered / "a").write_text("y", encoding="utf-8")
        hooked = self.clone("hooked")
        shutil.copy(command, hooked / ".git/hooks/post-index-change")
        placed = self.clone("placed")
        (placed / ".git/own").mkdir()
        shutil.copy(command, placed / ".git/own/post-index-change")
        self.git(placed, "config", "core.hooksPath", str(placed / ".git/own"))
        os.utime(placed / "a", (1, 1))
        os.utime(hooked / "a", (1, 1))  # `status` writes the index again, which calls the hook
        partial = self.pad / "partial"
        self.git(self.project, "config", "uploadpack.allowFilter", "true")
        self.git(self.top, "clone", "-q", "--no-checkout", "--filter=tree:0", f"file://{self.project}", str(partial))
        self.git(partial, "config", "remote.origin.uploadpack", f"touch '{ran}'; false")
        signed = self.clone("signed")
        tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=signed, check=True, capture_output=True, text=True).stdout.strip()
        commit = f"tree {tree}\nauthor t <t@t> 1 +0000\ncommitter t <t@t> 1 +0000\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\nWIP\n"
        stash = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"], cwd=signed, input=commit, check=True, capture_output=True, text=True).stdout.strip()
        self.git(signed, "update-ref", "--create-reflog", "-m", "WIP", "refs/stash", stash)
        # The user's own settings: `git log`, which `git stash list` calls, would check the signature.
        (self.top / "gitconfig").write_text(f"[log]\n\tshowSignature = true\n[gpg]\n\tprogram = {command}\n", encoding="utf-8")
        self.env["GIT_CONFIG_GLOBAL"] = str(self.top / "gitconfig")
        parent = self.clone("parent")
        self.git(parent, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(self.project), "sub")
        self.git(parent, "commit", "-q", "-m", "two")
        self.git(parent / "sub", "config", "core.fsmonitor", str(command))
        later = self.clone("later")  # a hook in the settings, from git 2.54
        self.git(later, "config", "hook.x.command", str(command))
        said = [line for line in self.clean(3) if line != f"left: {parent}: a commit its remote lacks"]
        why = "and its state is read only with those git writes itself"
        self.assertCountEqual(said, [*(f"left: {path}: its settings hold {name}, {why}" for path, name in (
            (filtered, "filter.x.clean"), (later, "hook.x.command"), (partial, "remote.origin.promisor"), (parent / "sub", "core.fsmonitor"))),
            f"left: {signed}: a stash", f"left: {watched}: its settings hold core.fsmonitor, {why}",
            "the scratchpad is emptied, all but that"])
        self.assertFalse(ran.exists())

    def test_what_keep_names_stays(self):
        (self.pad / "pages").mkdir()
        for name in ("page.html", "other.html"):
            (self.pad / "pages" / name).write_text("x", encoding="utf-8")
        self.assertEqual(self.clean(0, "--keep", self.pad / "pages/page.html"), ["the scratchpad is emptied"])
        self.assertEqual([path.name for path in self.pad.rglob("*")], ["pages", "page.html"])

    def test_a_path_that_is_no_scratchpad_is_refused_and_nothing_goes(self):
        (self.pad / "a").write_text("x", encoding="utf-8")
        link = self.top / "s2/scratchpad"
        link.parent.mkdir()
        (self.project / "scratchpad").mkdir()
        (self.top / "scratchpad").mkdir()
        link.symlink_to(self.pad)
        for pad in (self.project, self.top, self.project / "scratchpad", link, self.top / "s3/scratchpad", self.top / "scratchpad", self.pad.relative_to(self.top)):
            self.assertEqual(self.clean(1, pad=pad, cwd=self.top), [f"clean-scratch: {pad} is not a session's scratchpad"])
        self.assertIn("not from the scratchpad", self.clean(1, cwd=self.pad)[0])
        self.assertTrue((self.pad / "a").exists() and (self.project / "a").exists())


if __name__ == "__main__":
    unittest.main()

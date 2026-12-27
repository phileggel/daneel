"""flow's guard.py, the `PreToolUse` hook: what the agent never does is refused before it
runs (method § 4), and what it does every day passes."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "plugins/flow/scripts/guard.py"
HOOKS = Path(__file__).resolve().parents[1] / "plugins/flow/hooks/hooks.json"
_SAVED_GIT_ENV: dict[str, str] = {}


def setUpModule():
    for key in [k for k in os.environ if k.startswith("GIT_")]:
        _SAVED_GIT_ENV[key] = os.environ.pop(key)


def tearDownModule():
    os.environ.update(_SAVED_GIT_ENV)


def run(call: dict | str) -> subprocess.CompletedProcess:
    text = call if isinstance(call, str) else json.dumps(call)
    return subprocess.run([sys.executable, str(GUARD)], input=text, capture_output=True, text=True)


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.repo = Path(cls.folder.name)
        for args in (["init", "-q", "-b", "main"], ["config", "user.email", "a@example.com"],
                     ["config", "user.name", "a"], ["commit", "-q", "--allow-empty", "-m", "start"],
                     ["branch", "feat/12-thing"]):
            subprocess.run(["git", "-C", str(cls.repo), *args], check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def on(self, branch: str) -> None:
        subprocess.run(["git", "-C", str(self.repo), "switch", "-q", branch], check=True)

    def bash(self, command: str) -> subprocess.CompletedProcess:
        return run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.repo)})

    def assert_refused(self, command: str) -> None:
        result = self.bash(command)
        self.assertEqual(result.returncode, 2, f"{command}: {result.stderr}")
        self.assertIn("guard", result.stderr)

    def assert_allowed(self, command: str) -> None:
        result = self.bash(command)
        self.assertEqual(result.returncode, 0, f"{command}: {result.stderr}")

    def test_a_hook_is_never_bypassed(self):
        for command in ("git commit --no-verify -m x", "git commit -n -m x", "git commit -nm x",
                        "git push --no-verify", "git -c core.hooksPath=/dev/null commit -m x",
                        "git rebase --no-verify main"):
            self.assert_refused(command)

    def test_the_hooks_path_is_set_only_to_the_checkout_s_own_folder(self):
        for name in (".githooks", "empty", "src", "tools/hooks"):
            (self.repo / name).mkdir(parents=True, exist_ok=True)
        (self.repo / "src/main.ts").write_text("")
        (self.repo / "tools/hooks/pre-commit").write_text("#!/bin/sh\n")
        (self.repo / ".githooks/pre-commit").write_text("#!/bin/sh\n")
        for command in ("git config core.hooksPath /dev/null", "git config --local core.hookspath nowhere", "git config core.hooksPath empty", "git config core.hooksPath src",
                        "cd tools && git config core.hooksPath hooks", "git config --global core.hooksPath .githooks", "git config --system core.hooksPath .githooks",
                        "git config core.hooksPath ''", "git config core.hooksPath .git/hooks", "git config core.hooksPath ../elsewhere",
                        "git config --global core.hooksPath /tmp", "git config set core.hooksPath /dev/null",
                        "git config --unset core.hooksPath", "git config unset core.hooksPath", "git add . && git config core.hooksPath /dev/null"):
            self.assert_refused(command)
        for command in ("git config core.hooksPath .githooks", "cd tools && git config core.hooksPath .githooks", "git config --local core.hooksPath ./.githooks", "git config set core.hooksPath .githooks",
                        "git config core.hooksPath", "git config --get core.hooksPath", "git config get core.hooksPath",
                        "git config user.name core.hooksPath", "git config --list"):
            self.assert_allowed(command)

    def test_a_folder_with_any_one_of_git_s_client_hooks_is_a_hooks_folder(self):
        for hook in ("post-commit", "post-rewrite", "applypatch-msg", "pre-auto-gc", "p4-pre-submit"):
            (self.repo / f"only-{hook}").mkdir()
            (self.repo / f"only-{hook}" / hook).write_text("#!/bin/sh\n")
            self.assert_allowed(f"git config core.hooksPath only-{hook}")

    def test_the_refusal_of_a_hooks_folder_says_what_is_accepted(self):
        self.assertIn("by its path from the root (`.githooks`), with no `--global`",
                      self.bash(f"git config core.hooksPath {self.repo}/.githooks").stderr)

    def test_a_commit_s_own_options_pass(self):
        for command in ("git commit -m 'fix: no n here'", "git commit -am x", "git commit -m -n",
                        "git commit --fixup abc123", "git commit -F body.txt"):
            self.assert_allowed(command)

    def test_main_is_never_pushed(self):
        self.on("feat/12-thing")
        for command in ("git push origin main", "git push origin HEAD:main",
                        "git push origin feat/12-thing:refs/heads/main", "git push --all origin",
                        "git push --mirror origin"):
            self.assert_refused(command)

    def test_gh_api_neither_moves_main_nor_publishes_a_release(self):
        for command in ("gh api -X PATCH repos/acme/app/git/refs/heads/main -f sha=abc", "gh api repos/acme/app/git/refs/heads/main -f sha=abc",
                        "gh api --method=PATCH /repos/{owner}/{repo}/git/refs/heads/main --input body.json",
                        "gh api -XDELETE https://api.github.com/repos/acme/app/git/refs/heads/main",
                        "gh api -X PATCH repos/acme/app/releases/1 -F draft=false", "gh api repos/acme/app/releases/1 -X PATCH -fdraft=false",
                        "gh api -X PATCH repos/acme/app/releases/$ID -F draft=false", "gh api repos/acme/app/releases -f tag_name=v1", "gh api repos/acme/app/releases -f tag_name=v1 -F draft=false"):
            self.assert_refused(command)

    def test_every_other_gh_api_call_passes(self):
        for command in ("gh api repos/acme/app/git/refs/heads/main", "gh api -X GET repos/acme/app/releases -f per_page=5",
                        "gh api repos/acme/app/releases/1 --jq .draft", "gh api -X PATCH repos/acme/app/releases/1 -f body=notes",
                        "gh api repos/acme/app/releases -f tag_name=v1 -F draft=true", "gh api repos/acme/app/releases/generate-notes -f tag_name=v1",
                        "gh api -X DELETE repos/acme/app/releases/1", "gh api -X PATCH repos/acme/app/git/refs/heads/feat/main -f sha=abc",
                        "gh api graphql -f query='{viewer{login}}'", "gh api repos/acme/app/issues/1/comments -f body='draft=false'",
                        "gh api -X PUT repos/acme/app/rulesets/1 --input rules.json"):
            self.assert_allowed(command)

    def test_a_merge_past_the_required_checks_is_refused(self):
        self.assert_refused("gh pr merge 12 --squash --admin")
        self.assertIn("guard (flow): nothing merges past", self.bash("gh pr merge --admin 12").stderr)
        self.assert_allowed("gh pr merge 12 --squash")

    def test_a_push_from_main_is_refused_when_it_names_no_branch(self):
        self.on("main")
        try:
            for command in ("git push", "git push origin", "git push -u origin HEAD",
                            f"git -C {self.repo} push -u origin HEAD"):
                self.assert_refused(command)
        finally:
            self.on("feat/12-thing")

    def test_the_task_s_branch_and_a_tag_are_pushed(self):
        self.on("feat/12-thing")
        for command in ("git push -u origin HEAD", "git push", "git push origin feat/12-thing",
                        "git push origin v1.2.0", "git push origin batch/2026-12-04",
                        "git push -o ci.skip origin feat/12-thing"):
            self.assert_allowed(command)

    def test_the_agent_never_force_pushes(self):
        self.on("feat/12-thing")
        for command in ("git push --force", "git push -f origin feat/12-thing", "git push -uf origin HEAD",
                        "git push --force-with-lease origin HEAD", "git push origin +feat/12-thing"):
            self.assert_refused(command)

    def test_a_refused_command_in_a_chain_is_seen(self):
        self.on("feat/12-thing")
        for command in ("git add . && git push origin main", "git status; git commit --no-verify -m x",
                        "git add .\ngit push --force", "FOO=1 git push origin main",
                        "sudo git push origin main"):
            self.assert_refused(command)

    def test_a_release_is_only_ever_a_draft(self):
        for command in ("gh release create v1.0.0", "gh release create v1.0.0 --notes x",
                        "gh release create v1.0.0 --draft=false", "gh release edit v1.0.0 --draft=false"):
            self.assert_refused(command)
        for command in ("gh release create v1.0.0 --draft", "gh release create v1.0.0 -d --notes x",
                        "gh release edit v1.0.0 --notes-file n.md", "gh release view v1.0.0",
                        "gh pr create --body-file b.md"):
            self.assert_allowed(command)

    def test_the_settings_are_the_owner_s(self):
        for tool in ("Edit", "Write", "MultiEdit"):
            result = run({"tool_name": tool, "tool_input": {"file_path": f"{self.repo}/.claude/settings.json"}})
            self.assertEqual(result.returncode, 2, tool)
        for path in (".claude/settings.local.json", ".claude/daneel.json", "docs/settings.json"):
            result = run({"tool_name": "Write", "tool_input": {"file_path": f"{self.repo}/{path}"}})
            self.assertEqual(result.returncode, 0, path)

    def test_other_commands_and_tools_pass(self):
        for command in ("git status --short", "ls -la", "echo 'git push origin main'",
                        "python3 merge.py", "git log --oneline -3", "unclosed 'quote"):
            self.assert_allowed(command)
        self.assertEqual(run({"tool_name": "Read", "tool_input": {"file_path": "/x"}}).returncode, 0)

    def test_an_unreadable_call_does_not_block(self):
        result = run("not json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not be read", result.stderr)

    def test_the_hook_runs_the_guard_on_every_tool_it_reads(self):
        entry = json.loads(HOOKS.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]
        self.assertEqual(set(entry["matcher"].split("|")), {"Bash", "Edit", "Write", "MultiEdit"})
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/guard.py", entry["hooks"][0]["command"])


def checkout(folder: Path, changed: bool) -> Path:
    """A repository on `feat/12-thing`, two commits of `notes.md`; `changed`: an uncommitted edit of it."""
    folder.mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "a@example.com"], ["config", "user.name", "a"]):
        subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)
    for text in ("one\n", "two\n"):
        (folder / "notes.md").write_text(text, encoding="utf-8")
        subprocess.run(["git", "-C", str(folder), "add", "notes.md"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(folder), "commit", "-q", "-m", text.strip()], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(folder), "switch", "-q", "-c", "feat/12-thing"], check=True, capture_output=True)
    if changed:
        (folder / "notes.md").write_text("not committed\n", encoding="utf-8")
    return folder


class HardReset(unittest.TestCase):
    """A `git reset --hard <commit>` that would discard changes is refused; a discard that was meant passes."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.changed = checkout(Path(cls.folder.name) / "changed", changed=True)
        cls.clean = checkout(Path(cls.folder.name) / "clean", changed=False)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def bash(self, command: str, cwd: Path) -> subprocess.CompletedProcess:
        return run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)})

    def test_a_move_of_the_branch_over_a_changed_file_is_refused_and_names_the_safe_form(self):
        for command, commit in (("git reset --hard HEAD~1", "HEAD~1"), ("git reset -q --hard main", "main"),
                                ("git status; git reset --hard HEAD~1 && git log -1", "HEAD~1")):
            result = self.bash(command, self.changed)
            self.assertEqual(result.returncode, 2, command)
            self.assertIn(f"guard (flow): `git reset --hard {commit}` would discard the uncommitted changes of 1 tracked"
                          f" file(s) (notes.md): `git reset --keep {commit}` moves the branch and keeps them", result.stderr)
        self.assertEqual((self.changed / "notes.md").read_text(encoding="utf-8"), "not committed\n")

    def test_a_staged_change_counts_and_a_long_list_is_cut(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = checkout(Path(folder) / "many", changed=False)
            for at in range(7):
                (repo / f"new-{at}.md").write_text("x", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
            result = self.bash("git reset --hard HEAD~1", repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("7 tracked file(s) (new-0.md, new-1.md, new-2.md, new-3.md, new-4.md and 2 more)", result.stderr)

    def test_a_discard_that_was_meant_and_a_reset_that_keeps_the_changes_pass(self):
        for command in ("git reset --hard", "git reset --hard HEAD", "git reset -q --hard @", "git reset --keep HEAD~1",
                        "git reset --soft HEAD~1", "git reset HEAD~1", "git reset notes.md"):
            self.assertEqual(self.bash(command, self.changed).returncode, 0, command)

    def test_on_a_tree_with_nothing_changed_the_reset_passes(self):
        self.assertEqual(self.bash("git reset --hard HEAD~1", self.clean).returncode, 0)
        with tempfile.TemporaryDirectory() as folder:
            repo = checkout(Path(folder) / "untracked", changed=False)
            (repo / "scratch.txt").write_text("x", encoding="utf-8")  # reset --hard leaves an untracked file
            self.assertEqual(self.bash("git reset --hard HEAD~1", repo).returncode, 0)
            self.assertEqual(self.bash("git reset --hard HEAD~1", Path(folder)).returncode, 0)  # no repository

    def test_the_reset_is_judged_in_the_checkout_it_runs_in(self):
        for command in (f"cd {self.changed} && git reset --hard HEAD~1", f"git -C {self.changed} reset --hard HEAD~1",
                        f"cd {self.folder.name}; cd changed; git reset --hard HEAD~1",
                        f"cd {self.folder.name} && git -C changed reset --hard HEAD~1"):
            self.assertEqual(self.bash(command, self.clean).returncode, 2, command)
        for command in (f"cd {self.clean} && git reset --hard HEAD~1", f"git -C {self.clean} reset --hard HEAD~1",
                        "cd ../clean && git reset --hard HEAD~1"):
            self.assertEqual(self.bash(command, self.changed).returncode, 0, command)

    def test_after_a_cd_that_cannot_be_followed_a_reset_passes(self):
        for command in ("cd $SCRATCH && git reset --hard HEAD~1", "cd - ; git reset --hard HEAD~1",
                        "cd $SCRATCH; cd clone; git reset --hard HEAD~1"):
            self.assertEqual(self.bash(command, self.changed).returncode, 0, command)

    def test_a_redirection_is_not_read_as_the_commit_nor_as_a_folder(self):
        for command in ("git reset --hard 2>&1", "git reset --hard 2>/dev/null", "git reset --hard > reset.log",
                        "git reset --hard HEAD >> reset.log 2>&1", "git reset -q --hard &> reset.log"):
            self.assertEqual(self.bash(command, self.changed).returncode, 0, command)
        for command in ("git reset --hard HEAD~1 2>&1", "git reset --hard HEAD~1 > reset.log",
                        f"cd {self.changed} 2>/dev/null && git reset --hard HEAD~1"):
            result = self.bash(command, self.changed if command.startswith("git") else self.clean)
            self.assertEqual(result.returncode, 2, command)
            self.assertIn("`git reset --keep HEAD~1` moves the branch and keeps them, or stops and changes nothing"
                          " where the move would overwrite one, and then commit or stash them first", result.stderr)

    def test_a_cd_in_a_subshell_a_pipe_or_the_background_changes_no_folder_after_it(self):
        for command in (f"(cd {self.clean} && ls); git reset --hard HEAD~1", f"(cd {self.clean}; ls) && git reset --hard HEAD~1",
                        f"cd {self.clean} | cat; git reset --hard HEAD~1", f"cd {self.clean} & git reset --hard HEAD~1",
                        f"echo $(cd {self.clean} && pwd); git reset --hard HEAD~1"):
            self.assertEqual(self.bash(command, self.changed).returncode, 2, command)
        for command in (f"(cd {self.changed} && ls); git reset --hard HEAD~1",
                        f"(cd {self.clean} && git reset --hard HEAD~1)", f"cd {self.clean} && (git reset --hard HEAD~1)"):
            self.assertEqual(self.bash(command, self.clean if "changed" in command else self.changed).returncode, 0, command)
        self.assertEqual(self.bash(f"(cd {self.changed} && git reset --hard HEAD~1)", self.clean).returncode, 2)

    def test_a_push_after_a_cd_in_a_subshell_is_judged_in_the_call_s_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            on_main = checkout(Path(folder) / "on-main", changed=False)
            subprocess.run(["git", "-C", str(on_main), "switch", "-q", "main"], check=True, capture_output=True)
            for command in (f"(cd {self.clean} && ls); git push", f"cd {self.clean} | cat; git push"):
                refused = self.bash(command, on_main)
                self.assertEqual(refused.returncode, 2, command)
                self.assertIn("the agent never pushes `main`", refused.stderr)

    def test_a_cd_to_a_folder_that_does_not_exist_is_not_followed(self):
        missing = Path(self.folder.name) / "no-such-folder"
        with tempfile.TemporaryDirectory() as folder:
            on_main = checkout(Path(folder) / "on-main", changed=False)
            subprocess.run(["git", "-C", str(on_main), "switch", "-q", "main"], check=True, capture_output=True)
            for command in (f"cd {missing}; git push", "cd no-such-folder; git push"):
                refused = self.bash(command, on_main)
                self.assertEqual(refused.returncode, 2, command)
                self.assertIn("the agent never pushes `main`", refused.stderr)
        self.assertEqual(self.bash(f"cd {missing}; git reset --hard HEAD~1", self.changed).returncode, 0)  # not followed: passes

    def test_a_parenthesis_joined_to_a_redirection_still_closes_or_opens_the_subshell(self):
        for command in (f"(cd {self.clean} && ls)>list.log; git reset --hard HEAD~1",
                        f"(cd {self.clean} && ls)2>&1; git reset --hard HEAD~1",
                        f"cat <(cd {self.clean} && ls); git reset --hard HEAD~1",
                        f"diff <(cd {self.clean} && ls) <(ls) > out.log; git reset --hard HEAD~1"):
            self.assertEqual(self.bash(command, self.changed).returncode, 2, command)
        with tempfile.TemporaryDirectory() as folder:
            on_main = checkout(Path(folder) / "on-main", changed=False)
            subprocess.run(["git", "-C", str(on_main), "switch", "-q", "main"], check=True, capture_output=True)
            self.assertEqual(self.bash(f"(cd {self.clean} && ls)>list.log; git push", on_main).returncode, 2)

    def test_a_whole_path_given_to_git_names_the_tree_after_a_cd_that_cannot_be_followed(self):
        self.assertEqual(self.bash(f"cd $SCRATCH && git -C {self.changed} reset --hard HEAD~1", self.clean).returncode, 2)
        self.assertEqual(self.bash(f"cd $SCRATCH && git -C {self.clean} reset --hard HEAD~1", self.changed).returncode, 0)
        self.assertEqual(self.bash("cd $SCRATCH && git -C changed reset --hard HEAD~1", self.changed).returncode, 0)

    def test_a_push_is_judged_in_the_checkout_it_runs_in(self):
        with tempfile.TemporaryDirectory() as folder:
            on_main = checkout(Path(folder) / "on-main", changed=False)
            subprocess.run(["git", "-C", str(on_main), "switch", "-q", "main"], check=True, capture_output=True)
            refused = self.bash(f"cd {on_main} && git push", self.clean)
            self.assertEqual(refused.returncode, 2)
            self.assertIn("guard (flow's method § 4): the agent never pushes `main`", refused.stderr)
            self.assertEqual(self.bash(f"cd {self.clean} && git push", on_main).returncode, 0)
            self.assertEqual(self.bash("cd $SCRATCH && git push", on_main).returncode, 2)  # judged in the call's folder


if __name__ == "__main__":
    unittest.main()

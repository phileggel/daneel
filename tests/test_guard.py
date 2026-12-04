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


if __name__ == "__main__":
    unittest.main()

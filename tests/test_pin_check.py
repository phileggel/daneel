"""flow's pin-check.py, run as a skill runs it: from a project's checkout, with Claude Code's
folder named by `CLAUDE_CONFIG_DIR` and `gh` a stand-in first on PATH. No test talks to
a real remote."""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/flow/scripts/pin-check.py"
MARKETPLACE = {"name": "tools", "plugins": [{"name": "flow", "source": "./plugins/flow"}, {"name": "app", "source": "./plugins/app"},
                                           {"name": "elsewhere", "source": {"source": "github", "repo": "acme/other"}}]}


class PinCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.repo = self.top / "project"
        (self.repo / ".claude").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.repo, check=True)
        self.home = self.top / "claude"
        (self.home / "plugins").mkdir(parents=True)
        (self.top / "bin").mkdir()
        self.calls = self.top / "calls"
        self.remote = self.top / "remote.json"
        gh = self.top / "bin/gh"
        # Answers `api <url> --jq .content` from a file of url → JSON, as base64; fails on an unknown url.
        gh.write_text(f"""#!{sys.executable}
import base64, json, sys
open({str(self.calls)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
held = json.load(open({str(self.remote)!r}))
if sys.argv[2] not in held:
    sys.stderr.write("HTTP 404: Not Found\\n")
    sys.exit(1)
print(base64.b64encode(json.dumps(held[sys.argv[2]]).encode()).decode())
""")
        gh.chmod(0o755)
        self.at("app--v1.2.0", flow="0.5.0", app="1.2.0")

    def at(self, ref, **versions):
        held = json.loads(self.remote.read_text()) if self.remote.is_file() else {}
        held[f"repos/acme/tools/contents/.claude-plugin/marketplace.json?ref={ref}"] = MARKETPLACE
        for plugin, version in versions.items():
            held[f"repos/acme/tools/contents/plugins/{plugin}/.claude-plugin/plugin.json?ref={ref}"] = {"name": plugin, "version": version}
        self.remote.write_text(json.dumps(held))

    def settings(self, ref="app--v1.2.0", enabled=("flow", "app")):
        source = {"source": "github", "repo": "acme/tools", **({"ref": ref} if ref else {})}
        (self.repo / ".claude/settings.json").write_text(json.dumps({
            "extraKnownMarketplaces": {"tools": {"source": source}},
            "enabledPlugins": {f"{plugin}@tools": True for plugin in enabled}}))

    def installed(self, **versions):
        """`app="1.2.0"` for this project; `app=("1.0.0", "/another/project")` or `("1.0.0", None)` for the user."""
        plugins = {}
        for plugin, held in versions.items():
            version, where = held if isinstance(held, tuple) else (held, str(self.repo))
            entry = {"scope": "project", "projectPath": where, "version": version} if where else {"scope": "user", "version": version}
            entry["installPath"] = str(self.cache(plugin, version))
            plugins.setdefault(f"{plugin}@tools", []).append(entry)
        (self.home / "plugins/installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": plugins}))

    def cache(self, plugin, version):
        """The folder Claude Code keeps a version of a plugin in, whatever version a session loaded."""
        return self.home / "plugins/cache/tools" / plugin / version

    def loads(self, plugin, version):
        """The script as a session that loaded this version runs it: from that version's folder."""
        folder = self.cache(plugin, version)
        (folder / "scripts").mkdir(parents=True)
        (folder / ".claude-plugin").mkdir()
        (folder / ".claude-plugin/plugin.json").write_text(json.dumps({"name": plugin, "version": version}))
        return Path(shutil.copy(SCRIPT, folder / "scripts"))

    def run_script(self, *args, script=SCRIPT):
        env = dict(os.environ, PATH=f"{self.top / 'bin'}{os.pathsep}{os.environ['PATH']}", CLAUDE_CONFIG_DIR=str(self.home))
        return subprocess.run([sys.executable, str(script), *args], cwd=self.repo, env=env, capture_output=True, text=True)

    def asked(self):
        return self.calls.read_text().splitlines() if self.calls.is_file() else []

    def test_the_versions_the_ref_holds_pass_and_github_is_read_at_that_ref(self):
        self.settings()
        self.installed(flow="0.5.0", app="1.2.0")
        result = self.run_script()
        self.assertEqual((result.returncode, result.stdout), (0, "flow@tools 0.5.0, app@tools 1.2.0: as `app--v1.2.0` asks.\n"))
        self.assertEqual(self.asked(), [
            "api repos/acme/tools/contents/.claude-plugin/marketplace.json?ref=app--v1.2.0 --jq .content",
            "api repos/acme/tools/contents/plugins/flow/.claude-plugin/plugin.json?ref=app--v1.2.0 --jq .content",
            "api repos/acme/tools/contents/plugins/app/.claude-plugin/plugin.json?ref=app--v1.2.0 --jq .content"])

    def test_with_no_ref_nothing_is_checked_and_nothing_is_read(self):
        self.settings(ref=None)
        result = self.run_script()
        self.assertEqual((result.returncode, result.stdout), (0, "No marketplace of .claude/settings.json has a `ref`: nothing is checked.\n"))
        (self.repo / ".claude/settings.json").unlink()
        self.assertEqual(self.run_script().returncode, 0)
        self.assertEqual(self.asked(), [])

    def test_a_version_that_differs_stops_with_both_versions_and_the_commands_to_run(self):
        self.settings()
        self.installed(flow="0.5.0", app="1.1.0")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            "app@tools: installed 1.1.0, `app--v1.2.0` holds 1.2.0",
            "Run from the project, one command a call, then restart the session:",
            "  claude plugin marketplace add acme/tools#app--v1.2.0 --scope project",
            "  claude plugin update app@tools --scope project"])

    def test_a_plugin_ahead_of_the_ref_differs_too(self):
        self.settings()
        self.installed(flow="0.6.0", app="1.2.0")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("flow@tools: installed 0.6.0, `app--v1.2.0` holds 0.5.0", result.stdout)

    def test_another_project_s_version_is_not_this_one_s_and_an_enabled_plugin_not_installed_fails(self):
        self.settings()
        self.installed(flow="0.5.0", app=("1.2.0", "/another/project"))
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            "app@tools: not installed for this project, `app--v1.2.0` holds 1.2.0",
            "Run from the project, one command a call, then restart the session:",
            "  claude plugin marketplace add acme/tools#app--v1.2.0 --scope project",
            "  claude plugin install app@tools --scope project"])

    def test_the_user_s_install_counts_where_the_project_has_none_and_a_plugin_not_enabled_is_left_out(self):
        self.settings(enabled=("app",))
        self.installed(app=("1.2.0", None))
        result = self.run_script()
        self.assertEqual((result.returncode, result.stdout), (0, "app@tools 1.2.0: as `app--v1.2.0` asks.\n"))

    def test_a_marketplace_from_another_place_than_github_is_not_checked(self):
        (self.repo / ".claude/settings.json").write_text(json.dumps({
            "extraKnownMarketplaces": {"tools": {"source": {"source": "git", "url": "https://example.com/tools.git", "ref": "v1"}}}}))
        self.assertEqual(self.run_script().stdout, "No marketplace of .claude/settings.json has a `ref`: nothing is checked.\n")

    def test_a_session_opened_before_the_install_is_told_to_reopen(self):
        self.settings()
        self.installed(flow="0.5.0", app="1.2.0")
        result = self.run_script(script=self.loads("flow", "0.4.0"))
        self.assertEqual((result.returncode, result.stdout),
                         (1, "flow@tools: this session loaded 0.4.0, 0.5.0 is installed: open a new session.\n"))
        result = self.run_script(script=self.loads("app", "1.1.0"))
        self.assertEqual((result.returncode, result.stdout),
                         (1, "app@tools: this session loaded 1.1.0, 1.2.0 is installed: open a new session.\n"))

    def test_the_version_the_session_loaded_passes_when_it_is_the_installed_one(self):
        self.settings()
        self.installed(flow="0.5.0", app="1.2.0")
        self.assertEqual(self.run_script(script=self.loads("flow", "0.5.0")).returncode, 0)

    def test_an_install_that_differs_too_gives_both_lines_and_the_commands(self):
        self.settings()
        self.installed(flow="0.4.0", app="1.2.0")
        result = self.run_script(script=self.loads("flow", "0.3.0"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines()[:2], [
            "flow@tools: this session loaded 0.3.0, 0.4.0 is installed: open a new session.",
            "flow@tools: installed 0.4.0, `app--v1.2.0` holds 0.5.0"])
        self.assertIn("  claude plugin update flow@tools --scope project", result.stdout.splitlines())

    def test_a_project_with_flow_alone_is_checked_for_flow_alone(self):
        self.settings(enabled=("flow",))
        self.installed(flow="0.4.0")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("flow@tools: installed 0.4.0, `app--v1.2.0` holds 0.5.0", result.stdout)
        self.assertNotIn("app@tools", result.stdout)

    def test_app_s_script_is_a_link_to_flow_s(self):
        link = ROOT / "plugins/app/scripts/pin-check.py"
        self.assertEqual(os.readlink(link), "../../flow/scripts/pin-check.py")
        self.assertEqual(link.resolve(), SCRIPT)

    def test_what_cannot_be_read_is_exit_2_with_the_reason(self):
        self.settings()
        self.assertEqual(self.run_script("--all").returncode, 2)
        result = self.run_script()   # no list of installed plugins
        self.assertEqual(result.returncode, 2)
        self.assertIn("pin-check: Claude Code's list of installed plugins", result.stderr)
        (self.home / "plugins/installed_plugins.json").write_text("[]")
        self.assertEqual(self.run_script().returncode, 2)
        self.installed(flow="0.5.0", app="1.2.0")
        self.settings(ref="app--v9.9.9")   # a ref GitHub does not have
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("failed: HTTP 404: Not Found", result.stderr)
        (self.repo / ".claude/settings.json").write_text("{")
        self.assertEqual(self.run_script().returncode, 2)


if __name__ == "__main__":
    unittest.main()

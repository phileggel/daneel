"""Tests for app's infra-check.py — what is mechanical in a project's tooling — run on
throwaway repositories, with no remote."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "plugins/app"
SCRIPT = APP / "scripts/infra-check.py"
CI = ".github/workflows/ci.yml"
CONF = "src-tauri/tauri.conf.json"
SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"
CLEAN_CI = f"""name: CI
on:
  pull_request:
permissions:
  contents: read
jobs:
  quality:
    name: Quality
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v7
      - uses: acme/setup@{SHA} # v1.2.0
      - name: Check
        run: |
          uses: this is text
          npm run check
"""


def conf(**own):
    return json.dumps({"version": "1.2.0", "app": {"windows": [{"label": "main", "minWidth": 800, "minHeight": 600}]},
                       "bundle": {"active": True, "targets": ["nsis"], "icon": ["icons/icon.ico"]}, **own}, indent=2)


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class Checked:
    """A throwaway repository for a script of named checks: `script`, and `start`, its files."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "test@example.com")
        git(self.repo, "config", "user.name", "test")
        self.start()
        self.commit("start")
        git(self.repo, "checkout", "-q", "-b", "feat/1-orders")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def on_main(self, path, text):
        git(self.repo, "checkout", "-q", "main")
        self.write(path, text)
        self.commit(f"main: {path}")
        git(self.repo, "checkout", "-q", "-B", "feat/1-orders", "main")

    def run_script(self, *args):
        return subprocess.run([sys.executable, str(self.script), *args], cwd=self.repo, capture_output=True, text=True)

    def assert_passes(self):
        result = self.run_script()
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        return result.stdout

    def assert_fails(self, *places):
        """Each place: `path:line`, a part of the message, the check's name."""
        result = self.run_script()
        self.assertEqual((result.returncode, result.stderr), (1, ""), result.stdout)
        lines = result.stdout.splitlines()[:-1]
        self.assertEqual(len(lines), len(places), result.stdout)
        for line, (where, message, check) in zip(lines, places):
            self.assertTrue(line.startswith(where + ": ") and message in line and line.endswith(f"({check})"), f"{line}\n{where} {message} {check}")


class InfraCheck(Checked, unittest.TestCase):
    script = SCRIPT

    def start(self):
        self.write(CI, CLEAN_CI)
        self.write("required-checks.json", '{"checks": ["Quality"]}\n')
        self.write("package.json", '{"version": "1.2.0", "scripts": {"tauri": "tauri"}, "dependencies": {"react": "^19.0.0"}}\n')
        self.write("src-tauri/Cargo.toml", '[package]\nname = "acme"\nversion = "1.2.0"\n\n[dependencies]\nserde = "1"\n')
        self.write(CONF, conf())
        self.write("src-tauri/capabilities/default.json", '{"windows": ["main"], "permissions": ["core:default", "fs:allow-read-file"]}\n')
        self.write("scripts/build.sh", '#!/usr/bin/env bash\nset -euo pipefail\n. "$(dirname "$0")/log.sh"\nnpm run build && echo done\n')
        self.write("scripts/log.sh", "log() { echo \"$1\"; }\n")
        self.write("scripts/count.py", '#!/usr/bin/env python3\nimport json\n\nif __name__ == "__main__":\n    print(json.load(open("a.json", encoding="utf-8")))\n')
        self.write(".claude/settings.json", '{"permissions": {"allow": ["Bash(npm run check)", "Bash(git log *)", "Read"]}}\n')
        self.write(".claude/skills/build/SKILL.md", "Run `a && b` never.\n\n```bash\nnpm run build -- --out 'a && b'  # then; look\n```\n\n```ts\nconst a = b && c;\n```\n")

    def ci(self, *changes):
        text = CLEAN_CI
        for old, new in changes:
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.write(CI, text)

    # ------------------------------------------------------------ the base

    def test_a_clean_project_passes(self):
        self.assertRegex(self.assert_passes(), r"^infra-check: no failure\. \d+ files read, 0 places kept from the base and none added\.\n$")

    def test_a_project_with_none_of_these_files_passes(self):
        for path in (".github", "required-checks.json", "package.json", "src-tauri", "scripts", ".claude"):
            git(self.repo, "rm", "-rq", path)
        self.write("README.md", "acme\n")
        self.commit("nothing left")
        self.assert_passes()

    def test_a_place_the_base_has_is_kept_and_a_new_one_fails(self):
        self.on_main(CI, CLEAN_CI.replace(f"acme/setup@{SHA}", "acme/setup@v1"))
        self.assertIn("1 places kept", self.assert_passes())
        self.write(CI, CLEAN_CI.replace(f"acme/setup@{SHA}", "acme/setup@v1") + "      - uses: acme/report@main\n")
        self.assert_fails((f"{CI}:18", "`acme/report` is at `main`", "pinned-action"))

    def test_a_renamed_file_keeps_its_places(self):
        self.on_main(CI, CLEAN_CI.replace(f"acme/setup@{SHA}", "acme/setup@v1"))
        git(self.repo, "mv", CI, ".github/workflows/quality.yml")
        self.commit("rename")
        self.assertIn("1 places kept", self.assert_passes())

    # ------------------------------------------------------------ workflows

    def test_an_action_is_at_a_commit(self):
        self.ci((f"acme/setup@{SHA}", "acme/setup@v1"), ("  quality:\n", "  shared:\n    uses: acme/ci/.github/workflows/all.yml@v2\n  own:\n    uses: ./.github/workflows/own.yml\n  quality:\n"))
        self.assert_fails((f"{CI}:8", "`acme/ci/.github/workflows/all.yml` is at `v2`", "pinned-action"),
                          (f"{CI}:17", "`acme/setup` is at `v1`", "pinned-action"))

    def test_the_actions_that_go_unpinned_are_the_base_s_setting(self):
        self.ci((f"acme/setup@{SHA}", "acme/setup@v1"))
        self.write(".claude/daneel.json", '{"infra-check": {"unpinned": ["acme/*"]}}')
        self.assertEqual(self.run_script().returncode, 1)
        self.on_main(".claude/daneel.json", '{"infra-check": {"unpinned": ["acme/*", "actions/*"]}}')
        self.ci((f"acme/setup@{SHA}", "acme/setup@v1"))
        self.assert_passes()

    def test_a_job_has_a_timeout_except_one_that_calls_a_workflow(self):
        self.ci(("    timeout-minutes: 10\n", ""), ("  quality:\n", f"  shared:\n    uses: acme/ci/.github/workflows/all.yml@{SHA}\n  quality:\n"))
        self.assert_fails((f"{CI}:9", "the job `quality` has no `timeout-minutes`", "job-timeout"))

    def test_a_step_s_timeout_is_not_the_job_s(self):
        self.ci(("    timeout-minutes: 10\n", ""), ("      - name: Check\n", "      - name: Check\n        timeout-minutes: 3\n"))
        self.assert_fails((f"{CI}:7", "`quality`", "job-timeout"))

    def test_a_checkout_beside_an_agent_keeps_no_token(self):
        agent = ("npm run check\n", "npm run check\n        env:\n          KEY: ${{ secrets.ANTHROPIC_API_KEY }}\n")
        self.ci(agent)
        self.assert_fails((f"{CI}:12", "`quality` checks out with its token kept", "kept-credentials"))
        self.ci(agent, ("checkout@v7\n", "checkout@v7\n        with:\n          persist-credentials: false\n"))
        self.assert_passes()
        self.ci(agent, ("checkout@v7\n", "checkout@v7\n        with: { fetch-depth: 0, persist-credentials: false }\n"))
        self.assert_passes()

    def test_a_step_on_windows_names_its_shell(self):
        windows = ("ubuntu-latest", "windows-latest")
        self.ci(windows)
        self.assert_fails((f"{CI}:14", "`quality`, on Windows, names no `shell:`", "windows-shell"))
        for given in (("        run: |", "        shell: bash\n        run: |"), ("        run: |", "        if: runner.os == 'Linux'\n        run: |"),
                      ("    steps:\n", "    defaults:\n      run:\n        shell: bash\n    steps:\n"), ("jobs:\n", "defaults:\n  run:\n    shell: bash\njobs:\n")):
            with self.subTest(given=given[1]):
                self.ci(windows, given)
                self.assert_passes()
        self.ci(("ubuntu-latest", "${{ matrix.os }}"), ("    steps:\n", "    strategy:\n      matrix:\n        os: [ubuntu-latest, windows-latest]\n    steps:\n"))
        self.assertIn("(windows-shell)", self.run_script().stdout)
        self.ci(("    steps:\n", "    strategy:\n      matrix:\n        target: [x86_64-pc-windows-gnu]\n    steps:\n"))    # built on Ubuntu
        self.assert_passes()
        self.ci(windows, ("        run: |", "        if: runner.os != 'Linux'\n        run: |"))
        self.assertIn("(windows-shell)", self.run_script().stdout)

    def test_a_pull_request_writes_no_content(self):
        self.ci(("contents: read", "contents: write"))
        self.assert_fails((f"{CI}:5", "the workflow has `contents: write`", "write-on-pull-request"))
        job = ("    timeout-minutes: 10\n", "    timeout-minutes: 10\n    permissions:\n      contents: write\n")
        self.ci(job)
        self.assert_fails((f"{CI}:12", "the job `quality` has `contents: write`", "write-on-pull-request"))
        self.ci(job, ("    name: Quality\n", "    name: Quality\n    if: github.event_name == 'push'\n"))
        self.assert_passes()
        self.ci(job, ("  pull_request:\n", "  push:\n    tags: ['v*']\n"))
        self.assert_passes()

    def test_a_required_check_has_its_job(self):
        self.ci(("  quality:\n", f"  shared:\n    uses: acme/ci/.github/workflows/all.yml@{SHA}\n  lanes:\n    name: review ${{{{ matrix.lane }}}}\n    timeout-minutes: 1\n  quality:\n"))
        self.write("required-checks.json", '{"checks": ["Quality", "shared / Audit", "review backend",\n  "Lint"]}\n')
        self.assert_fails(("required-checks.json:2", "`Lint` is the name of no job", "required-job"))

    def test_a_matrix_job_is_required_with_its_values(self):
        matrix = "    strategy:\n      matrix:\n        os: [linux, macos]\n"
        self.ci(("    name: Quality\n", "    name: Quality\n" + matrix), ("  quality:\n", f"  shared:\n{matrix}    uses: acme/ci/.github/workflows/all.yml@{SHA}\n  plain:\n    timeout-minutes: 1\n  quality:\n"))
        self.write("required-checks.json", '{"checks": ["Quality (linux)", "Quality", "shared (linux) / Audit",\n  "plain (linux)"]}\n')
        self.assert_fails(("required-checks.json:2", "`plain (linux)` is the name of no job", "required-job"))

    def test_a_list_of_required_checks_it_cannot_read_stops_it(self):
        for text in ("{", "[]", "{}", '{"checks": "Quality"}', '{"checks": 1}', '{"checks": []}', '{"checks": ["Quality", 2]}'):
            with self.subTest(text=text):
                self.write("required-checks.json", text)
                result = self.run_script()
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn("required-checks.json holds no `checks`", result.stderr)

    def test_a_branch_may_mend_the_list_the_base_has_unreadable(self):
        self.on_main("required-checks.json", "{")
        self.write("required-checks.json", '{"checks": ["Quality"]}')
        self.assert_passes()

    # ------------------------------------------------------------ settings and prompts

    def test_an_allow_entry_names_a_command(self):
        entries = ["Bash", "Bash(*)", "Bash(bash *)", "Bash(rm:*)", "Bash(curl *)", "Bash(bash scripts/build.sh *)", "Bash(npm *)", "Bash(rm -rf dist)"]
        self.write(".claude/settings.json", json.dumps({"permissions": {"allow": entries, "deny": ["Bash(sudo *)"]}}, indent=1))
        self.assert_fails(*((f".claude/settings.json:{line}", f"`{entry}` allows", "wide-allow") for line, entry in enumerate(entries[:5], 4)))

    def test_a_prompt_s_command_is_one_command(self):
        skill = ".claude/skills/build/SKILL.md"
        self.write(skill, '```bash\ncd src && npm ci\nnpm ci; npm test\nnpm ci || true\ngh pr view "$(git branch --show-current)"\nfind . -name a -exec rm {} \\;\n'
                          'grep "a && b" file | sort\necho $((1 + 2))\nnpm ci  # not $(pwd); nor && that\ngh api "a#b"\n```\n')
        self.assert_fails(*((f"{skill}:{line}", f"`{held}`", "compound-shell") for line, held in ((2, "&&"), (3, ";"), (4, "||"), (5, "$("))))

    def test_the_text_of_a_heredoc_is_no_command(self):
        skill = ".claude/skills/build/SKILL.md"
        self.write(skill, "```bash\ngh pr create --body-file - <<'EOF'\nadds x; removes y && z\nEOF\nnpm ci; npm test\n```\n")
        self.assert_fails((f"{skill}:5", "`;`", "compound-shell"))

    # ------------------------------------------------------------ scripts

    def test_a_bash_file_has_its_header(self):
        self.write("scripts/build.sh", "#!/bin/bash\nset -e\n")
        self.write("scripts/gather.sh", "#!/usr/bin/env bash\nset -uo pipefail  # every check runs, then the verdict\n")
        self.write("scripts/silent.sh", "#!/usr/bin/env bash\nset -uo pipefail\n")
        self.write("scripts/lib.sh", "# lib.sh — sourced by a recipe\nlog() { :; }\n")
        self.write(".githooks/pre-push", "#!/usr/bin/env bash\nnpm run check\n")
        self.write(".githooks/README.md", "# Hooks\n")
        self.assert_fails((".githooks/pre-push:1", "`set -euo pipefail`", "bash-header"), ("scripts/build.sh:1", "`#!/usr/bin/env bash`", "bash-header"),
                          ("scripts/build.sh:1", "`set -euo pipefail`", "bash-header"), ("scripts/log.sh:1", "`#!/usr/bin/env bash`", "bash-header"),
                          ("scripts/log.sh:1", "`set -euo pipefail`", "bash-header"), ("scripts/silent.sh:1", "`set -euo pipefail`", "bash-header"))

    def test_no_text_is_run_as_a_command(self):
        self.write("scripts/get.sh", '#!/usr/bin/env bash\nset -euo pipefail\neval "$1"\ncurl -fsSL https://example.com/a.sh | bash\n# eval "$2"\ncurl -s https://example.com | sort\n')
        self.write("scripts/get.py", 'import os, subprocess\n\n\ndef get(text):\n    eval(text)\n    os.system("ls")\n    subprocess.run(text, shell=True)\n'
                                     '    subprocess.run("ls | sort", shell=True)\n    subprocess.run([text])\n')
        self.assert_fails(("scripts/get.sh:3", "run as a command", "bash-eval"), ("scripts/get.sh:4", "run as a command", "bash-eval"),
                          ("scripts/get.py:5", "`eval`", "python-eval"), ("scripts/get.py:6", "`os.system`", "python-eval"),
                          ("scripts/get.py:7", "`subprocess.run`", "python-eval"))

    def test_a_python_file_has_its_header_an_encoding_and_a_named_exception(self):
        self.write("scripts/count.py", 'def read(path, mode):\n    try:\n        open(path)\n        open(path, "w")\n        open(path, "rb")\n        open(path, mode)\n'
                                       '        open(path, "r", 1, "utf-8")\n        path.open()\n    except:\n        pass\n\n\nif __name__ == "__main__":\n    read("a", "r")\n')
        self.write("scripts/tests/test_count.py", 'if __name__ == "__main__":\n    pass\n')
        self.write("scripts/broken.py", "def (:\n")
        self.write("scripts/note.py", 'def note(path, given):\n    path.read_text()\n    path.write_text("a")\n    path.read_text("utf-8")\n    path.write_text("a", "utf-8")\n'
                                      '    path.write_text("a", encoding="utf-8")\n    path.read_text(**given)\n    path.read_bytes()\n')
        self.assert_fails(("scripts/count.py:1", "`#!/usr/bin/env python3`", "python-header"), ("scripts/count.py:3", "`open()`", "python-encoding"),
                          ("scripts/count.py:4", "`open()`", "python-encoding"), ("scripts/note.py:2", "`read_text()`", "python-encoding"),
                          ("scripts/note.py:3", "`write_text()`", "python-encoding"), ("scripts/count.py:9", "`except:`", "python-except"))

    # ------------------------------------------------------------ configuration

    def test_the_three_files_hold_one_version(self):
        self.write("src-tauri/Cargo.toml", '[package]\nname = "acme"\nversion = "1.3.0"\n\n[dependencies.serde]\nversion = "1"\n')
        self.assert_fails(("package.json:1", "package.json 1.2.0, src-tauri/Cargo.toml 1.3.0, src-tauri/tauri.conf.json 1.2.0", "version"))
        self.write("package.json", '{"version": "1.3.0", "scripts": {"tauri": "tauri"}}\n')
        self.write(CONF, conf(version="../package.json"))
        self.assert_passes()

    def test_the_bundle_is_complete(self):
        self.write(CONF, conf(app={"windows": [{"label": "main", "minWidth": 800}]},
                              bundle={"active": False, "targets": ["nsis", "dmg"], "icon": ["icons/icon.png"], "createUpdaterArtifacts": True}))
        self.write("package.json", '{"version": "1.2.0", "scripts": {}}\n')
        result = self.run_script()
        for message in ("`bundle.active` is not `true`", "no `.ico`", "no `.icns`", "no `pubkey`", "no `endpoints`", "the window main has no `minHeight`", "no `tauri` script"):
            self.assertIn(message, result.stdout)
        self.assertEqual(len(result.stdout.splitlines()), 8, result.stdout)
        self.write("package.json", '{"version": "1.2.0", "scripts": {"tauri": "tauri"}}\n')
        self.write(CONF, conf(bundle={"active": True, "icon": ["a.ico"]}))
        self.assertEqual([line.split(": ")[1].split(" (")[0] for line in self.run_script().stdout.splitlines()[:-1]],
                         ["`bundle.targets` is `all`", "`bundle.icon` has no `.icns`", "`bundle.icon` has no `.png`"])

    def test_a_capability_names_what_it_grants(self):
        path = "src-tauri/capabilities/default.json"
        self.write(path, '{"windows": ["*"],\n "permissions": ["*",\n {"identifier": "fs:allow-*"},\n "fs:allow-read-file"]}\n')
        self.assert_fails((f"{path}:1", "`*` grants every command", "wide-capability"), (f"{path}:3", "`fs:allow-*` grants", "wide-capability"))
        self.write(path, '{"windows": ["*"], "permissions": []}\n')
        window = {"minWidth": 1, "minHeight": 1}
        self.write(CONF, conf(app={"windows": [{"label": "main", **window}, {"label": "about", **window}]}))
        self.assert_fails((f"{path}:1", "every window", "wide-capability"))

    def test_a_dependency_states_its_version(self):
        self.write("package.json", '{"version": "1.2.0", "scripts": {"tauri": "tauri"},\n "devDependencies": {"vite": "*"}}\n')
        self.write("src-tauri/Cargo.toml", '[package]\nname = "acme"\nversion = "1.2.0"\n[dependencies]\nserde = "*"\ntokio = { version = "*", features = ["rt"] }\nuuid = "1.*"\n[dependencies.log]\nversion = "*"\n')
        self.assert_fails(("package.json:2", "`vite`", "any-version"), ("src-tauri/Cargo.toml:5", "`serde`", "any-version"), ("src-tauri/Cargo.toml:6", "`tokio`", "any-version"),
                          ("src-tauri/Cargo.toml:9", "`log`", "any-version"))

    # ------------------------------------------------------------ settings, exits, the lane

    def test_an_exempt_path_is_not_read_by_that_check(self):
        self.on_main(".claude/daneel.json", '{"infra-check": {"exempt": {"bash-header": ["scripts/old*"]}}}')
        self.write("scripts/old.sh", "echo a\neval $A\n")
        self.assert_fails(("scripts/old.sh:2", "run as a command", "bash-eval"))

    def test_a_setting_it_does_not_know_stops_it(self):
        for own, message in (({"checks": []}, "unknown settings under infra-check"), ({"exempt": []}, "not an object of check to paths"),
                             ({"exempt": {"lint": ["a"]}}, "names no check of this script: lint"), ({"unpinned": "acme/*"}, "not a list of actions")):
            with self.subTest(own=own):
                self.on_main(".claude/daneel.json", json.dumps({"infra-check": own}))
                result = self.run_script()
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)

    def test_a_file_that_is_no_json_stops_nothing(self):
        self.write(CONF, "{ // a comment\n}")
        self.write("package.json", "[]")
        self.write(".claude/settings.json", "{")
        self.assertEqual((self.run_script().returncode, self.run_script().stderr), (0, ""))

    def test_the_header_names_every_check(self):
        source = SCRIPT.read_text(encoding="utf-8")
        header = re.findall(r"^    ([a-z]+(?:-[a-z]+)*)  +\S", source.split('"""')[1], re.M)
        table = re.findall(r'"([a-z-]+)": [a-z_]+', source.split("CHECKS = {")[1].split("}")[0])
        self.assertEqual(header, table)

    def test_the_lane_leaves_what_the_script_decides(self):
        lane = (APP / "agents/reviewer-infra.md").read_text(encoding="utf-8")
        self.assertIn("scripts/infra-check.py` says it checks", lane)
        for gone in ("timeout-minutes", "persist-credentials", "commit SHA", "set -euo pipefail", "encoding=", "bundle.active", "minWidth"):
            self.assertNotIn(gone, lane)


if __name__ == "__main__":
    unittest.main()

"""Tests for app's review actions and the script that posts a lane's report — run with
`python3 -m unittest discover -s tests`. `gh` is a stand-in first on PATH: no test talks
to GitHub, and no test runs a workflow. The actions' steps are read as text."""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "plugins/app"
SCRIPT = APP / "scripts/review-report.py"
REVIEW = APP / "actions/review/action.yml"
LANES = APP / "actions/lanes/action.yml"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report = load("review_report", SCRIPT)
merge = load("merge", APP / "skills/run-entry/scripts/merge.py")

URL = "https://github.com/acme/app/actions/runs/7"
FINDINGS = """## reviewer-backend — 3 files reviewed

🔴 1 critical, 🟡 1 warning(s), 🔵 0 suggestion(s) across 1 file(s).

## src-tauri/src/orders/service.rs
### 🔴 Critical (must fix)
- Line 42: an amount held as `f64` → an integer of cents (ADR-004)
### 🟡 Warning (should fix)
- Line 80: the error loses its cause → keep the source error
"""
WARNINGS = "## reviewer-backend — 2 files reviewed\n\n🔴 0 critical, 🟡 1 warning(s), 🔵 0 suggestion(s) across 1 file(s).\n"
CLEAN = "## reviewer-backend — 2 files reviewed\n\n✅ No issues found.\n"


class TheVerdict(unittest.TestCase):
    """How many criticals a report holds."""

    def test_the_headline_s_count_is_read_whatever_sign_precedes_it(self):
        self.assertEqual(report.criticals(FINDINGS), 1)
        self.assertEqual(report.criticals(WARNINGS), 0)
        self.assertEqual(report.criticals("Review complete: 3 critical, 0 warning(s), 1 suggestion(s)."), 3)

    def test_a_report_that_counts_nothing_is_clean_on_its_signs(self):
        self.assertEqual(report.criticals(CLEAN), 0)
        self.assertEqual(report.criticals("🟡 the error loses its cause\n"), 0)
        self.assertEqual(report.criticals("ℹ️ No backend files modified — review skipped.\n"), 0)

    def test_a_finding_line_that_begins_with_the_red_sign_is_a_critical(self):
        self.assertEqual(report.criticals("### 🔴 Critical\n- Line 4: a claim\n"), 1)
        self.assertEqual(report.criticals("- 🔴 Line 4: a claim\n"), 1)
        self.assertEqual(report.criticals("🔵 the 🔴 of the last round is fixed\n"), 0)

    def test_a_report_that_cannot_be_read_fails_as_a_missing_one(self):
        self.assertEqual(report.criticals("I looked at the files and they seem fine.\n"), 1)
        self.assertEqual(report.criticals(""), 1)


class TheScrub(unittest.TestCase):
    def test_token_shapes_and_named_values_are_masked(self):
        text = ("key sk-ant-api03-abcdefgh12345678 and ghp_" + "a" * 36 + " and github_pat_" + "b" * 30
                + " and GITHUB_TOKEN=xyz123 kept: sk-ant and ghp_short")
        scrubbed = report.scrubbed(text)
        for leaked in ("abcdefgh12345678", "a" * 36, "b" * 30, "xyz123"):
            self.assertNotIn(leaked, scrubbed)
        self.assertIn("GITHUB_TOKEN=[redacted]", scrubbed)
        self.assertIn("kept: sk-ant and ghp_short", scrubbed)

    def test_the_exact_value_of_a_scrub_variable_is_masked_whatever_its_shape(self):
        os.environ["SCRUB_9"] = "an-odd-shaped-secret"
        self.addCleanup(os.environ.pop, "SCRUB_9")
        self.assertEqual(report.scrubbed("it said an-odd-shaped-secret aloud"), "it said [redacted-token] aloud")


class ThePostedReport(unittest.TestCase):
    """The script, run as the action runs it: from the project's checkout, `gh` on PATH."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.work = self.top / "work"
        (self.work / ".review").mkdir(parents=True)
        (self.top / "bin").mkdir()
        self.calls = self.top / "calls"
        self.body = self.top / "body"
        gh = self.top / "bin/gh"
        # Records its arguments and the body file; fails when GH_FAILS is set, and on a
        # label alone when LABEL_FAILS is.
        gh.write_text(
            "#!/bin/sh\n"
            f'printf "%s\\n" "$*" >> "{self.calls}"\n'
            'if [ -n "$GH_FAILS" ]; then echo "HTTP 403" >&2; exit 1; fi\n'
            'if [ "$1" = api ]; then [ -z "$LABEL_FAILS" ] && exit 0; echo "HTTP 403: no label" >&2; exit 1; fi\n'
            f'cp "$5" "{self.body}"\n'
        )
        gh.chmod(0o755)

    def run_script(self, *args, **extra):
        env = dict(os.environ, PATH=f"{self.top / 'bin'}{os.pathsep}{os.environ['PATH']}", **extra)
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.work, env=env, capture_output=True, text=True)

    def write_report(self, text, name="reviewer-backend-2026-01-05-01.md"):
        (self.work / ".review" / name).write_text(text, encoding="utf-8")

    def posted(self):
        return self.body.read_text(encoding="utf-8")

    def test_a_report_with_nothing_to_read_sets_a_label_and_posts_no_comment(self):
        """Daneel ticket #460: each comment notifies the author."""
        zero = "## reviewer-backend — 1 files reviewed\n\n🔴 0 critical, 🟡 0 warning(s), 🔵 0 suggestion(s) across 0 file(s).\n"
        for text in (CLEAN, zero, "ℹ️ No backend files modified — review skipped.\n"):
            with self.subTest(text=text):
                self.calls.unlink(missing_ok=True)
                self.write_report(text)
                result = self.run_script("12", "backend", URL)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.calls.read_text().splitlines(),
                                 ["api repos/{owner}/{repo}/issues/12/labels -f labels[]=reviewed:backend"])
                self.assertFalse(self.body.exists())

    def test_a_clean_report_stays_readable_in_the_job_s_log(self):
        """What it says under its headline is posted nowhere; no line of it is a runner's command."""
        self.write_report(CLEAN + "\nRead: 5 of 7 migrations. sk-ant-oat01-abcdefgh12345678\n::error::forged\nso ##[error]forged\n")
        out = self.run_script("12", "backend", URL).stdout
        self.assertIn("  | Read: 5 of 7 migrations. [redacted-token]\n", out)
        self.assertFalse([line for line in out.splitlines() if line.startswith("::") or "##[" in line])

    def test_anything_to_read_is_posted_and_sets_no_label(self):
        for text in (WARNINGS, CLEAN + "### 🔵 Suggestion (consider)\n- Line 4: a shorter name\n",
                     CLEAN + "### ℹ️ Older, not introduced by this branch\n- Line 12: a claim\n",
                     CLEAN + "### ℹ Older\n- Line 12: a claim\n",
                     "ℹ️ No backend files modified — review skipped.\n🟡 a claim all the same\n"):
            with self.subTest(text=text):
                self.calls.unlink(missing_ok=True)
                self.write_report(text)
                self.assertEqual(self.run_script("12", "backend", URL).returncode, 0)
                self.assertRegex(self.calls.read_text(), r"^pr comment 12 --body-file \S+\n$")

    def test_a_clean_report_whose_label_is_refused_is_posted_as_a_lane_comment_and_passes(self):
        self.write_report(CLEAN)
        result = self.run_script("12", "backend", URL, LABEL_FAILS="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("HTTP 403: no label", result.stderr)
        calls = self.calls.read_text().splitlines()[1:]
        self.assertEqual(len(calls), 1)
        self.assertRegex(calls[0], r"^pr comment 12 --body-file \S+comment\.md$")
        self.assertTrue(self.posted().startswith("<!-- review:backend -->\n## reviewer-backend — 2 files reviewed"))
        self.assertIn(f"[run]({URL})", self.posted())

    def test_a_report_with_a_critical_is_posted_and_fails(self):
        self.write_report(FINDINGS)
        result = self.run_script("12", "backend", URL)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Line 42", self.posted())

    def test_warnings_alone_pass(self):
        self.write_report(WARNINGS)
        self.assertEqual(self.run_script("12", "backend", URL).returncode, 0)

    def test_the_newest_report_of_the_lane_is_the_one_posted(self):
        self.write_report(FINDINGS, "reviewer-backend-2026-01-05-01.md")
        self.write_report(CLEAN, "reviewer-backend-2026-01-05-02.md")
        self.write_report(FINDINGS, "reviewer-frontend-2026-01-05-03.md")
        os.utime(self.work / ".review/reviewer-backend-2026-01-05-01.md", (1, 1))
        self.assertEqual(self.run_script("12", "backend", URL, LABEL_FAILS="1").returncode, 0)
        self.assertIn("No issues found", self.posted())

    def test_a_long_report_keeps_its_head(self):
        self.write_report(WARNINGS + "x" * 70000)
        self.assertEqual(self.run_script("12", "backend", URL).returncode, 0)
        self.assertLess(len(self.posted()), 65536)
        self.assertIn(f"[run]({URL})", self.posted())

    def test_a_token_in_the_report_never_reaches_the_comment(self):
        self.write_report(WARNINGS + "\nit printed sk-ant-oat01-abcdefgh12345678 and the-exact-secret\n")
        self.assertEqual(self.run_script("12", "backend", URL, SCRUB_1="the-exact-secret").returncode, 0)
        self.assertNotIn("abcdefgh12345678", self.posted())
        self.assertNotIn("the-exact-secret", self.posted())

    def log(self, **result):
        file = self.top / "log.json"
        file.write_text(json.dumps([{"type": "system"}, {"type": "result", **result}]), encoding="utf-8")
        return str(file)

    def test_no_report_is_said_in_a_comment_the_lane_runs_again_on_and_fails(self):
        log = self.log(subtype="error_max_turns", num_turns=80, result="I was still reading. ghp_" + "c" * 36)
        copy = self.top / "copy.json"
        result = self.run_script("12", "backend", URL, log, str(copy))
        self.assertEqual(result.returncode, 1)
        body = self.posted()
        self.assertIn("## reviewer-backend — no report", body)
        self.assertIn("`error_max_turns` after 80 turn(s)", body)
        self.assertIn("> I was still reading.", body)
        self.assertNotIn("c" * 36, body)
        self.assertNotIn("c" * 36, copy.read_text())
        # `lane-reviewed.py` and `merge.py` read that heading as a lane that did not review.
        self.assertEqual(merge.reviewer_heading([body], "reviewer-backend"), "no report")

    def test_a_session_stopped_by_the_usage_limit_did_not_run(self):
        log = self.log(subtype="success", num_turns=1, result="You've hit your usage limit.")
        self.assertEqual(self.run_script("12", "backend", URL, log).returncode, 1)
        self.assertEqual(merge.reviewer_heading([self.posted()], "reviewer-backend"), "did not run (usage limit)")

    def test_a_session_whose_commands_were_refused_says_so_as_its_own_outcome(self):
        """On a pull request a bot opened, the Claude action denies what the workflow
        grants: a fault of the setup, told apart from a lane that wrote no report."""
        for counted in ({"permission_denials_count": 3}, {"permission_denials": [{"tool_name": "Bash"}] * 3}):
            log = self.log(subtype="success", num_turns=5, result="Both helpers were refused.", **counted)
            self.assertEqual(self.run_script("12", "infra", URL, log).returncode, 1)
            body = self.posted()
            self.assertIn("## reviewer-infra — did not run (commands refused)", body)
            self.assertIn("The session's commands were refused 3 time(s), so it wrote no report. This is a fault of the setup, "
                          "not a finding: running the lane again changes nothing.", body)
            self.assertIn("> Both helpers were refused.", body)
            self.assertEqual(merge.reviewer_heading([body], "reviewer-infra"), "did not run (commands refused)")
        for none in ({"permission_denials_count": 0}, {"permission_denials": []}, {}):
            self.run_script("12", "infra", URL, self.log(subtype="success", num_turns=5, result="Nothing to say.", **none))
            self.assertIn("## reviewer-infra — no report", self.posted())
        limit = self.log(subtype="success", num_turns=1, result="You've hit your usage limit.", permission_denials_count=1)
        self.run_script("12", "infra", URL, limit)
        self.assertIn("did not run (usage limit)", self.posted())   # the limit is the first cause

    def test_no_report_and_no_log_still_says_so(self):
        self.assertEqual(self.run_script("12", "backend", URL, str(self.top / "missing.json")).returncode, 1)
        self.assertIn("the session's log could not be read", self.posted())
        self.assertIn("(no final message)", self.posted())

    def test_a_real_report_s_heading_is_no_note_about_the_run(self):
        self.write_report(WARNINGS)
        self.run_script("12", "backend", URL)
        self.assertIsNone(merge.reviewer_heading([self.posted()], "reviewer-backend"))

    def test_a_comment_that_cannot_be_posted_is_exit_code_2(self):
        self.write_report(CLEAN)
        result = self.run_script("12", "backend", URL, GH_FAILS="1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("HTTP 403", result.stderr)

    def test_a_missing_argument_or_a_number_that_is_none_is_a_usage_error(self):
        self.assertEqual(self.run_script("12", "backend").returncode, 2)
        self.assertEqual(self.run_script("twelve", "backend", URL).returncode, 2)
        self.assertFalse(self.calls.exists())


def steps(action: Path) -> list[str]:
    """The action's steps, each as its text."""
    return re.split(r"(?:^|\n)    - ", action.read_text(encoding="utf-8").split("\n  steps:\n", 1)[1])[1:]


def runs(action: Path) -> list[str]:
    """The shell of each `run:` step: what follows `run:` up to the next step."""
    found = []
    for step in steps(action):
        if "\n      run:" in step:
            found.append(step.split("\n      run:", 1)[1])
    return found


def shell_of(action: Path, name: str) -> str:
    """The script of the step of that name, as the runner hands it to bash."""
    step = next(step for step in steps(action) if step.startswith(f"name: {name}\n"))
    script = step.split("\n      run:", 1)[1]
    if script.startswith(" |\n"):
        return "\n".join(line[8:] for line in script[3:].splitlines())
    return script.strip()


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


class TheStepsRun(unittest.TestCase):
    """The shell steps that need no token, run in a project's checkout as the runner runs
    them: the plugin put in `.daneel/`, the checkout prepared, the prompt and tools written."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.repo = self.top / "project"
        self.repo.mkdir()
        self.output = self.top / "output"
        git(self.repo, "init", "-q", "-b", "trunk")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        (self.repo / "CLAUDE.md").write_text("base rules\n")
        (self.repo / "src").mkdir()
        (self.repo / "src/a.rs").write_text("fn a() {}\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "base")
        git(self.repo, "update-ref", "refs/remotes/origin/trunk", "trunk")
        git(self.repo, "checkout", "-qb", "feat/x")
        (self.repo / "src/a.rs").write_text("fn a() { b() }\n")
        git(self.repo, "commit", "-qam", "work")
        git(self.repo, "checkout", "-q", "--detach", "feat/x")

    def step(self, action, name, **env):
        env = dict(os.environ, GITHUB_ACTION_PATH=str(action.parent), RUNNER_TEMP=str(self.top),
                   GITHUB_OUTPUT=str(self.output), **env)
        return subprocess.run(["bash", "-e", "-c", shell_of(action, name)], cwd=self.repo, env=env, capture_output=True, text=True)

    def outputs(self):
        return self.output.read_text(encoding="utf-8")

    def session(self, **env):
        for name in ("Put this release's plugin in the checkout", "Prepare the checkout for the session",
                     "Write the session's prompt and tools"):
            result = self.step(REVIEW, name, BASE="trunk", LANE="backend", **env)
            self.assertEqual(result.returncode, 0, (name, result.stderr))

    def test_the_session_is_given_this_release_s_prompt_and_tools_from_daneel_s_folder(self):
        self.session(MORE_TOOLS="", MORE_PROMPT="")
        self.assertTrue((self.repo / ".daneel/plugins/app/agents/reviewer-backend.md").is_file())
        self.assertTrue((self.repo / ".daneel/plugins/app/method.md").exists())
        self.assertTrue((self.top / "branch/src/a.rs").is_file())
        out = self.outputs()
        self.assertIn("Read `.daneel/plugins/app/agents/reviewer-backend.md` and follow it exactly", out)
        self.assertIn('"Bash(bash .daneel/plugins/app/scripts/branch.sh *)"', out)
        self.assertIn('"Bash(.daneel/plugins/app/scripts/branch.sh *)"', out)
        self.assertIn("run the helpers exactly as `.daneel/plugins/app/scripts/<helper> …`, as programs", out)
        # The plugin's folder is not the project's work: the lane's files are the branch's.
        # Run as the session runs it: as a program, with no shell named before it.
        files = subprocess.run([".daneel/plugins/app/scripts/branch.sh", "files"], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(files.stdout.split(), ["src/a.rs"])
        path = subprocess.run([".daneel/plugins/app/scripts/review-path.sh", "reviewer-backend"], cwd=self.repo, capture_output=True, text=True)
        self.assertRegex(path.stdout.strip(), r"\.review/reviewer-backend-.+\.md$")
        granted = re.search(r'"Edit\(/(/[^"]+)/\*\*\)"', out)  # the session may write there
        self.assertEqual(str(Path(path.stdout.strip()).parent), granted.group(1))

    def test_the_two_helpers_copied_into_the_checkout_are_programs_whatever_the_copy_kept(self):
        self.assertIn("chmod +x .daneel/plugins/app/scripts/branch.sh .daneel/plugins/app/scripts/review-path.sh", REVIEW.read_text(encoding="utf-8"))
        self.session(MORE_TOOLS="", MORE_PROMPT="")
        for helper in ("branch.sh", "review-path.sh"):
            self.assertTrue(os.access(self.repo / ".daneel/plugins/app/scripts" / helper, os.X_OK), helper)

    def test_the_project_s_lines_and_tools_come_after_the_release_s(self):
        self.session(MORE_TOOLS='"Bash(shellcheck *)"\n"Bash(sort *)"', MORE_PROMPT="Include `docs/glossary.md` in your term checks.")
        out = self.outputs()
        end = re.match(r"prompt<<(PROMPT_[0-9a-f]{16})\n", out)[1]
        prompt, rest = out.split(f"\n{end}\n")
        self.assertTrue(prompt.endswith("Post nothing yourself: the workflow posts the saved file.\nInclude `docs/glossary.md` in your term checks."))
        tools = rest.strip()
        self.assertTrue(tools.startswith('tools="Read" "Grep" "Glob"'))
        self.assertTrue(tools.endswith('"Bash(tail *)" "Bash(shellcheck *)" "Bash(sort *)"'), tools[-80:])
        self.assertEqual(tools.count("\n"), 0)

    def test_a_repository_that_tracks_daneel_s_folder_is_refused(self):
        (self.repo / ".daneel").mkdir()
        (self.repo / ".daneel/x").write_text("x\n")
        git(self.repo, "add", ".daneel")
        result = self.step(REVIEW, "Put this release's plugin in the checkout")
        self.assertEqual(result.returncode, 1)
        self.assertIn("tracks .daneel/", result.stdout)

    def test_no_token_fails_the_job(self):
        self.assertEqual(self.step(REVIEW, "Require the session's token", TOKEN="").returncode, 1)
        self.assertEqual(self.step(REVIEW, "Require the session's token", TOKEN="t").returncode, 0)

    def test_the_lanes_come_from_the_diff_against_the_base(self):
        result = self.step(LANES, "Map the changed files to reviewer lanes", BASE="trunk", ACTOR="someone")
        self.assertEqual(result.returncode, 0, result.stderr)
        lanes = json.loads(self.outputs().removeprefix("lanes="))
        self.assertTrue(lanes["backend"] and lanes["arch"])
        self.assertFalse(lanes["frontend"])

    def test_the_lane_settings_are_the_base_branch_s(self):
        """A pull request that removes its lanes' settings is read with the base's."""
        git(self.repo, "checkout", "-q", "trunk")
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/daneel.json").write_text(json.dumps({"review": {"lanes": {"infra": ["^src/"]}}}))
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "settings")
        git(self.repo, "update-ref", "refs/remotes/origin/trunk", "trunk")
        git(self.repo, "checkout", "-qb", "feat/y")
        (self.repo / ".claude/daneel.json").write_text("{}")
        (self.repo / "src/a.rs").write_text("fn a() { c() }\n")
        git(self.repo, "commit", "-qam", "work")
        result = self.step(LANES, "Map the changed files to reviewer lanes", BASE="trunk", ACTOR="someone")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(self.outputs().removeprefix("lanes="))["infra"])

    def test_a_dependabot_pull_request_gets_no_lane(self):
        result = self.step(LANES, "Map the changed files to reviewer lanes", BASE="trunk", ACTOR="dependabot[bot]")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outputs().strip(), "lanes={}")


class TheActions(unittest.TestCase):
    """What a project's workflow gets from one pin."""

    def test_the_session_runs_on_the_model_and_the_turns_the_owner_decided(self):
        text = REVIEW.read_text(encoding="utf-8")
        self.assertIn("--model claude-sonnet-5-5\n", text)
        self.assertIn("--max-turns 80\n", text)
        self.assertEqual(len(re.findall(r"--model\b", text)), 1)
        self.assertEqual(len(re.findall(r"--max-turns\b", text)), 1)

    def test_every_action_it_calls_is_pinned_by_commit_with_its_version_beside(self):
        used = re.findall(r"^\s+uses: (\S+)(.*)$", REVIEW.read_text(encoding="utf-8") + LANES.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertEqual([name.split("@")[0] for name, _ in used], ["anthropics/claude-code-action", "actions/upload-artifact"])
        for name, comment in used:
            self.assertRegex(name, r"@[0-9a-f]{40}$")
            self.assertRegex(comment, r"^ # v\d+\.\d+\.\d+$")

    def test_no_shell_step_holds_an_expression_and_no_step_reads_a_secret(self):
        """An expression inside a script is filled before the shell reads it: a branch name
        or a title would run as code. Each value reaches a script through `env`."""
        for action in (REVIEW, LANES):
            for shell in runs(action):
                self.assertNotIn("${{", shell, action.name)
            self.assertNotIn("secrets.", action.read_text(encoding="utf-8").split("\nruns:\n", 1)[1])

    def test_every_script_a_step_runs_is_one_this_plugin_ships(self):
        text = REVIEW.read_text(encoding="utf-8") + LANES.read_text(encoding="utf-8")
        named = set(re.findall(r'(?:\$GITHUB_ACTION_PATH/\.\./\.\.|\.daneel/plugins/app)/scripts/([\w.-]+)', text.split("\nruns:\n", 1)[1]))
        named |= set(re.findall(r'(?:\$GITHUB_ACTION_PATH/\.\./\.\.|\.daneel/plugins/app)/scripts/([\w.-]+)', text.split("\nruns:\n", 2)[2]))
        self.assertEqual(named, {"lane-reviewed.py", "review-prepare.sh", "review-prompt.sh", "review-tools.sh",
                                 "review-report.py", "review-lanes.sh", "branch.sh", "review-path.sh"})
        for name in named:
            self.assertTrue((APP / "scripts" / name).is_file(), name)

    def test_the_plugin_put_in_the_checkout_is_the_folder_the_scripts_are_under(self):
        """`$GITHUB_ACTION_PATH/../../..` is `plugins/`: copied to `.daneel/plugins`, the
        scripts run from `.daneel/plugins/app/scripts`."""
        self.assertEqual((REVIEW.parent / "../../..").resolve(), APP.parent)
        self.assertEqual((REVIEW.parent / "../../scripts").resolve(), APP / "scripts")
        self.assertEqual((LANES.parent / "../../scripts").resolve(), APP / "scripts")
        self.assertIn('plugins=$(cd "$GITHUB_ACTION_PATH/../../.." && pwd -P)', REVIEW.read_text(encoding="utf-8"))
        self.assertIn('cp -R "$plugins" .daneel/plugins', REVIEW.read_text(encoding="utf-8"))

    def test_every_input_a_step_reads_is_declared(self):
        for action in (REVIEW, LANES):
            text = action.read_text(encoding="utf-8")
            declared = set(re.findall(r"^  ([a-z-]+):$", text.split("\ninputs:\n", 1)[1].split("\nruns:\n")[0].split("\noutputs:\n")[0], re.MULTILINE))
            read = set(re.findall(r"inputs\.([a-z-]+)", text.split("\nruns:\n", 1)[1]))
            self.assertTrue(read <= declared, (action.name, read - declared))
            self.assertEqual(declared - read, set(), action.name)

    def test_the_report_is_posted_after_a_failed_session_and_not_after_a_failed_preparation(self):
        post = next(step for step in steps(REVIEW) if step.startswith("name: Post the report"))
        self.assertIn("if: ${{ !cancelled() && steps.session.outcome == 'success' }}", post)

    def test_a_dependabot_pull_request_gets_no_lane(self):
        self.assertIn('if [ "$ACTOR" = "dependabot[bot]" ]; then\n          lanes=\'{}\'', LANES.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

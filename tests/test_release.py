"""Tests for the release skill's release.py and run-batch's batch-end.sh — run with `python3 -m unittest discover -s tests`.

No network, no tag or push outside a throwaway repository: git and gh are answered by mocks,
and batch-end.sh runs against a bare repository in a temporary folder.
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILLS = Path(__file__).resolve().parents[1] / "plugins/app/skills"
SCRIPTS = SKILLS / "run-batch/scripts"
SPEC = importlib.util.spec_from_file_location("release", SKILLS / "release/scripts/release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)

ROOT = Path(".")


def commits(*messages):
    return [release.parse_commit(message) for message in messages]


class Versions(unittest.TestCase):
    def test_only_a_feat_or_a_fix_is_released(self):
        self.assertIsNone(release.next_version("1.2.3", commits("chore: tidy", "docs: say it", "refactor!: rename")))

    def test_a_fix_moves_the_patch_a_feat_the_minor_a_breaking_one_the_major(self):
        self.assertEqual(release.next_version("1.2.3", commits("fix: a", "chore: b")), "1.2.4")
        self.assertEqual(release.next_version("1.2.3", commits("fix: a", "feat: b")), "1.3.0")
        self.assertEqual(release.next_version("1.2.3", commits("feat!: a", "fix: b")), "2.0.0")
        self.assertEqual(release.next_version("1.2.3", commits("fix: a\n\nBREAKING CHANGE: b")), "2.0.0")

    def test_a_title_is_its_first_line_and_a_scope_is_kept(self):
        commit = release.parse_commit("feat(orders): split an order\n\nRule ORD-1, backend only.")
        self.assertEqual((commit["type"], commit["scope"], commit["title"]), ("feat", "orders", "split an order"))
        self.assertEqual(release.parse_commit("Merge branch x")["type"], "other")


class RequiredChecks(unittest.TestCase):
    def test_a_missing_file_stops_the_release_as_it_stops_merge_py(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(release.Stop):
                release.required_checks(Path(folder))

    def test_checks_that_are_not_a_list_of_names_stop_the_release(self):
        for body in ('{"checks": "Quality"}', '{"checks": []}', '{"checks": [1]}'):
            with tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "required-checks.json").write_text(body)
                with self.assertRaises(release.Stop):
                    release.required_checks(Path(folder))

    def test_the_file_names_the_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "required-checks.json").write_text('{"checks": ["Quality"]}')
            self.assertEqual(release.required_checks(Path(folder)), ["Quality"])


class Changelog(unittest.TestCase):
    def test_the_entry_lists_breaking_then_added_then_fixed_scope_first(self):
        entry = release.changelog_entry("2.0.0", "2026-10-25", commits(
            "feat(orders): split an order in two",
            "fix: removing one line no longer deletes the whole",
            "chore: not a user's",
            "feat!: the export is one file",
        ))
        self.assertEqual(entry, (
            "## [2.0.0] - 2026-10-25\n\n"
            "### ⚠️ BREAKING CHANGES\n\n- the export is one file\n\n"
            "### Added\n\n- [orders] split an order in two\n- the export is one file\n\n"
            "### Fixed\n\n- removing one line no longer deletes the whole\n\n"
        ))

    def test_the_entry_goes_above_the_newest_section_under_the_header(self):
        existing = "# Changelog\n\nIntro.\n\n## [1.0.0] - 2026-10-01\n\n### Fixed\n\n- old\n"
        entry = "## [1.0.1] - 2026-10-25\n\n### Fixed\n\n- new\n\n"
        self.assertEqual(release.changelog_with(existing, entry),
                         "# Changelog\n\nIntro.\n\n" + entry + "## [1.0.0] - 2026-10-01\n\n### Fixed\n\n- old\n")
        self.assertTrue(release.changelog_with(None, entry).startswith("# Changelog\n"))

    def test_a_first_section_ends_the_file_in_a_single_newline(self):
        entry = "## [0.2.0] - 2026-11-28\n\n### Added\n\n- the first feature\n\n"
        self.assertEqual(release.changelog_with(None, entry), release.CHANGELOG_INTRO + entry[:-1])
        self.assertEqual(release.changelog_with("# Changelog\n\nIntro.\n", entry),
                         "# Changelog\n\nIntro.\n\n" + entry[:-1])

    def test_the_notes_are_the_section_of_the_version(self):
        text = "# Changelog\n\n## [0.24.0] - d\n\n### Added\n\n- a\n\n## [0.23.0] - d\n\n### Fixed\n\n- b\n"
        self.assertEqual(release.notes(text, "v0.24.0"), "### Added\n\n- a")
        self.assertEqual(release.notes(text, "0.23.0"), "### Fixed\n\n- b")
        self.assertIsNone(release.notes(text, "v0.25.0"))
        self.assertIsNone(release.notes(text, "0.2"), "a prefix of a version is not that version")


class VersionFiles(unittest.TestCase):
    def test_the_lockfile_states_the_version_in_its_two_places_and_nothing_else_moves(self):
        lock = {"name": "app", "version": "0.0.0", "lockfileVersion": 3, "packages": {
            "": {"name": "app", "version": "0.0.0", "dependencies": {"é": "1.0.0"}},
            "node_modules/é": {"version": "1.0.0"},
        }}
        written = release.with_version("package-lock.json", json.dumps(lock, indent=2, ensure_ascii=False) + "\n", "0.4.0")
        lock["version"] = lock["packages"][""]["version"] = "0.4.0"
        self.assertEqual(written, json.dumps(lock, indent=2, ensure_ascii=False) + "\n")

    def test_a_lockfile_of_another_shape_is_not_rewritten(self):
        with self.assertRaises(release.Stop):
            release.with_version("package-lock.json", '{"version": "1.0.0"}', "1.1.0")

    def test_a_json_file_states_its_top_level_version(self):
        text = '{\n  "productName": "App",\n  "version": "1.0.0",\n  "app": {"version": "x"}\n}\n'
        self.assertEqual(json.loads(release.with_version("src-tauri/tauri.conf.json", text, "1.1.0"))["version"], "1.1.0")

    def test_an_empty_changelog_takes_the_intro(self):
        self.assertTrue(release.changelog_with("\n", "## [1.0.0]\n").startswith(release.CHANGELOG_INTRO))

    def test_a_dependency_at_the_same_version_before_the_top_level_one_stays(self):
        text = '{"engines": {"x": {"version": "1.0.0"}}, "version": "1.0.0"}'
        self.assertEqual(release.with_version("package.json", text, "1.1.0"),
                         '{"engines": {"x": {"version": "1.0.0"}}, "version": "1.1.0"}')

    def test_a_lockfile_moves_its_two_versions_and_no_dependency(self):
        text = ('{"name": "a", "version": "1.0.0", "packages": {"node_modules/b": {"version": "1.0.0"},'
                ' "": {"name": "a", "version": "1.0.0"}}}')
        moved = json.loads(release.with_version("package-lock.json", text, "1.1.0"))
        self.assertEqual(moved["version"], "1.1.0")
        self.assertEqual(moved["packages"][""]["version"], "1.1.0")
        self.assertEqual(moved["packages"]["node_modules/b"]["version"], "1.0.0")

    def test_a_crlf_file_keeps_its_line_ends(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "package.json"
            path.write_bytes(b'{\r\n  "version": "1.0.0"\r\n}\r\n')
            text, crlf = release.read_file(path)
            release.write_file(path, release.with_version("package.json", text, "1.1.0"), crlf)
            self.assertEqual(path.read_bytes(), b'{\r\n  "version": "1.1.0"\r\n}\r\n')

    def test_a_json_file_moves_nothing_but_its_version(self):
        text = '{"name": "a", "version": "1.0.0", "files": ["dist"],\n  "deps": {"b": {"version": "1.0.0"}}}'
        self.assertEqual(release.with_version("package.json", text, "1.1.0"),
                         text.replace('"version": "1.0.0", "files"', '"version": "1.1.0", "files"'))

    def test_a_json_file_keeps_its_indent(self):
        text = '{\n    "name": "a",\n    "version": "1.0.0"\n}\n'
        self.assertEqual(release.with_version("tauri.conf.json", text, "1.1.0"), text.replace("1.0.0", "1.1.0"))
        self.assertEqual(release.read_version("package.json", '{"version": "3.2.1"}'), "3.2.1")

    def test_cargo_moves_the_package_version_alone(self):
        text = ('[package]\nname = "app"\nauthors = ["me"]\nrust-version = "1.80"\nversion = "1.0.0"\n\n'
                '[dependencies]\nserde = { version = "1.0.0" }\n[dependencies.x]\nversion = "1.0.0"\n')
        written = release.with_version("src-tauri/Cargo.toml", text, "1.1.0")
        self.assertEqual(written, text.replace('version = "1.0.0"\n\n', 'version = "1.1.0"\n\n', 1))
        self.assertEqual(release.read_version("Cargo.toml", text), "1.0.0")
        with self.assertRaises(release.Stop):
            release.with_version("Cargo.toml", '[workspace]\nversion = "1.0.0"\n', "1.1.0")

    def test_an_unknown_file_or_setting_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".claude").mkdir()
            settings = Path(folder) / ".claude" / "daneel.json"
            settings.write_text(json.dumps({"release": {"version_files": ["VERSION"]}}))
            with self.assertRaises(SystemExit):
                release.load_settings(Path(folder))
            settings.write_text(json.dumps({"release": {"changelog_path": "x"}}))
            with self.assertRaises(SystemExit):
                release.load_settings(Path(folder))
            settings.write_text(json.dumps({"run-batch": {"version_files": ["package.json", "src-tauri/Cargo.toml"]}}))
            with self.assertRaises(SystemExit) as stopped:   # the key these settings had: never read as defaults
                release.load_settings(Path(folder))
            self.assertIn("name it `release`", str(stopped.exception))
            settings.write_text(json.dumps({"release": {"changelog": "docs/CHANGES.md", "release_check": "release-check"}}))
            loaded = release.load_settings(Path(folder))
            self.assertEqual((loaded["changelog"], loaded["version_files"]), ("docs/CHANGES.md", ["package.json"]))


def run_record(name, status="completed", conclusion="success", run_id=1):
    return {"name": name, "status": status, "conclusion": conclusion, "id": run_id,
            "html_url": f"https://example.invalid/runs/{run_id}"}


class Runs(unittest.TestCase):
    def test_green_runs_are_no_obstacle(self):
        self.assertEqual(release.runs_in_the_way([run_record("Quality"), run_record("E2E", conclusion="skipped", run_id=2)]), [])

    def test_an_unfinished_or_failed_run_is_named(self):
        obstacles = release.runs_in_the_way([
            run_record("Quality", status="in_progress", conclusion=None), run_record("E2E", conclusion="failure", run_id=2)])
        self.assertEqual(len(obstacles), 2)
        self.assertIn("E2E: failure", obstacles[0])
        self.assertIn("Quality: not finished (in_progress)", obstacles[1])

    def test_the_newest_run_of_a_workflow_counts_and_none_at_all_is_an_obstacle(self):
        self.assertEqual(release.runs_in_the_way([run_record("E2E", conclusion="failure", run_id=2), run_record("E2E", run_id=7)]), [])
        self.assertEqual(len(release.runs_in_the_way([run_record("E2E", run_id=2), run_record("E2E", conclusion="cancelled", run_id=7)])), 1)
        self.assertEqual(len(release.runs_in_the_way([])), 1)

    def test_checks_are_pending_until_listed_and_all_ended(self):
        self.assertEqual(release.checks_verdict([])[0], "pending")
        self.assertEqual(release.checks_verdict([{"bucket": "pass"}, {"bucket": "pending"}])[0], "pending")
        self.assertEqual(release.checks_verdict([{"bucket": "pass"}, {"bucket": "skipping"}])[0], "green")
        self.assertEqual(release.checks_verdict([{"name": "Quality", "bucket": "pass"}], ["Quality", "Review"])[0], "pending")
        self.assertEqual(release.checks_verdict([{"name": "Quality", "bucket": "pass"}], ["Quality"])[0], "green")
        verdict, failed = release.checks_verdict([{"name": "Quality", "bucket": "fail", "link": "l"}, {"bucket": "pending"}])
        self.assertEqual((verdict, len(failed)), ("red", 1))


class GitHub:
    """Answers each command as git and gh would; records them in order."""

    def __init__(self, **answers):
        self.ran, self.answers = [], answers

    def __call__(self, command, **_):
        command = [str(part) for part in command]
        self.ran.append(command)
        for prefix, (code, out) in self.answers.items():
            if " ".join(command).startswith(prefix):
                return subprocess.CompletedProcess(command, code, stdout=out, stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def did(self, *start):
        return any(command[: len(start)] == list(start) for command in self.ran)


def main_head(**more):
    return GitHub(**{
        "git rev-parse --abbrev-ref": (0, "main\n"),
        "git rev-parse": (0, "abc123\n"),
        "gh api": (0, json.dumps({"workflow_runs": [run_record("Quality")]})),
        **more,
    })


class FreshMain(unittest.TestCase):
    def test_a_clean_fresh_main_whose_runs_are_green_passes(self):
        github = main_head()
        with mock.patch.object(release.subprocess, "run", side_effect=github):
            release.fresh_main(ROOT)
        self.assertIn("repos/{owner}/{repo}/actions/runs?head_sha=abc123&per_page=100", github.ran[-1])

    def test_another_branch_a_dirty_tree_or_a_red_run_stops_it(self):
        for answers in (
            {"git rev-parse --abbrev-ref": (0, "fix/x\n")},
            {"git status": (0, " M CHANGELOG.md\n")},
            {"gh api": (0, json.dumps({"workflow_runs": [run_record("Quality", conclusion="failure")]}))},
            {"gh api": (0, "not json")},
            {"gh api": (1, "")},
        ):
            with mock.patch.object(release.subprocess, "run", side_effect=main_head(**answers)):
                with self.assertRaises(release.Stop):
                    release.fresh_main(ROOT)

    def test_a_main_behind_origin_stops_it(self):
        heads = iter(["abc\n", "def\n"])
        def answer(command, **_):
            if command[:2] == ["git", "rev-parse"] and "--abbrev-ref" not in command:
                return subprocess.CompletedProcess(command, 0, stdout=next(heads), stderr="")
            return main_head()(command)
        with mock.patch.object(release.subprocess, "run", side_effect=answer):
            with self.assertRaises(release.Stop):
                release.fresh_main(ROOT)


class ThroughAPullRequest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(release, "required_checks", return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)

    def github(self, checks="pass", landed="chore: release v0.12.0", same_tree=0):
        return GitHub(**{
            "git rev-parse": (0, "abc123\n"),
            "gh pr create": (0, "https://github.com/o/r/pull/42\n"),
            "gh pr checks": (0, json.dumps([{"name": "Quality", "bucket": checks, "link": "l"}])),
            "git log -1": (0, landed + "\n"),
            "git diff --quiet": (same_tree, ""),
        })

    def land(self, github):
        with mock.patch.object(release.subprocess, "run", side_effect=github), contextlib.redirect_stdout(io.StringIO()):
            release.land(ROOT, "0.12.0", ["package.json", "CHANGELOG.md"])

    def test_the_release_lands_through_its_pull_request_then_is_tagged(self):
        github = self.github()
        self.land(github)
        self.assertIn(["gh", "pr", "merge", "42", "--rebase", "--match-head-commit", "abc123"], github.ran)
        steps = [command[:3] for command in github.ran]
        self.assertLess(steps.index(["gh", "pr", "merge"]), steps.index(["git", "tag", "-a"]))
        self.assertIn(["git", "tag", "-a", "v0.12.0", "-m", "Version 0.12.0", "main"], github.ran)
        self.assertIn(["git", "push", "--quiet", "origin", "refs/tags/v0.12.0"], github.ran)
        self.assertFalse(any(c[:2] == ["git", "push"] and "main" in c for c in github.ran), "nothing is pushed to main")
        self.assertFalse(any("--no-verify" in c for c in github.ran), "no hook is bypassed")
        self.assertFalse(github.did("gh", "release"), "landing makes no release")

    def test_a_release_whose_checks_fail_is_neither_merged_nor_tagged(self):
        github = self.github(checks="fail")
        with self.assertRaises(release.Stop):
            self.land(github)
        self.assertFalse(github.did("gh", "pr", "merge"))
        self.assertFalse(github.did("git", "tag"))

    def test_a_main_head_other_than_the_release_commit_is_not_tagged(self):
        for github in (self.github(landed="fix: someone else"), self.github(same_tree=1)):
            with self.assertRaises(release.Stop):
                self.land(github)
            self.assertFalse(github.did("git", "tag"))

    def test_pending_checks_are_waited_for(self):
        answers = iter(["[]", json.dumps([{"bucket": "pending"}]), json.dumps([{"bucket": "pass"}])])
        def answer(command, **_):
            out = next(answers) if command[:3] == ["gh", "pr", "checks"] else ""
            return subprocess.CompletedProcess(command, 0, stdout=out, stderr="")
        with mock.patch.object(release.subprocess, "run", side_effect=answer), \
                mock.patch.object(release, "sleep") as slept:
            release.wait_for_checks(ROOT, "42")
        self.assertEqual(slept.call_count, 2)

    def test_no_checks_reported_yet_is_waited_for(self):
        # gh 2.103.3, measured 2026-11-08: a pull request with no checks exits 1 with this line.
        answers = iter([(1, "", "no checks reported on the 'chore/release-v0.12.0' branch\n"),
                        (0, json.dumps([{"bucket": "pass"}]), "")])
        def answer(command, **_):
            code, out, err = next(answers) if command[:3] == ["gh", "pr", "checks"] else (0, "", "")
            return subprocess.CompletedProcess(command, code, stdout=out, stderr=err)
        with mock.patch.object(release.subprocess, "run", side_effect=answer), \
                mock.patch.object(release, "sleep") as slept:
            release.wait_for_checks(ROOT, "42")
        self.assertEqual(slept.call_count, 1)

    def test_an_answer_that_is_not_json_stops(self):
        def answer(command, **_):
            out = "validate\tpass\n" if command[:3] == ["gh", "pr", "checks"] else ""
            return subprocess.CompletedProcess(command, 0, stdout=out, stderr="")
        with mock.patch.object(release.subprocess, "run", side_effect=answer), \
                mock.patch.object(release, "sleep") as slept:
            with self.assertRaises(release.Stop) as stopped:
                release.wait_for_checks(ROOT, "42")
        self.assertEqual(slept.call_count, 0)
        self.assertIn("answered no JSON", str(stopped.exception))

    def test_a_gh_without_checks_json_stops_at_once_and_says_why(self):
        # gh 2.46.0 has no `gh pr checks --json`: it printed this and exited 1, and the
        # release then waited an hour on checks that were green.
        github = GitHub(**{
            "git rev-parse": (0, "abc123\n"),
            "gh pr create": (0, "https://github.com/o/r/pull/42\n"),
            "gh pr checks": (1, ""),
        })
        def answer(command, **kwargs):
            done = github(command, **kwargs)
            if command[:3] == ["gh", "pr", "checks"]:
                return subprocess.CompletedProcess(command, 1, stdout="", stderr="unknown flag: --json\n")
            return done
        with mock.patch.object(release.subprocess, "run", side_effect=answer), \
                mock.patch.object(release, "sleep") as slept, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(release.Stop) as stopped:
                release.land(ROOT, "0.12.0", ["package.json", "CHANGELOG.md"])
        self.assertEqual(slept.call_count, 0)
        self.assertIn("unknown flag: --json", str(stopped.exception))
        self.assertIn("gh 2.50.0 or newer", str(stopped.exception))
        self.assertFalse(github.did("gh", "pr", "merge"))
        self.assertFalse(github.did("git", "tag"))


class Draft(unittest.TestCase):
    def project(self, folder, workflow=None):
        root = Path(folder)
        (root / "CHANGELOG.md").write_text("# Changelog\n\n## [1.1.0] - d\n\n### Added\n\n- a\n")
        return root, {**release.SETTINGS, "release_workflow": workflow}

    def draft(self, root, settings, github):
        with mock.patch.object(release.subprocess, "run", side_effect=github), \
                mock.patch.object(release, "sleep"), contextlib.redirect_stdout(io.StringIO()) as said:
            release.draft(root, settings, "v1.1.0")
        return said.getvalue()

    def test_without_a_workflow_the_draft_is_made_here_never_published(self):
        with tempfile.TemporaryDirectory() as folder:
            root, settings = self.project(folder)
            github = GitHub(**{"gh release create": (0, "https://github.com/o/r/releases/v1.1.0\n")})
            said = self.draft(root, settings, github)
        create = next(c for c in github.ran if c[:3] == ["gh", "release", "create"])
        self.assertIn("--draft", create)
        self.assertIn("Everything is made except the publishing", said)
        self.assertFalse(any("--draft=false" in c or "publish" in " ".join(c) for c in github.ran))

    def test_with_a_workflow_its_draft_gets_the_notes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, settings = self.project(folder, workflow="release.yml")
            github = GitHub(**{
                "gh run list": (0, json.dumps([{"databaseId": 9, "status": "completed", "conclusion": "success", "url": "u"}])),
                "gh release view": (0, json.dumps({"isDraft": True, "url": "r"})),
            })
            said = self.draft(root, settings, github)
        self.assertIn(["gh", "run", "list", "--workflow", "release.yml", "--branch", "v1.1.0"], [c[:7] for c in github.ran])
        self.assertTrue(github.did("gh", "release", "edit", "v1.1.0", "--notes-file"))
        self.assertFalse(github.did("gh", "release", "create"))
        self.assertIn("run u", said)

    def test_a_failed_workflow_or_a_published_release_stops_it(self):
        failed = [{"databaseId": 9, "status": "completed", "conclusion": "failure", "url": "u"}]
        done = [{"databaseId": 9, "status": "completed", "conclusion": "success", "url": "u"}]
        for github in (
            GitHub(**{"gh run list": (0, json.dumps(failed))}),
            GitHub(**{"gh run list": (0, json.dumps(done)), "gh release view": (0, json.dumps({"isDraft": False}))}),
        ):
            with tempfile.TemporaryDirectory() as folder:
                root, settings = self.project(folder, workflow="release.yml")
                with self.assertRaises(release.Stop):
                    self.draft(root, settings, github)
            self.assertFalse(github.did("gh", "release", "edit"))


class Main(unittest.TestCase):
    def test_nothing_to_release_exits_3_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "package.json").write_text('{"version": "1.0.0"}')
            github = GitHub(**{"git describe": (0, "v1.0.0\n"), "git log": (0, "chore: a\x00docs: b\x00")})
            with mock.patch.object(release, "project_root", return_value=Path(folder)), \
                    mock.patch.object(release.subprocess, "run", side_effect=github), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(release.main(["--preview"]), 3)
        self.assertIn(["git", "describe", "--tags", "--abbrev=0", "--match", "v*"], github.ran)
        self.assertFalse(github.did("git", "fetch"), "a preview is read-only")

    def test_a_preview_names_the_next_version(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "package.json").write_text('{"version": "1.0.0"}')
            github = GitHub(**{"git describe": (1, ""), "git log": (0, "feat: a\x00")})
            with mock.patch.object(release, "project_root", return_value=Path(folder)), \
                    mock.patch.object(release.subprocess, "run", side_effect=github), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(release.main(["--preview"]), 0)
        self.assertIn("1.0.0 → 1.1.0", said.getvalue())
        self.assertIn(["git", "log", "HEAD", "--format=%B%x00"], github.ran)


class LandedWithoutATag(unittest.TestCase):
    TAG = ["git", "tag", "-a", "v1.1.0", "-m", "Version 1.1.0", "abc123"]
    PUSH = ["git", "push", "--quiet", "origin", "refs/tags/v1.1.0"]

    def github(self, **more):
        return GitHub(**{"git log -1": (0, "abc123\n"), "git ls-remote": (2, ""),
                         "git rev-parse --verify": (1, ""), **more})

    def main(self, github, *args):
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / "package.json"
            package.write_text('{"version": "1.1.0"}')
            with mock.patch.object(release, "project_root", return_value=Path(folder)), \
                    mock.patch.object(release, "fresh_main"), mock.patch.object(release, "draft") as drafted, \
                    mock.patch.object(release.subprocess, "run", side_effect=github), \
                    contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(io.StringIO()):
                code = release.main(list(args))
            self.assertEqual(package.read_text(), '{"version": "1.1.0"}', "no second bump")
        return code, drafted, said.getvalue()

    def test_its_commit_is_tagged_and_the_draft_made_with_no_second_release(self):
        github = self.github()
        code, drafted, _ = self.main(github)
        self.assertEqual(code, 0)
        self.assertIn(["git", "log", "-1", "--format=%H", "--grep", "^chore: release v1\\.1\\.0$"], github.ran)
        self.assertIn(self.TAG, github.ran)
        self.assertIn(self.PUSH, github.ran)
        self.assertEqual(drafted.call_args.args[2], "v1.1.0")
        self.assertFalse(github.did("gh", "pr", "create"))
        self.assertFalse(any(c[:2] == ["git", "push"] and "main" in c for c in github.ran), "nothing is pushed to main")

    def test_a_preview_says_so_and_tags_nothing(self):
        github = self.github()
        code, drafted, said = self.main(github, "--preview")
        self.assertEqual(code, 0)
        self.assertIn("v1.1.0 is on main", said)
        self.assertFalse(github.did("git", "tag"))
        self.assertFalse(github.did("git", "push"))
        drafted.assert_not_called()

    def test_a_tag_left_by_a_failed_push_is_pushed_as_it_is(self):
        github = self.github(**{"git rev-parse --verify": (0, "abc123\n")})
        self.assertEqual(self.main(github)[0], 0)
        self.assertFalse(github.did("git", "tag"))
        self.assertIn(self.PUSH, github.ran)

    def test_a_local_tag_on_another_commit_stops_it(self):
        github = self.github(**{"git rev-parse --verify": (0, "def456\n")})
        code, drafted, _ = self.main(github)
        self.assertEqual(code, 1)
        self.assertFalse(github.did("git", "push"))
        drafted.assert_not_called()

    def test_tags_that_cannot_be_read_stop_it(self):
        github = self.github(**{"git ls-remote": (128, "")})
        self.assertEqual(self.main(github)[0], 1)
        self.assertFalse(github.did("git", "tag"))

    def test_a_pushed_tag_leaves_the_ordinary_way(self):
        github = GitHub(**{"git log -1": (0, "abc123\n"), "git ls-remote": (0, "x refs/tags/v1.1.0\n"),
                           "git describe": (0, "v1.1.0\n"), "git log": (0, "chore: a\x00")})
        self.assertEqual(self.main(github, "--preview")[0], 3)
        self.assertFalse(github.did("git", "tag"))


class UsageLogTemplate(unittest.TestCase):
    # Under BSD `date`, `%N` prints a literal N; the start must not depend on it.
    def test_a_line_is_written_when_date_has_no_nanoseconds(self):
        templates = SCRIPTS.parents[3] / "flow/skills/init/templates"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "bin").mkdir()
            fake = root / "bin" / "date"
            fake.write_text('#!/bin/sh\necho 1700000000.N\n')
            fake.chmod(0o755)
            for name in ("usage-log.sh", "usage_log.py"):
                (root / name).write_text((templates / name).read_text(encoding="utf-8"), encoding="utf-8")
            script = root / "tool.sh"
            script.write_text('set -euo pipefail\n. "$(dirname "${BASH_SOURCE[0]}")/usage-log.sh"\n')
            log = root / "usage.log"
            env = {**os.environ, "PATH": f"{root / 'bin'}:{os.environ['PATH']}", "USAGE_LOG": str(log)}
            env.pop("CI", None)
            subprocess.run(["bash", str(script)], check=True, env=env)
            self.assertIn("tool.sh", log.read_text(encoding="utf-8"))


class Bare(unittest.TestCase):
    """A checkout and its bare origin in a temporary folder: nothing real is tagged."""

    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=self.env)

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                    "GIT_COMMITTER_EMAIL": "t@t"}
        self.origin, self.work = base / "origin.git", base / "work"
        self.git(base, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(base, "clone", "-q", str(self.origin), str(self.work))
        self.git(self.work, "switch", "-q", "-c", "main")
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "chore: start")
        self.git(self.work, "push", "-q", "origin", "main")

    def tearDown(self):
        self.folder.cleanup()


class BatchEnd(Bare):
    """batch-end.sh against the bare repository. A stand-in `gh` first on PATH answers the
    runs of `main` (`runs`) and, once `board` is called, the one read of the Project."""

    def setUp(self):
        super().setUp()
        base = Path(self.folder.name)
        (base / "bin").mkdir()
        self.env["PATH"] = f"{base / 'bin'}{os.pathsep}{self.env['PATH']}"
        self.calls = base / "gh.calls"
        self.stand_in("exit 1")
        workflow = self.work / ".github/workflows/quality.yml"
        workflow.parent.mkdir(parents=True)
        workflow.touch()
        self.git(self.work, "add", ".github")
        self.git(self.work, "commit", "-q", "-m", "ci: check")
        self.git(self.work, "push", "-q", "origin", "main")
        self.runs()

    def stand_in(self, project):
        base = Path(self.folder.name)
        (base / "bin/gh").write_text(
            f'#!/bin/sh\ncase "$2" in\n*/actions/runs*) cat "{base}/runs"; exit ;;\nesac\n'
            f'echo "$1 $2" >> "{base}/gh.calls"\n{project}\n', encoding="utf-8")
        (base / "bin/gh").chmod(0o755)

    def runs(self, *conclusions):
        """The runs of `main`, oldest first; None: not finished."""
        (Path(self.folder.name) / "runs").write_text("".join(json.dumps({
            "id": n, "name": "Quality", "path": ".github/workflows/quality.yml", "conclusion": conclusion,
            "status": "completed" if conclusion else "in_progress", "head_sha": "abc12345",
            "created_at": f"2026-01-17T0{n}:00:00Z", "html_url": f"https://github.com/acme/shop/actions/runs/{n}"}) + "\n"
            for n, conclusion in enumerate(conclusions, 1)), encoding="utf-8")

    def test_a_red_main_is_not_tagged(self):
        self.runs("success", "failure")
        ended = self.batch_end()
        self.assertEqual((ended.returncode, ended.stdout), (1, ""))
        self.assertIn("main is red: Quality failed on abc1234: https://github.com/acme/shop/actions/runs/2", ended.stderr)
        self.assertIn("batch-end: nothing is tagged", ended.stderr)
        self.assertEqual(self.git(self.origin, "tag").stdout, "")

    def test_a_run_not_finished_is_named_and_the_batch_tagged(self):
        self.runs("success", None)
        ended = self.batch_end()
        self.assertEqual(ended.returncode, 0)
        self.assertIn("main: Quality is not finished on abc1234", ended.stderr)
        self.assertEqual(len(self.git(self.origin, "tag").stdout.split()), 1)

    def test_a_branch_that_deletes_the_failed_workflow_hides_nothing(self):
        self.runs("failure")
        (self.work / ".github/workflows/quality.yml").unlink()
        state = subprocess.run(["python3", str(SKILLS.parent / "scripts/main-state.py")], cwd=self.work, capture_output=True, text=True, env=self.env)
        self.assertEqual(state.returncode, 1)

    def test_a_main_green_again_is_tagged(self):
        self.runs("failure", "success")
        self.assertEqual(self.batch_end().returncode, 0)
        self.assertEqual(len(self.git(self.origin, "tag").stdout.split()), 1)

    def batch_end(self):
        return subprocess.run(["bash", str(SCRIPTS / "batch-end.sh")], cwd=self.work, capture_output=True, text=True, env=self.env)

    def test_a_fresh_main_is_tagged_once_per_commit(self):
        self.assertEqual(self.batch_end().returncode, 0)
        tags = self.git(self.origin, "tag").stdout.split()
        self.assertEqual(len(tags), 1)
        self.assertTrue(tags[0].startswith("batch/"))
        again = self.batch_end()
        self.assertEqual(again.returncode, 1)
        self.assertIn("already ends a batch", again.stderr)

    def test_a_second_batch_the_same_day_gets_its_own_tag(self):
        self.assertEqual(self.batch_end().returncode, 0)
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "chore: next")
        self.git(self.work, "push", "-q", "origin", "main")
        self.assertEqual(self.batch_end().returncode, 0)
        tags = sorted(self.git(self.origin, "tag").stdout.split())
        self.assertEqual(len(tags), 2)
        self.assertTrue(tags[1].endswith(".2"))

    def release(self, subject, tag):
        """A commit on `main`, pushed, with a release's tag on it."""
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", subject)
        self.git(self.work, "tag", "-a", tag, "-m", tag)
        self.git(self.work, "push", "-q", "origin", "main", f"refs/tags/{tag}")

    def test_a_release_made_before_the_batch_s_tag_does_not_stop_it(self):
        """Such a release is no batch end (#363): refused, the batch would have none."""
        self.assertEqual(self.batch_end().returncode, 0)
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "feat: the next batch's work")
        self.release("chore: release v1.1.0", "v1.1.0")
        self.assertEqual(self.batch_end().returncode, 0)
        self.assertEqual(len(self.git(self.origin, "tag", "--list", "batch/*").stdout.split()), 2)

    def test_a_release_cut_on_a_batch_s_end_gets_no_batch_tag(self):
        self.assertEqual(self.batch_end().returncode, 0)
        self.release("chore: release v1.1.0", "v1.1.0")
        again = self.batch_end()
        self.assertEqual(again.returncode, 1)
        self.assertIn("v1.1.0 already ends a batch", again.stderr)

    def test_with_no_batch_tag_a_release_ends_the_batch(self):
        self.release("chore: release v1.0.0", "v1.0.0")
        self.assertEqual(self.batch_end().returncode, 1)
        self.assertEqual(self.git(self.origin, "tag", "--list", "batch/*").stdout, "")

    def test_a_main_ahead_of_origin_is_not_tagged(self):
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "chore: local")
        self.assertEqual(self.batch_end().returncode, 1)
        self.assertEqual(self.git(self.origin, "tag").stdout, "")

    def board(self, *batches, answers=True):
        """The checkout names a Project, and a stand-in `gh` first on PATH answers the one
        read of it with an item per (Status, Batch), or fails. It writes each call to a file."""
        base = Path(self.folder.name)
        (self.work / ".claude").mkdir(exist_ok=True)
        (self.work / ".claude/daneel.json").write_text(json.dumps({"plan-batch": {"owner": "acme", "number": 7}}), encoding="utf-8")
        nodes = [{"id": f"I_{row}", "status": {"name": status}, "batch": {"text": batch} if batch else None,
                  "content": {"__typename": "Issue", "number": row, "title": "t", "labels": {"nodes": []}}}
                 for row, (status, batch) in enumerate(batches, 1)]
        (base / "answer.json").write_text(json.dumps({"data": {"repositoryOwner": {"projectV2": {
            "id": "P_1", "status": {"id": "F_status", "options": []}, "batch": {"id": "F_batch"},
            "items": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}}}}}), encoding="utf-8")
        self.stand_in(f'cat "{base}/answer.json"' if answers else "echo 'HTTP 502' >&2\nexit 1")

    def test_the_tag_takes_the_batch_s_name_on_the_project(self):
        """One name for a batch, on the board and in its tag (#382), whatever the day it ends."""
        self.board(("Done", "2026-01-17b"), ("In review", "2026-01-17b"), ("Done", "2026-01-18"))  # the batch of the first rows, not the name that sorts last
        ended = self.batch_end()
        self.assertEqual((ended.returncode, ended.stdout), (0, "batch-end: batch/2026-01-17b pushed\nleft: uncommitted or untracked: 1 file(s)\n"))
        self.assertEqual(self.git(self.origin, "tag").stdout, "batch/2026-01-17b\n")
        self.assertEqual(self.git(self.origin, "rev-parse", "batch/2026-01-17b^{commit}").stdout,
                         self.git(self.work, "rev-parse", "HEAD").stdout)
        self.assertEqual(self.calls.read_text(encoding="utf-8"), "api graphql\n")  # the Project is read once, and not written

    def test_a_name_a_tag_holds_is_refused_and_no_tag_moves(self):
        self.board(("Done", "2026-01-17"))
        self.assertEqual(self.batch_end().returncode, 0)
        first = self.git(self.origin, "rev-parse", "batch/2026-01-17").stdout
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "chore: next")
        self.git(self.work, "push", "-q", "origin", "main")
        again = self.batch_end()
        self.assertEqual((again.returncode, again.stdout), (1, ""))
        self.assertEqual(again.stderr, "batch-end: batch/2026-01-17 already ends a batch; nothing is tagged\n"
                                       "batch-end: on the Project, the owner gives the items of the batch that ends now a Batch no tag holds; this script then tags it\n")
        self.assertEqual(self.git(self.origin, "tag").stdout, "batch/2026-01-17\n")
        self.assertEqual(self.git(self.origin, "rev-parse", "batch/2026-01-17").stdout, first)

    def test_a_project_with_no_batch_is_tagged_by_the_day(self):
        self.board(("Inbox", None))
        ended = self.batch_end()
        self.assertEqual((ended.returncode, ended.stderr), (0, ""))
        self.assertRegex(self.git(self.origin, "tag").stdout, r"^batch/\d{4}-\d{2}-\d{2}\n$")

    def test_a_project_that_cannot_be_read_stops_it_and_nothing_is_tagged(self):
        self.board(answers=False)
        ended = self.batch_end()
        self.assertEqual(ended.returncode, 1)
        self.assertIn("project: gh api graphql (the read of the Project) failed: HTTP 502", ended.stderr)
        self.assertIn("batch-end: the batch's name could not be read from the Project; nothing is tagged", ended.stderr)
        self.assertEqual(self.git(self.origin, "tag").stdout, "")

    def test_a_batch_that_is_no_tag_name_is_refused(self):
        self.board(("Queued", "next week"))
        ended = self.batch_end()
        self.assertEqual(ended.returncode, 1)
        self.assertIn('the Project\'s Batch "next week" is no tag name', ended.stderr)
        self.assertEqual(self.git(self.origin, "tag").stdout, "")


class CleanRepo(Bare):
    """clean-repo.py against the bare repository. A stand-in `gh` first on PATH lists the pull requests of `pulls`."""

    def setUp(self):
        super().setUp()
        base = Path(self.folder.name)
        (base / "bin").mkdir()
        self.env["PATH"] = f"{base / 'bin'}{os.pathsep}{self.env['PATH']}"
        self.pulls = []
        (base / "bin/gh").write_text(f"""#!{sys.executable}
import json, sys
side, name = sys.argv[3:5]
if sys.argv[1:3] != ["pr", "list"] or sys.argv[5:] != ["--state", "all", "--limit", "100", "--json", "number,state,headRefOid,isCrossRepository"]:
    sys.exit("unexpected: " + " ".join(sys.argv[1:]))
print(json.dumps([pull for pull in json.load(open({str(base / 'pulls.json')!r})) if pull[side] == name]))
""", encoding="utf-8")
        (base / "bin/gh").chmod(0o755)

    def branch(self, name, state="MERGED", push=True, fork=False, into="main"):
        """A branch with one commit of its own, and the pull request made from it (state None: none)."""
        self.git(self.work, "switch", "-q", "-c", name, "main")
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", f"feat: {name}")
        tip = self.git(self.work, "rev-parse", "HEAD").stdout.strip()
        if push:
            self.git(self.work, "push", "-q", "origin", name)
        self.git(self.work, "switch", "-q", "main")
        if state:
            self.pulls.append({"number": len(self.pulls) + 1, "state": state, "headRefOid": tip, "isCrossRepository": fork, "--head": name, "--base": into})
        return tip

    def clean(self, code, cwd=None):
        (Path(self.folder.name) / "pulls.json").write_text(json.dumps(self.pulls), encoding="utf-8")
        done = subprocess.run([sys.executable, str(SCRIPTS / "clean-repo.py")], cwd=cwd or self.work, capture_output=True, text=True, env=self.env)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout.splitlines() or done.stderr.splitlines()

    def heads(self, where):
        return self.git(where, "for-each-ref", "--format=%(refname:short)", "refs/heads").stdout.split()

    def test_a_merged_branch_goes_here_and_on_origin(self):
        self.branch("feat/12-cancel")
        self.assertEqual(self.clean(0), ["deleted: branch feat/12-cancel (PR #1)", "deleted: branch origin/feat/12-cancel (PR #1)", "clean: nothing is left"])
        self.assertEqual((self.heads(self.work), self.heads(self.origin)), (["main"], ["main"]))
        self.assertEqual(self.clean(0), ["clean: nothing is left"])

    def test_the_remote_branch_is_deleted_by_this_very_push(self):
        self.branch("feat/12-cancel")
        trace = Path(self.folder.name) / "trace"
        self.env["GIT_TRACE2_EVENT"] = str(trace)
        self.clean(0)
        pushes = [event["argv"] for line in trace.read_text().splitlines() if (event := json.loads(line))["event"] == "start" and event["argv"][1:2] == ["push"]]
        self.assertEqual(pushes, [["git", "push", "--quiet", "--delete", "origin", "feat/12-cancel"]])

    def test_a_branch_behind_what_was_merged_goes(self):
        self.branch("feat/12-cancel", push=False)
        self.git(self.work, "branch", "-f", "feat/12-cancel", "feat/12-cancel~1")
        self.assertEqual(self.clean(0)[0], "deleted: branch feat/12-cancel (PR #1)")

    def test_a_branch_that_holds_more_than_what_was_merged_stays(self):
        self.branch("feat/12-cancel")
        self.git(self.work, "switch", "-q", "feat/12-cancel")
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "feat: one more")
        self.git(self.work, "switch", "-q", "main")
        self.assertEqual(self.clean(3), ["deleted: branch origin/feat/12-cancel (PR #1)", "left: branch feat/12-cancel: no pull request merged all it holds"])

    def test_a_branch_with_no_merged_pull_request_of_this_repository_stays(self):
        self.branch("a-none", state=None, push=False)
        self.branch("b-open", state="OPEN", push=False)
        self.branch("c-closed", state="CLOSED", push=False)
        self.branch("d-fork", fork=True, push=False)
        tip = self.branch("e-open-again", push=False)
        self.pulls.append({"number": 9, "state": "OPEN", "headRefOid": tip, "isCrossRepository": False, "--head": "e-open-again", "--base": "main"})
        kept = ["a-none", "b-open", "c-closed", "d-fork", "e-open-again"]
        self.assertEqual(self.clean(3), [f"left: branch {name}: no pull request merged all it holds" for name in kept])
        self.assertEqual(self.heads(self.work), [*kept, "main"])

    def test_a_branch_that_pull_requests_merge_into_stays(self):
        self.branch("develop")
        self.branch("feat/12-cancel", into="develop", push=False)
        self.clean(3)
        self.assertEqual((self.heads(self.work), self.heads(self.origin)), (["develop", "main"], ["develop", "main"]))

    def test_dependabot_s_branches_are_left_alone(self):
        self.branch("dependabot/npm/left-pad")
        self.git(self.work, "branch", "-D", "dependabot/npm/left-pad")
        self.assertEqual(self.clean(0), ["clean: nothing is left"])
        self.assertIn("dependabot/npm/left-pad", self.heads(self.origin))

    def worktree(self, name, **files):
        path = Path(self.folder.name).resolve() / name.replace("/", "-")
        self.git(self.work, "worktree", "add", "-q", str(path), name)
        for file, text in files.items():
            held = path / file.replace("__", "/")
            held.parent.mkdir(parents=True, exist_ok=True)
            held.write_text(text, encoding="utf-8")
        return path

    def test_a_merged_branch_s_clean_worktree_goes_with_it_its_build_included(self):
        (self.work / ".gitignore").write_text("target/\nsecret\n", encoding="utf-8")
        self.git(self.work, "add", ".gitignore")
        self.git(self.work, "commit", "-q", "-m", "chore: ignore")
        self.git(self.work, "push", "-q", "origin", "main")
        self.branch("feat/12-cancel", push=False)
        self.branch("feat/13-refund", push=False)
        gone, kept = self.worktree("feat/12-cancel", src__target__app="x"), self.worktree("feat/13-refund", secret="x")
        self.assertEqual(self.clean(3), [
            f"deleted: worktree {gone}", "deleted: branch feat/12-cancel (PR #1)",
            f"left: worktree {kept}: feat/13-refund is merged, but it holds secret", "left: branch feat/13-refund: merged, but checked out"])
        self.assertEqual((gone.exists(), (kept / "secret").exists()), (False, True))

    def test_a_worktree_with_work_in_it_stays_whatever_was_merged(self):
        self.branch("feat/12-cancel", push=False)
        self.branch("feat/13-refund", state=None, push=False)
        self.branch("feat/14-locked", push=False)
        new, unmerged, locked = self.worktree("feat/12-cancel", note="x"), self.worktree("feat/13-refund"), self.worktree("feat/14-locked")
        self.git(self.work, "worktree", "lock", str(locked))
        alone = Path(self.folder.name).resolve() / "alone"
        self.git(self.work, "worktree", "add", "-q", "--detach", str(alone))
        said = self.clean(3)
        for line in (f"{new}: feat/12-cancel is merged, but it holds note", f"{unmerged}: feat/13-refund is not merged", f"{locked}: locked", f"{alone}: no branch"):
            self.assertIn(f"left: worktree {line}", said)
        self.assertTrue(all(path.exists() for path in (new, unmerged, locked, alone)))

    def test_a_worktree_whose_folder_is_gone_is_listed_and_stops_nothing(self):
        self.branch("feat/12-cancel", push=False)
        self.branch("feat/13-refund", push=False)
        lost = self.worktree("feat/12-cancel")
        shutil.rmtree(lost)
        self.assertEqual(self.clean(3), ["deleted: branch feat/13-refund (PR #2)",
                                         f"left: worktree {lost}: its folder is gone (`git worktree prune` forgets it)", "left: branch feat/12-cancel: merged, but checked out"])

    def test_uncommitted_work_a_stash_and_the_branch_in_use_are_listed_and_untouched(self):
        self.branch("feat/12-cancel", push=False)
        self.git(self.work, "switch", "-q", "feat/12-cancel")
        (self.work / "a").write_text("x", encoding="utf-8")
        self.git(self.work, "stash", "-q", "-u", "-m", "mocks")
        (self.work / "new").mkdir()
        for name in ("b", "c"):
            (self.work / "new" / name).write_text("x", encoding="utf-8")
        self.assertEqual(self.clean(3), ["left: main is not checked out: feat/12-cancel is", "left: uncommitted or untracked: 2 file(s)",
                                         "left: stash: stash@{0}: On feat/12-cancel: mocks"])
        self.assertEqual(self.heads(self.work), ["feat/12-cancel", "main"])

    def test_a_main_ahead_of_origin_is_listed(self):
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "fix: not pushed")
        self.assertEqual(self.clean(3), ["left: main is not even with origin/main"])

    def test_what_was_deleted_before_a_read_fails_is_said(self):
        self.branch("feat/12-cancel")
        git = shutil.which("git", path=self.env["PATH"])
        (Path(self.folder.name) / "bin/git").write_text(f'#!/bin/sh\n[ "$1" = ls-remote ] && exit 1\nexec {git} "$@"\n', encoding="utf-8")
        (Path(self.folder.name) / "bin/git").chmod(0o755)
        self.assertEqual(self.clean(1), ["deleted: branch feat/12-cancel (PR #1)"])

    def test_when_github_does_not_answer_nothing_is_deleted(self):
        self.branch("feat/12-cancel")
        (Path(self.folder.name) / "bin/gh").write_text("#!/bin/sh\necho 'no network' >&2\nexit 1\n", encoding="utf-8")
        self.assertEqual(self.clean(1), ["clean-repo: gh pr list: no network"])
        self.assertEqual((self.heads(self.work), self.heads(self.origin)), (["feat/12-cancel", "main"], ["feat/12-cancel", "main"]))


class BatchEnds(Bare):
    """batch-ends.sh, which the flow audit reads its window from, against the bare repository."""

    def end(self, tag, day, commit=True):
        """A commit on `main`, then `tag` on it, dated `day` so that the order is the days'."""
        if commit:
            self.git(self.work, "commit", "-q", "--allow-empty", "-m", f"chore: before {tag}")
        self.env["GIT_COMMITTER_DATE"] = f"2026-03-{day:02d}T12:00:00+00:00"
        self.git(self.work, "tag", "-a", tag, "-m", tag)
        self.git(self.work, "push", "-q", "origin", "main", f"refs/tags/{tag}")

    def batch_ends(self, count):
        script = SKILLS.parents[1] / "flow/skills/flow-audit/scripts/batch-ends.sh"
        result = subprocess.run(["bash", str(script), str(count)], cwd=self.work, capture_output=True, text=True, env=self.env)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout.split()

    def test_a_release_cut_on_a_batch_end_is_no_batch_end(self):
        self.end("v1.0.0", 1)                 # a release that ended a batch, as they once did
        self.end("batch/2026-03-02", 2)
        self.end("v1.1.0", 3)                 # the release's commit alone since the batch's end
        self.end("batch/2026-03-04", 4)
        self.assertEqual(self.batch_ends(5), ["batch/2026-03-04", "batch/2026-03-02", "v1.0.0"])
        self.assertEqual(self.batch_ends(1), ["batch/2026-03-04"])

    def test_a_release_after_a_small_fix_is_no_batch_end(self):
        """Daneel ticket #363: the audit took such a release as the batch before."""
        self.end("batch/2026-03-02", 2)
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "docs: a small fix")
        self.end("v1.0.1", 3)                 # the fix, then the release's commit
        self.end("batch/2026-03-04", 4)
        self.assertEqual(self.batch_ends(3), ["batch/2026-03-04", "batch/2026-03-02"])

    def test_without_a_batch_tag_every_release_is_a_batch_end(self):
        self.end("v1.0.0", 1)
        self.end("v1.0.1", 2)
        self.assertEqual(self.batch_ends(3), ["v1.0.1", "v1.0.0"])

    def test_the_first_commit_tagged_as_a_release_is_listed(self):
        self.end("v0.1.0", 1, commit=False)   # no commit before it
        self.assertEqual(self.batch_ends(2), ["v0.1.0"])


if __name__ == "__main__":
    unittest.main()

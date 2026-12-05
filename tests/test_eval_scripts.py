"""Tests for daneel's own eval scripts — run with `python3 -m unittest discover -s tests`.

`scripts/eval-check.sh` is read-only and runs here against a made-up machine: a folder of
stand-in programs as PATH, a temporary home, a temporary managed settings file.
`scripts/eval-machine.sh` changes the machine, so `apply` and `undo` run here under a folder
that stands for `/` (EVAL_MACHINE_ROOT), with a stand-in `apparmor_parser` that records its
calls. No test runs them as root, and the trial of the user namespace is not run."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/eval-check.sh"
MACHINE = ROOT / "scripts/eval-machine.sh"
PROFILE = ROOT / "scripts/eval-machine/claude-sandbox-bwrap"
SETTINGS = ROOT / "scripts/eval-machine/managed-settings.json"
BASH = shutil.which("bash")
STARTS = "#!/bin/sh\nexit 0\n"
REFUSED = "#!/bin/sh\necho 'unshare: write failed /proc/self/uid_map: Operation not permitted' >&2\nexit 1\n"
# One program for both places, as on a prepared machine: the same bytes start a user
# namespace from the private folder and are refused anywhere else.
BY_PLACE = ("#!/bin/sh\ncase \"$0\" in */private/*) exit 0 ;; esac\n"
            "echo 'unshare: write failed /proc/self/uid_map: Operation not permitted' >&2\nexit 1\n")


@unittest.skipIf(os.geteuid() == 0, "the check refuses to run as root")
class TheMachineCheck(unittest.TestCase):
    """`eval-check.sh` names each thing the sandbox of a `bash` eval case lacks."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.machine = Path(self.folder.name)
        self.bin = self.machine / "bin"
        self.home = self.machine / "home"
        self.settings = self.machine / "managed-settings.json"
        self.bin.mkdir()
        self.home.mkdir()
        self.program("bwrap", STARTS)
        self.program("socat", STARTS)

    def tearDown(self):
        self.folder.cleanup()

    def program(self, name, body, folder=None):
        path = (folder or self.bin) / name
        path.write_text(body)
        path.chmod(0o755)
        return path

    def check(self, *args):
        env = {"PATH": str(self.bin), "HOME": str(self.home), "EVAL_CHECK_SETTINGS": str(self.settings)}
        return subprocess.run([BASH, str(CHECK), *args], env=env, capture_output=True, text=True)

    def test_a_machine_with_everything_is_ready(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("missing", result.stdout)
        self.assertIn("This machine can run a bash eval case.", result.stdout)

    def test_no_bwrap_is_named_and_the_user_namespace_is_not_tried(self):
        (self.bin / "bwrap").unlink()
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing  bwrap: bubblewrap is not installed", result.stdout)
        self.assertIn("missing  userns: not tried", result.stdout)

    def test_no_socat_is_named(self):
        (self.bin / "socat").unlink()
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing  socat: socat is not installed", result.stdout)

    def test_a_link_in_the_docker_folder_is_named(self):
        (self.home / ".docker").mkdir()
        (self.home / ".docker" / "config.json").write_text("{}\n")
        (self.home / ".docker" / "contexts").symlink_to(self.machine)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"missing  docker: {self.home}/.docker/contexts is a symbolic link", result.stdout)

    def test_a_docker_folder_that_is_a_link_is_named(self):
        (self.home / ".docker").symlink_to(self.machine)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"missing  docker: {self.home}/.docker is a symbolic link", result.stdout)

    def test_a_docker_folder_with_no_link_is_fine(self):
        (self.home / ".docker").mkdir()
        (self.home / ".docker" / "config.json").write_text("{}\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_refused_user_namespace_is_named_with_its_message_and_the_readme(self):
        self.program("bwrap", REFUSED)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing  userns:", result.stdout)
        self.assertIn("write failed /proc/self/uid_map: Operation not permitted", result.stdout)
        self.assertIn('README.md § Evals, "Prepare the machine"', result.stdout)

    def test_the_bwrap_managed_settings_name_is_the_one_tried(self):
        """The prepared machine: the bwrap on PATH is refused, the private copy is not."""
        self.program("bwrap", REFUSED)
        private = self.machine / "private"
        private.mkdir()
        copy = self.program("bwrap", STARTS, private)
        self.settings.write_text(json.dumps({"sandbox": {"bwrapPath": str(copy)}}, indent=2))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"ok       bwrap: {copy} (sandbox.bwrapPath", result.stdout)

    def prepared(self, system, copy):
        """A prepared machine: `system` on PATH, `copy` in the private folder managed
        settings name, and `cmp` reachable."""
        self.program("bwrap", system)
        private = self.machine / "private"
        private.mkdir()
        path = self.program("bwrap", copy, private)
        self.settings.write_text(json.dumps({"sandbox": {"bwrapPath": str(path)}}))
        (self.bin / "cmp").symlink_to(shutil.which("cmp"))
        return path

    def test_a_copy_that_is_the_system_bwrap_gets_no_note(self):
        self.prepared(BY_PLACE, BY_PLACE)
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("note", result.stdout)

    def test_a_copy_the_system_bwrap_has_moved_on_from_is_noted_and_the_machine_still_ready(self):
        copy = self.prepared(BY_PLACE + "# a later version\n", BY_PLACE)
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"note     bwrap: {copy} differs from {self.bin}/bwrap", result.stdout)
        self.assertIn("'sudo scripts/eval-machine.sh apply' again", result.stdout)
        self.assertIn("This machine can run a bash eval case.", result.stdout)

    def test_a_managed_bwrap_with_none_on_path_gets_no_note(self):
        self.prepared(BY_PLACE, BY_PLACE)
        (self.bin / "bwrap").unlink()
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("note", result.stdout)

    def test_a_managed_bwrap_that_is_not_a_program_is_named(self):
        self.settings.write_text(json.dumps({"sandbox": {"bwrapPath": str(self.machine / "gone")}}))
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("which is not an executable file", result.stdout)
        self.assertIn("missing  userns: not tried", result.stdout)

    def test_managed_settings_with_no_bwrap_path_leave_the_one_on_path(self):
        self.settings.write_text(json.dumps({"sandbox": {"socatPath": "/usr/bin/socat"}}))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("(on PATH)", result.stdout)

    def test_it_reads_the_settings_file_the_machine_script_installs(self):
        """The installed file as it is written, its path replaced by a stand-in copy."""
        self.program("bwrap", REFUSED)
        private = self.machine / "private"
        private.mkdir()
        copy = self.program("bwrap", STARTS, private)
        installed = SETTINGS.read_text(encoding="utf-8")
        named = json.loads(installed)["sandbox"]["bwrapPath"]
        self.settings.write_text(installed.replace(named, str(copy)))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"ok       bwrap: {copy} (sandbox.bwrapPath", result.stdout)

    def test_an_argument_is_wrong_usage(self):
        result = self.check("apply")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)


class TheMachineScript(unittest.TestCase):
    """`eval-machine.sh` installs a copy of bwrap, its profile and the setting, refuses to
    overwrite what is not its own, and `undo` removes only what `apply` installs."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name) / "root"
        self.bin = Path(self.folder.name) / "bin"
        self.calls = Path(self.folder.name) / "apparmor_parser.calls"
        self.bin.mkdir()
        (self.root / "usr/bin").mkdir(parents=True)
        (self.root / "etc/apparmor.d").mkdir(parents=True)
        self.system = self.root / "usr/bin/bwrap"
        self.system.write_text(STARTS)
        self.system.chmod(0o755)
        parser = self.bin / "apparmor_parser"
        parser.write_text(f'#!/bin/sh\necho "$@" >> "{self.calls}"\n')
        parser.chmod(0o755)
        self.copy = self.root / "usr/local/libexec/claude-sandbox/bwrap"
        self.profile = self.root / "etc/apparmor.d/claude-sandbox-bwrap"
        self.settings = self.root / "etc/claude-code/managed-settings.json"

    def tearDown(self):
        self.folder.cleanup()

    def machine(self, *args, root=True):
        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        if root:
            env["EVAL_MACHINE_ROOT"] = str(self.root)
        return subprocess.run([BASH, str(MACHINE), *args], env=env, capture_output=True, text=True)

    def parser_calls(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def foreign(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("the owner's own\n")

    def test_apply_installs_the_copy_the_profile_and_the_setting(self):
        result = self.machine("apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy.read_bytes(), self.system.read_bytes())
        self.assertEqual(self.copy.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.profile.read_bytes(), PROFILE.read_bytes())
        self.assertEqual(self.settings.read_bytes(), SETTINGS.read_bytes())
        self.assertEqual(self.parser_calls(), [f"-r {self.profile}"])
        self.assertEqual(self.system.read_text(), STARTS)

    def test_apply_twice_is_the_same_machine(self):
        self.assertEqual(self.machine("apply").returncode, 0)
        result = self.machine("apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.settings.read_bytes(), SETTINGS.read_bytes())

    def test_apply_refuses_a_settings_file_with_other_content_and_changes_nothing(self):
        self.foreign(self.settings)
        result = self.machine("apply")
        self.assertEqual(result.returncode, 1)
        self.assertIn("exists with other content", result.stderr)
        self.assertIn("Nothing was changed", result.stderr)
        self.assertEqual(self.settings.read_text(), "the owner's own\n")
        self.assertFalse(self.copy.exists())
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.parser_calls(), [])

    def test_apply_refuses_a_profile_with_other_content_and_changes_nothing(self):
        self.foreign(self.profile)
        result = self.machine("apply")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Nothing was changed", result.stderr)
        self.assertEqual(self.profile.read_text(), "the owner's own\n")
        self.assertFalse(self.copy.exists())
        self.assertFalse(self.settings.exists())
        self.assertEqual(self.parser_calls(), [])

    def test_apply_refuses_a_machine_with_no_bwrap(self):
        self.system.unlink()
        result = self.machine("apply")
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not installed. Nothing was changed", result.stderr)
        self.assertFalse(self.copy.exists())

    def test_undo_removes_what_apply_installed_and_its_own_empty_folders(self):
        self.assertEqual(self.machine("apply").returncode, 0)
        result = self.machine("undo")
        self.assertEqual(result.returncode, 0, result.stderr)
        for gone in (self.settings, self.settings.parent, self.profile, self.copy, self.copy.parent):
            with self.subTest(gone):
                self.assertFalse(gone.exists())
        # A standard folder is not apply's own, whether apply made it or the system did.
        self.assertTrue(self.copy.parent.parent.is_dir())
        self.assertEqual(self.parser_calls(), [f"-r {self.profile}", f"-R {self.profile}"])
        self.assertTrue(self.system.exists())
        self.assertTrue((self.root / "etc/apparmor.d").is_dir())

    def test_undo_keeps_a_settings_file_that_is_not_its_own(self):
        self.assertEqual(self.machine("apply").returncode, 0)
        self.foreign(self.settings)
        result = self.machine("undo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("kept", result.stdout)
        self.assertEqual(self.settings.read_text(), "the owner's own\n")
        self.assertFalse(self.profile.exists())
        self.assertFalse(self.copy.exists())

    def test_undo_keeps_a_folder_that_holds_something_else(self):
        self.assertEqual(self.machine("apply").returncode, 0)
        other = self.copy.parent.parent / "another-tool"
        other.mkdir()
        self.assertEqual(self.machine("undo").returncode, 0)
        self.assertTrue(other.is_dir())
        self.assertFalse(self.copy.parent.exists())

    def test_undo_on_an_unprepared_machine_changes_nothing(self):
        result = self.machine("undo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.parser_calls(), [])
        self.assertTrue(self.system.exists())

    @unittest.skipIf(os.geteuid() == 0, "as root it would change the machine")
    def test_on_the_real_machine_apply_and_undo_refuse_without_root(self):
        for verb in ("apply", "undo"):
            with self.subTest(verb):
                result = self.machine(verb, root=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn("run it with sudo. Nothing was changed", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.parser_calls(), [])

    def test_no_verb_or_another_is_wrong_usage(self):
        for args in ((), ("status",)):
            with self.subTest(args):
                result = self.machine(*args)
                self.assertEqual(result.returncode, 2)
                self.assertIn("apply | undo", result.stderr)

    def test_the_setting_and_the_profile_name_the_copy_apply_installs(self):
        setting = json.loads(SETTINGS.read_text(encoding="utf-8"))
        self.assertEqual(setting, {"sandbox": {"bwrapPath": setting["sandbox"]["bwrapPath"]}})
        named = setting["sandbox"]["bwrapPath"]
        attached = re.search(r"^profile claude-sandbox-bwrap (\S+) flags=\(unconfined\) \{$",
                             PROFILE.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertIsNotNone(attached)
        self.assertEqual(attached.group(1), named)
        self.assertEqual(self.machine("apply").returncode, 0)
        self.assertEqual(str(self.copy), f"{self.root}{named}")
        self.assertTrue(self.copy.is_file())


if __name__ == "__main__":
    unittest.main()

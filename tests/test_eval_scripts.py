"""Tests for daneel's own eval scripts — run with `python3 -m unittest discover -s tests`.

`scripts/eval-check.sh` is read-only and runs here against a made-up machine: a folder of
stand-in programs as PATH, a temporary home, a temporary managed settings file. No test
runs `scripts/eval-machine.sh apply` or `undo` as root: they change the machine."""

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
        copy = json.loads(SETTINGS.read_text(encoding="utf-8"))["sandbox"]["bwrapPath"]
        self.settings.write_text(SETTINGS.read_text(encoding="utf-8"))
        self.assertIn(f"bwrap: {copy}" if Path(copy).is_file() else f"names {copy}", self.check().stdout)

    def test_an_argument_is_wrong_usage(self):
        result = self.check("apply")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)


class TheMachineScript(unittest.TestCase):
    """`eval-machine.sh` changes the machine only as root, and its files name one path."""

    def machine(self, *args):
        return subprocess.run([BASH, str(MACHINE), *args], capture_output=True, text=True)

    @unittest.skipIf(os.geteuid() == 0, "as root it would change the machine")
    def test_apply_and_undo_refuse_without_root_and_say_nothing_changed(self):
        for verb in ("apply", "undo"):
            with self.subTest(verb):
                result = self.machine(verb)
                self.assertEqual(result.returncode, 1)
                self.assertIn("run it with sudo. Nothing was changed", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_no_verb_or_another_is_wrong_usage(self):
        for args in ((), ("status",)):
            with self.subTest(args):
                result = self.machine(*args)
                self.assertEqual(result.returncode, 2)
                self.assertIn("apply | undo", result.stderr)

    def test_the_setting_the_profile_and_the_script_name_the_same_copy(self):
        setting = json.loads(SETTINGS.read_text(encoding="utf-8"))
        self.assertEqual(list(setting), ["sandbox"])
        self.assertEqual(list(setting["sandbox"]), ["bwrapPath"])
        copy = setting["sandbox"]["bwrapPath"]
        attached = re.search(r"^profile claude-sandbox-bwrap (\S+) flags=\(unconfined\) \{$",
                             PROFILE.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertIsNotNone(attached)
        self.assertEqual(attached.group(1), copy)
        script = MACHINE.read_text(encoding="utf-8")
        folder = re.search(r"^COPY_DIR=(\S+)$", script, re.MULTILINE).group(1)
        self.assertIn("\nCOPY=$COPY_DIR/bwrap\n", script)
        self.assertEqual(f"{folder}/bwrap", copy)

    def test_it_leaves_the_system_bwrap_and_its_profile_alone(self):
        """The narrow change: nothing is written to /usr/bin/bwrap or Ubuntu's own profile."""
        script = MACHINE.read_text(encoding="utf-8")
        written = re.findall(r"^\s*(?:install|rm|rmdir|apparmor_parser) .*$", script, re.MULTILINE)
        self.assertTrue(written)
        for line in written:
            with self.subTest(line.strip()):
                self.assertNotIn("bwrap-userns-restrict", line)
                self.assertNotRegex(line, r"\$SYSTEM_BWRAP\"?\s*$")


if __name__ == "__main__":
    unittest.main()

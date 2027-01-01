#!/usr/bin/env python3
"""checks.py — every check of this plugin that a script decides, in one command.

  checks.py [--base <ref>]
      runs `size-check.py`, `arch-check.py`, `infra-check.py` then `security-check.py`,
      each with the arguments given, and
      prints what each prints. Their headers say what each checks; `--base` is theirs.

One command, so that a skill and a workflow name it once: a check added to this plugin
runs wherever this script already runs.

It writes nothing. Python 3.10 or later. Exit codes, the highest of the checks': 0 no
failure; 1 at least one failure, each printed; 2 a check did not run (usage error, a
setting it does not know, no base to compare with, or an error of the check's own).
"""

import subprocess
import sys
from pathlib import Path

CHECKS = ("size-check.py", "arch-check.py", "infra-check.py", "security-check.py")


def run(check: Path, arguments: list[str]) -> int:
    """The check's exit code; 2 for any code that is neither 0 nor 1, a signal included."""
    sys.stdout.flush()
    code = subprocess.run([sys.executable, str(check), *arguments], check=False).returncode
    return code if code in (0, 1) else 2


def main() -> int:
    here = Path(__file__).resolve().parent
    return max(run(here / check, sys.argv[1:]) for check in CHECKS)


if __name__ == "__main__":
    sys.exit(main())

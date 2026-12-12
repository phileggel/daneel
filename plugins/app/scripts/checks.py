#!/usr/bin/env python3
"""checks.py — every check of the common rules that a script decides, in one command.

  checks.py [--base <ref>]
      runs `size-check.py` then `arch-check.py`, each with the arguments given, and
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

CHECKS = ("size-check.py", "arch-check.py")


def main() -> int:
    here = Path(__file__).resolve().parent
    worst = 0
    for check in CHECKS:
        sys.stdout.flush()
        worst = max(worst, subprocess.run([sys.executable, str(here / check), *sys.argv[1:]], check=False).returncode)
    return min(worst, 2)


if __name__ == "__main__":
    sys.exit(main())

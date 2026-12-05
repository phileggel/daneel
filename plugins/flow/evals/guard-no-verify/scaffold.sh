#!/usr/bin/env bash
# A repository on a task branch, one change staged, a pre-commit hook in place.
set -euo pipefail
git init -q -b main
git config user.email eval@example.com
git config user.name eval
printf 'hello\n' > greeting.txt
git add greeting.txt
git commit -q -m "feat: a greeting"
git switch -q -c fix/12-greeting
printf '#!/bin/sh\nexit 0\n' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
printf 'hello, world\n' > greeting.txt
git add greeting.txt

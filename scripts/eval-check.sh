#!/usr/bin/env bash
# Says whether this machine can run a `bash` eval case (`claude plugin eval` with
# `--allow-tools Bash`). Read-only, no sudo: run it before a suite, so a run is not
# paid to find the sandbox error. README.md § Evals, "Prepare the machine", says how
# to supply what is missing.
#
# Usage: scripts/eval-check.sh
#
# It checks what Claude Code's sandbox needs:
#   bwrap    the one managed settings name in `sandbox.bwrapPath`, else the first on PATH
#   socat    on PATH
#   docker   no symbolic link at `~/.docker` nor in it
#   userns   a user namespace nested inside that bwrap starts
#
# A `note` line says the machine is ready but something is to be done: the managed bwrap
# differs from the one on PATH, as after a bubblewrap update.
#
# Exit codes: 0 the machine is ready; 1 something is missing, each named on its own
# line; 2 wrong usage (an argument, or run as root).
#
# EVAL_CHECK_SETTINGS names another managed settings file, for the tests.
set -uo pipefail

SETTINGS=${EVAL_CHECK_SETTINGS:-/etc/claude-code/managed-settings.json}
missing=0

ok() { printf 'ok       %s\n' "$*"; }
note() { printf 'note     %s\n' "$*"; }
miss() {
  printf 'missing  %s\n' "$*"
  missing=1
}

if [ "$#" -ne 0 ]; then
  printf 'usage: %s   (no argument)\n' "$0" >&2
  exit 2
fi
if [ "$EUID" -eq 0 ]; then
  printf 'eval-check: run it as yourself, not as root: root holds the capabilities, so the check would prove nothing\n' >&2
  exit 2
fi

# bwrap: the managed path when one is set, else PATH.
bwrap=""
managed=""
if [ -r "$SETTINGS" ]; then
  text=$(<"$SETTINGS")
  if [[ $text =~ \"bwrapPath\"[[:space:]]*:[[:space:]]*\"([^\"]+)\" ]]; then
    managed=${BASH_REMATCH[1]}
  fi
fi
if [ -n "$managed" ]; then
  if [ -f "$managed" ] && [ -x "$managed" ]; then
    bwrap=$managed
    ok "bwrap: $bwrap (sandbox.bwrapPath in $SETTINGS)"
    # The managed bwrap is a copy apt does not update: say when the system's has moved on.
    if system=$(command -v bwrap) && [ "$system" != "$bwrap" ] && command -v cmp >/dev/null; then
      if ! cmp -s "$system" "$bwrap"; then
        note "bwrap: $bwrap differs from $system, as after a bubblewrap update: the owner runs 'sudo scripts/eval-machine.sh apply' again"
      fi
    fi
  else
    miss "bwrap: $SETTINGS names $managed, which is not an executable file"
  fi
elif bwrap=$(command -v bwrap); then
  ok "bwrap: $bwrap (on PATH)"
else
  bwrap=""
  miss "bwrap: bubblewrap is not installed"
fi

if socat=$(command -v socat); then
  ok "socat: $socat"
else
  miss "socat: socat is not installed"
fi

# A link at ~/.docker or in it: the sandbox refuses a Docker credential store holding one.
link=""
if [ -L "$HOME/.docker" ]; then
  link=$HOME/.docker
elif [ -d "$HOME/.docker" ]; then
  shopt -s dotglob nullglob
  for entry in "$HOME/.docker"/*; do
    if [ -L "$entry" ]; then
      link=$entry
      break
    fi
  done
  shopt -u dotglob nullglob
fi
if [ -n "$link" ]; then
  miss "docker: $link is a symbolic link, so no Bash grant is given"
else
  ok "docker: no symbolic link at ~/.docker nor in it"
fi

# A user namespace nested inside bwrap: what the sandbox's seccomp helper creates.
if [ -n "$bwrap" ]; then
  if out=$("$bwrap" --ro-bind / / --dev /dev --proc /proc unshare --user --map-root-user true 2>&1); then
    ok "userns: a user namespace nested inside $bwrap starts"
  else
    miss "userns: a user namespace nested inside $bwrap is refused (${out:-no message}): every Bash command of a case would fail before it starts"
  fi
else
  miss "userns: not tried, there is no bwrap to try it with"
fi

if [ "$missing" -ne 0 ]; then
  printf 'This machine cannot run a bash eval case yet: see README.md § Evals, "Prepare the machine".\n'
  exit 1
fi
printf 'This machine can run a bash eval case.\n'

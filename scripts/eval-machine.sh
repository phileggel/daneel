#!/usr/bin/env bash
# Prepares this machine for the `bash` eval cases, where Ubuntu's AppArmor refuses a
# user namespace nested inside bubblewrap: Claude Code's sandbox gets a private copy
# of bwrap with its own AppArmor profile (the two files of scripts/eval-machine/).
# The system's /usr/bin/bwrap and Ubuntu's bwrap-userns-restrict profile are left as
# they are. The owner runs it, once per machine; no agent does. README.md § Evals,
# "Prepare the machine", says what it changes and what that costs the machine.
#
# Usage:
#   sudo scripts/eval-machine.sh apply    installs the copy, the profile, the setting
#   sudo scripts/eval-machine.sh undo     removes what apply installed; the folder
#                                         /usr/local/libexec stays
#
# scripts/eval-check.sh, run as yourself, says whether the machine is ready.
#
# Exit codes: 0 done; 1 refused or failed, the line says why and what was changed;
# 2 wrong usage.
#
# EVAL_MACHINE_ROOT names a folder that stands for `/`, for the tests: every path
# below is taken under it, root is not required, and the user namespace is not tried.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROFILE_SOURCE=$HERE/eval-machine/claude-sandbox-bwrap
SETTINGS_SOURCE=$HERE/eval-machine/managed-settings.json

ROOT_DIR=${EVAL_MACHINE_ROOT:-}
SYSTEM_BWRAP=$ROOT_DIR/usr/bin/bwrap
LIBEXEC=$ROOT_DIR/usr/local/libexec
COPY_DIR=$LIBEXEC/claude-sandbox
COPY=$COPY_DIR/bwrap
PROFILE=$ROOT_DIR/etc/apparmor.d/claude-sandbox-bwrap
SETTINGS_DIR=$ROOT_DIR/etc/claude-code
SETTINGS=$SETTINGS_DIR/managed-settings.json

say() { printf '%s\n' "$*"; }
fail() {
  printf 'eval-machine: %s\n' "$*" >&2
  exit 1
}

need_root() {
  if [ -z "$ROOT_DIR" ] && [ "$EUID" -ne 0 ]; then
    fail "'$1' changes the machine: run it with sudo. Nothing was changed"
  fi
}

do_apply() {
  need_root apply
  [ -x "$SYSTEM_BWRAP" ] || fail "$SYSTEM_BWRAP is not installed. Nothing was changed"
  command -v apparmor_parser >/dev/null || fail "apparmor_parser is not installed. Nothing was changed"
  if [ -e "$SETTINGS" ] && ! cmp -s "$SETTINGS_SOURCE" "$SETTINGS"; then
    fail "$SETTINGS exists with other content: add its sandbox.bwrapPath by hand, as in $SETTINGS_SOURCE. Nothing was changed"
  fi
  if [ -e "$PROFILE" ] && ! cmp -s "$PROFILE_SOURCE" "$PROFILE"; then
    fail "$PROFILE exists with other content. Nothing was changed"
  fi

  say "1/4 copy $SYSTEM_BWRAP to $COPY"
  install -d -m 755 "$COPY_DIR"
  install -m 755 "$SYSTEM_BWRAP" "$COPY"

  say "2/4 write and load the AppArmor profile $PROFILE"
  install -m 644 "$PROFILE_SOURCE" "$PROFILE"
  apparmor_parser -r "$PROFILE"

  say "3/4 try a user namespace nested inside the copy"
  if [ -z "$ROOT_DIR" ] && [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ]; then
    if ! runuser -u "$SUDO_USER" -- "$COPY" --ro-bind / / --dev /dev --proc /proc unshare --user --map-root-user true; then
      fail "the profile is loaded and the user namespace is still refused: the setting was not written. Run 'undo' to remove the copy and the profile"
    fi
    say "  it starts, as $SUDO_USER"
  else
    say "  not tried here: scripts/eval-check.sh, run as yourself, tries it"
  fi

  say "4/4 write $SETTINGS"
  install -d -m 755 "$SETTINGS_DIR"
  install -m 644 "$SETTINGS_SOURCE" "$SETTINGS"

  say "Done. A Claude Code session already open reads the setting once restarted."
}

do_undo() {
  need_root undo
  if [ -e "$SETTINGS" ]; then
    if cmp -s "$SETTINGS_SOURCE" "$SETTINGS"; then
      say "remove $SETTINGS"
      rm "$SETTINGS"
      rmdir --ignore-fail-on-non-empty "$SETTINGS_DIR"
    else
      say "kept $SETTINGS: it is not the file apply writes; remove its sandbox.bwrapPath by hand"
    fi
  fi
  if [ -e "$PROFILE" ]; then
    say "unload and remove $PROFILE"
    apparmor_parser -R "$PROFILE" || say "  the profile was not loaded"
    rm "$PROFILE"
  fi
  if [ -e "$COPY" ]; then
    say "remove $COPY"
    rm "$COPY"
  fi
  # $LIBEXEC stays, even when apply made it: a standard folder is not apply's own.
  if [ -d "$COPY_DIR" ]; then
    rmdir --ignore-fail-on-non-empty "$COPY_DIR"
  fi
  say "Done. A Claude Code session already open stops using the copy once restarted."
}

case "${1:-}" in
  apply) do_apply ;;
  undo) do_undo ;;
  *)
    printf 'usage: sudo %s apply | undo\n' "$0" >&2
    exit 2
    ;;
esac

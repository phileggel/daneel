#!/usr/bin/env bash
set -euo pipefail

# branch.sh — Branch-base git operations, for the project in the working directory.
#
# Single source of truth for "where did this branch diverge from main" plus
# the operations that need that base: diff, log, and files.
#
# Use, from the project's checkout:
#   bash <plugin>/scripts/branch.sh base                      # print resolved BASE
#   bash <plugin>/scripts/branch.sh diff <path> [<path>...]   # git diff BASE..HEAD -- paths
#   bash <plugin>/scripts/branch.sh log                       # git log --oneline BASE..HEAD
#   bash <plugin>/scripts/branch.sh show [--stat] <commit> [-- <path>...]   # git show
#   bash <plugin>/scripts/branch.sh show <commit>:<path>      # the file as that commit has it
#   bash <plugin>/scripts/branch.sh files [--match RE] [--exclude RE] [--uncommitted-only]
#
# `diff`, `log` and `show` pass git no option of the caller's: each of the three git
# commands takes `--output=<file>`, which writes that file, and a CI reviewer, who may
# write its report only, runs this script in their place.
#
# `files` prints a sort-unique list of paths changed on the branch — the branch
# diff (BASE..HEAD) unioned with uncommitted work (staged, unstaged, untracked)
# — one path per line, no headers. A lane narrows the list with extended
# regular expressions: `--match` keeps the paths that match, `--exclude` drops
# those that match (`--match '\.(ts|tsx)$' --exclude '^e2e/'`). The layout is
# the project's, so the lane names it, never this script. `--uncommitted-only`
# drops the branch-diff source (in-flight files only). The options compose, in
# any order.
#
# Output: stdout-only. base prints a sha-or-sentinel; diff/log/show/files forward
# the underlying git output verbatim. Never fails on base resolution — falls
# back through merge-base → rev-parse → "HEAD" so detached HEAD / shallow clone
# / missing-main branches still get a usable BASE.
#
# Exit codes: 0 on success; 2 on a usage error (unknown subcommand/flag, `diff`
# with no paths, or `show` given what names neither a commit nor a file of
# one). Underlying git failures propagate their own status.
#
# Why a script (vs inline shell in agent prompts):
#   Compound shell ($(...), &&, ||, ;) cannot be safely allowlisted in
#   Claude Code's permission system, which matches by literal prefix. A
#   literal `bash <plugin>/scripts/branch.sh diff foo.ts` call is allowed by the
#   calling skill's `allowed-tools` (`Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/branch.sh *)`),
#   never by a leading-wildcard allow-list line.

usage() {
    echo "usage: bash branch.sh {base|diff <paths>|log|show [--stat] <commit> [-- <paths>]|show <commit>:<path>|files [--match RE] [--exclude RE] [--uncommitted-only]}" >&2
    exit 2
}

resolve_base() {
    git merge-base HEAD main 2>/dev/null ||
        git rev-parse main 2>/dev/null ||
        echo "HEAD"
}

case "${1:-}" in
base)
    resolve_base
    ;;
diff)
    shift
    [ "$#" -ge 1 ] || usage
    BASE=$(resolve_base)
    git diff "$BASE"..HEAD -- "$@"
    ;;
log)
    shift
    # No pass-through flags: a CI reviewer may run this helper, and git log
    # takes options that write files (--output).
    [ "$#" -eq 0 ] || usage
    BASE=$(resolve_base)
    git log --oneline "$BASE"..HEAD
    ;;
show)
    shift
    # One option of this script's own, `--stat`, and none passed through: git
    # show takes options that write files (--output). What comes after `--` is
    # a path to git, whatever it looks like.
    STAT=''
    if [ "${1:-}" = --stat ]; then
        STAT=1
        shift
    fi
    [ "$#" -ge 1 ] || usage
    REV=$1
    shift
    case "$REV" in
    -*) usage ;;
    esac
    if [ "$#" -gt 0 ]; then
        [ "$1" = -- ] || usage
        shift
    fi
    if COMMIT=$(git rev-parse --verify --quiet "$REV^{commit}"); then
        if [ -n "$STAT" ]; then
            git show --stat "$COMMIT" -- "$@"
        else
            git show "$COMMIT" -- "$@"
        fi
    elif [ -z "$STAT" ] && [ "$#" -eq 0 ] && [ "$(git cat-file -t "$REV" 2>/dev/null)" = blob ]; then
        git cat-file -p "$REV"
    else
        echo "branch.sh: show takes a commit, or <commit>:<path> alone; '$REV' is neither" >&2
        exit 2
    fi
    ;;
files)
    shift
    MATCH='.'
    EXCLUDE=''
    UNCOMMITTED_ONLY=''
    while [ "$#" -gt 0 ]; do
        case "$1" in
        --uncommitted-only) UNCOMMITTED_ONLY=1 ;;
        --match)
            [ "$#" -ge 2 ] || usage
            MATCH="$2"
            shift
            ;;
        --exclude)
            [ "$#" -ge 2 ] || usage
            EXCLUDE="$2"
            shift
            ;;
        *) usage ;;
        esac
        shift
    done

    BASE=$(resolve_base)
    collect() {
        {
            [ -z "$UNCOMMITTED_ONLY" ] && git diff --name-only "$BASE"..HEAD
            git diff --name-only HEAD
            git diff --name-only --cached
            git ls-files --others --exclude-standard
        } | LC_ALL=C sort -u | grep -v '^$' || true
    }

    if [ -n "$EXCLUDE" ]; then
        collect | grep -E "$MATCH" | grep -v -E "$EXCLUDE" || true
    else
        collect | grep -E "$MATCH" || true
    fi
    ;;
*)
    usage
    ;;
esac

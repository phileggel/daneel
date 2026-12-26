#!/usr/bin/env python3
"""guard.py — the `PreToolUse` hook of `flow`: refuses, before it runs, a call that does
what the agent never does (method § 4), and a branch move that would discard changes.

Claude Code runs it on every `Bash`, `Edit`, `Write` and `MultiEdit` call of a project that
enables `flow` (`hooks/hooks.json`), the call on stdin as JSON. It refuses:

  git commit or git push with --no-verify   (git commit -n too), and git -c core.hooksPath
  git push to main                          a refspec naming main, --all, --mirror, or
                                            no refspec or HEAD while main is checked out
  git push --force, -f, --force-with-lease  and a refspec starting with +; the push and
                                            landing scripts push with lease from their
                                            own process, which this hook does not see
  gh release create without --draft         and gh release edit --draft=false
  Edit or Write on .claude/settings.json    the owner edits it
  git reset --hard <commit>                 onto a commit other than HEAD while tracked
                                            files are changed: the move would discard
                                            them, and `git reset --keep` does not

`git reset --hard` with no commit, or with HEAD, passes: it is a discard that was meant.

It reads each command of a chain (`&&`, `||`, `;`, `|`, a new line), and follows a `cd` in
it: a git command is judged in the checkout it runs in. After a `cd` it cannot follow
(`cd $FOLDER`, `cd -`), a push is judged in the call's folder and a reset passes. It guards
against a mistake, not a sandbox: a command hidden in `bash -c`, `$(...)` or a script is
not read.

Exit: 0 allowed · 1 the call could not be read (Claude Code goes on and shows the message)
      · 2 refused (Claude Code blocks the call and gives the agent the message)
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path

ALLOWED, UNREADABLE, REFUSED = 0, 1, 2
MAIN = "main"
OPERATORS = {"&&", "||", ";", "|", "&", "(", ")", ";;", "|&"}
WRAPPERS = {"sudo", "env", "command", "exec", "time", "nohup"}
# git's own options that take the next word as their value.
GIT_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
# `git push` options that take the next word as their value.
PUSH_VALUED = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
# `git commit` options that take the next word as their value, and the short ones in a cluster.
COMMIT_VALUED = {"-m", "-F", "-C", "-c", "-t", "--message", "--file", "--author", "--date",
                 "--template", "--reuse-message", "--reedit-message", "--fixup", "--squash",
                 "--trailer", "--cleanup", "--pathspec-from-file"}
COMMIT_VALUED_SHORT = set("mFCct")
SHOWN = 5  # the changed files a refusal names


class Mistake(str):
    """A refusal that keeps work from being lost; no line of method § 4 forbids the call."""


def segments(command: str) -> list[list[str]]:
    """The words of each command of a chain. A new line ends a command, as `;` does."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:  # an unclosed quote: read it word by word
        words = command.replace("\n", " ; ").split()
    found, current = [], []
    for word in words:
        if word in OPERATORS or set(word) <= set("&|;()"):
            if current:
                found.append(current)
            current = []
        else:
            current.append(word)
    if current:
        found.append(current)
    return found


def program(words: list[str]) -> list[str]:
    """The words from the program on: leading `VAR=value` and wrappers dropped."""
    at = 0
    while at < len(words) and ("=" in words[at] and not words[at].startswith("-")
                               or words[at] in WRAPPERS):
        at += 1
    return words[at:]


def current_branch(folder: Path) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(folder), "branch", "--show-current"],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def changed_files(folder: Path) -> list[str]:
    """The tracked files with uncommitted changes, staged or not; none when git cannot say."""
    try:
        result = subprocess.run(["git", "-C", str(folder), "status", "--porcelain", "--untracked-files=no"],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line[3:] for line in result.stdout.splitlines()] if result.returncode == 0 else []


def followed(folder: Path | None, words: list[str]) -> Path | None:
    """The folder after `cd <words>`; None when it cannot be told from the text."""
    targets = [word for word in words[1:] if not word.startswith("-")]
    if len(targets) != 1 or any(mark in targets[0] for mark in "$`*?"):
        return None
    target = Path(targets[0]).expanduser()
    return target if target.is_absolute() else (folder / target if folder else None)


def git_refusal(words: list[str], cwd: Path, known: bool = True) -> str | None:
    """`cwd`: the folder the command runs in; `known`: False after a `cd` that was not followed."""
    folder, configs, at = cwd, [], 1
    while at < len(words) and words[at].startswith("-"):
        option = words[at]
        if option in GIT_VALUED and at + 1 < len(words):
            if option == "-C":
                folder = folder / words[at + 1]
            if option == "-c":
                configs.append(words[at + 1])
            at += 2
        else:
            at += 1
    if any(config.lower().startswith("core.hookspath") for config in configs):
        return "a hook is never bypassed: no `-c core.hooksPath`"
    if at >= len(words):
        return None
    sub, args = words[at], words[at + 1:]
    if "--no-verify" in args:
        return "a hook is never bypassed: no `--no-verify`"
    if sub == "commit":
        return commit_refusal(args)
    if sub == "push":
        return push_refusal(args, folder)
    if sub == "reset" and known:
        return reset_refusal(args, folder)
    return None


def commit_refusal(args: list[str]) -> str | None:
    skip = False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg in COMMIT_VALUED:
            skip = True
            continue
        if arg.startswith("-") and not arg.startswith("--") and len(arg) > 1:
            for at, letter in enumerate(arg[1:]):
                if letter == "n":
                    return "a hook is never bypassed: no `git commit -n`"
                if letter in COMMIT_VALUED_SHORT:
                    skip = at == len(arg) - 2  # its value is the next word
                    break
    return None


def push_refusal(args: list[str], folder: Path) -> str | None:
    positional, skip = [], False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg in PUSH_VALUED:
            skip = True
            continue
        if arg in ("--force", "--force-if-includes") or arg.startswith("--force-with-lease"):
            return "the agent never force-pushes: the push and landing scripts alone push with lease"
        if arg.startswith("-") and not arg.startswith("--") and "f" in arg[1:]:
            return "the agent never force-pushes: the push and landing scripts alone push with lease"
        if arg in ("--all", "--mirror"):
            return f"the agent never pushes `{MAIN}`: `{arg}` pushes it too"
        if not arg.startswith("-"):
            positional.append(arg)
    refspecs = positional[1:]
    if any(spec.startswith("+") for spec in refspecs):
        return "the agent never force-pushes: no `+` refspec"
    targets = [spec.split(":", 1)[-1] for spec in refspecs] or ["HEAD"]
    for target in targets:
        if target.startswith("refs/heads/"):
            target = target[len("refs/heads/"):]
        if target == "HEAD":
            target = current_branch(folder) or ""
        if target == MAIN:
            return f"the agent never pushes `{MAIN}`: push the task's branch, and land it through its PR"
    return None


def reset_refusal(args: list[str], folder: Path) -> str | None:
    commits = [arg for arg in args if not arg.startswith("-")]
    if "--hard" not in args or not commits or commits[0] in ("HEAD", "@"):
        return None
    changed = changed_files(folder)
    if not changed:
        return None
    names = ", ".join(changed[:SHOWN]) + (f" and {len(changed) - SHOWN} more" if len(changed) > SHOWN else "")
    return Mistake(
        f"`git reset --hard {commits[0]}` would discard the uncommitted changes of {len(changed)} tracked"
        f" file(s) ({names}): `git reset --keep {commits[0]}` moves the branch and keeps them; to discard"
        " them, `git reset --hard` first")


def gh_refusal(words: list[str]) -> str | None:
    published = {"--draft=false", "--draft=0"}
    if words[1:3] == ["release", "create"] and not any(
            word in ("--draft", "-d") or word.startswith("--draft=") and word not in published
            for word in words[3:]):
        return "a release is published by the owner alone: `gh release create --draft`"
    if words[1:3] == ["release", "edit"] and published & set(words[3:]):
        return "a release is published by the owner alone"
    return None


def refusal(call: dict) -> str | None:
    """Why the call is refused, or None."""
    tool, given = call.get("tool_name"), call.get("tool_input") or {}
    cwd = Path(call.get("cwd") or ".")
    if tool in ("Edit", "Write", "MultiEdit"):
        path = Path(given.get("file_path") or "")
        if path.parts[-2:] == (".claude", "settings.json"):
            return "the owner edits `.claude/settings.json`; the agent commits that edit through a PR"
        return None
    if tool != "Bash":
        return None
    folder: Path | None = cwd
    for words in segments(given.get("command") or ""):
        words = program(words)
        if not words:
            continue
        name = Path(words[0]).name
        if name == "cd":
            folder = followed(folder, words)
            continue
        why = (git_refusal(words, folder or cwd, folder is not None) if name == "git"
               else gh_refusal(words) if name == "gh" else None)
        if why:
            return why
    return None


def main() -> int:
    try:
        call = json.load(sys.stdin)
    except ValueError as error:
        print(f"guard: the call could not be read: {error}", file=sys.stderr)
        return UNREADABLE
    why = refusal(call) if isinstance(call, dict) else None
    if why:
        source = "flow" if isinstance(why, Mistake) else "flow's method § 4"
        print(f"guard ({source}): {why}.", file=sys.stderr)
        return REFUSED
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main())

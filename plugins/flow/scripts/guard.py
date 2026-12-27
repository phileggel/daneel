#!/usr/bin/env python3
"""guard.py — the `PreToolUse` hook of `flow`: refuses, before it runs, a call that does
what the agent never does (method § 4), a merge past the required checks, and a branch
move that would discard changes.

Claude Code runs it on every `Bash`, `Edit`, `Write` and `MultiEdit` call of a project that
enables `flow` (`hooks/hooks.json`), the call on stdin as JSON. It refuses:

  git commit or git push with --no-verify   (git commit -n too), and git -c core.hooksPath
  git config that sets core.hooksPath       or unsets it, except for this checkout alone and
                                            to a folder of it, given from its root, that
                                            holds a git hook: a clone's setup
  git push to main                          a refspec naming main, --all, --mirror, or
                                            no refspec or HEAD while main is checked out
  git push --force, -f, --force-with-lease  and a refspec starting with +; the push and
                                            landing scripts push with lease from their
                                            own process, which this hook does not see
  gh release create without --draft         and gh release edit --draft=false
  gh api that does one of the two           a write of `git/refs/heads/main`; a release made
                                            without `draft=true`, or edited with `draft=false`
  gh pr merge --admin                       it merges past the required checks
  Edit or Write on .claude/settings.json    the owner edits it
  git reset --hard <commit>                 onto a commit other than HEAD while tracked
                                            files are changed: the move would discard
                                            them; `git reset --keep` keeps them, or stops

`git reset --hard` with no commit, or with HEAD, passes: it is a discard that was meant.

It reads each command of a chain (`&&`, `||`, `;`, `|`, a new line), and follows a `cd` in
it: a git command is judged in the checkout it runs in. A `cd` between `(` and `)`, on one
side of a pipe or in the background changes no folder after it; a `cd` earlier in a list
sent to the background (`cd x && y &`) is still followed. After a `cd` it cannot
follow (`cd $FOLDER`, `cd -`, a folder that does not exist), a push is judged in the call's folder and a reset passes,
except one whose `git -C` gives a whole path. A redirection is not read as an argument. It guards
against a mistake, not a sandbox: a command hidden in `bash -c`, `$(...)` or a script is
not read, nor is a file `gh api --input` sends. Every other `gh api` call passes.

Exit: 0 allowed · 1 the call could not be read (Claude Code goes on and shows the message)
      · 2 refused (Claude Code blocks the call and gives the agent the message)
"""

from __future__ import annotations

import json
import re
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
# `gh api` options that take the next word as their value; the ones that give a field, and
# so make a call with no method a POST.
API_FIELDS = {"-f", "--raw-field", "-F", "--field"}
API_VALUED = API_FIELDS | {"-X", "--method", "-H", "--header", "-q", "--jq", "-t", "--template", "--input",
                           "--hostname", "-p", "--preview", "--cache"}
MAIN_REF = re.compile(rf"repos/[^/]+/[^/]+/git/refs/heads/{MAIN}")
RELEASES = re.compile(r"repos/[^/]+/[^/]+/releases(?P<one>/(?!generate-notes$)[^/]+)?")
# `git config` options that take the next word as their value.
CONFIG_VALUED = {"-f", "--file", "--blob", "--type", "--default", "--comment", "--value", "--url"}
# The hooks a folder must hold one of to be a checkout's own hooks folder.
HOOKS = ("pre-commit", "commit-msg", "prepare-commit-msg", "pre-push", "pre-rebase", "pre-merge-commit", "post-commit",
         "post-checkout", "post-merge", "post-rewrite", "applypatch-msg", "pre-applypatch", "post-applypatch",
         "reference-transaction", "pre-auto-gc", "post-index-change", "sendemail-validate", "fsmonitor-watchman",
         "p4-changelist", "p4-prepare-changelist", "p4-post-changelist", "p4-pre-submit")
SHOWN = 5  # the changed files a refusal names


class Mistake(str):
    """A refusal of a call that no line of method § 4 names."""


def parts(command: str) -> list[list[str] | str]:
    """A chain in order: the words of each command, and between them the operators as one
    string. A new line ends a command, as `;` does. A redirection is left out: its
    operator, its target and the file descriptor before it."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:  # an unclosed quote: read it word by word
        words = command.replace("\n", " ; ").split()
    found: list[list[str] | str] = []
    current: list[str] = []
    target = False  # the next word is a redirection's target
    # shlex gives `)>` or `<(` as one word: each parenthesis is read apart.
    for word in (piece for word in words
                 for piece in (re.findall(r"[()]|[^()]+", word) if word and set(word) <= set("&|;()<>") else [word])):
        if target and word != "(":  # `<(`: a command follows, no target
            target = False
        elif not word:  # an empty argument, `''`
            current.append(word)
        elif word in OPERATORS or set(word) <= set("&|;()"):
            target = False
            if current:
                found.append(current)
            current = []
            found.append(word)
        elif set(word) <= set("<>&|"):
            if current and current[-1].isdigit():
                current.pop()
            target = True
        else:
            current.append(word)
    if current:
        found.append(current)
    return found


def segments(command: str) -> list[list[str]]:
    """The words of each command of a chain."""
    return [part for part in parts(command) if isinstance(part, list)]


def in_a_subshell(chain: list[list[str] | str], at: int) -> bool:
    """Whether the command at `at` is one side of a pipe or runs in the background: its
    `cd` then changes no folder but its own."""
    before = chain[at - 1].strip("()") if at and isinstance(chain[at - 1], str) else ""
    after = chain[at + 1].strip("()") if at + 1 < len(chain) and isinstance(chain[at + 1], str) else ""
    return before in ("|", "|&") or after in ("|", "|&", "&")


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


def checkout_root(folder: Path) -> Path | None:
    try:
        result = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return Path(result.stdout.rstrip("\n")).resolve() if result.returncode == 0 else None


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
    if not target.is_absolute():
        if folder is None:
            return None
        target = folder / target
    return target if target.is_dir() else None  # the shell's `cd` fails too, and stays where it was


def git_refusal(words: list[str], cwd: Path, known: bool = True) -> str | None:
    """`cwd`: the folder the command runs in; `known`: False after a `cd` that was not followed."""
    folder, configs, at = cwd, [], 1
    while at < len(words) and words[at].startswith("-"):
        option = words[at]
        if option in GIT_VALUED and at + 1 < len(words):
            if option == "-C":
                known = known or Path(words[at + 1]).is_absolute()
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
    if sub == "config":
        return config_refusal(args, folder)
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


def config_refusal(args: list[str], folder: Path) -> str | None:
    positional, options, skip = [], set(), False
    for arg in args:
        if skip:
            skip = False
        elif arg.startswith("-"):
            options.add(arg)
            skip = arg in CONFIG_VALUED
        else:
            positional.append(arg)
    verb = positional.pop(0) if positional and positional[0] in ("get", "set", "unset", "list") else ""
    if not positional or positional[0].lower() != "core.hookspath" or verb in ("get", "list"):
        return None
    if verb == "unset" or options & {"--unset", "--unset-all"}:
        return "a hook is never bypassed: `core.hooksPath` is not unset"
    if len(positional) < 2 or any(option.startswith("--get") for option in options):
        return None  # a read
    top, value = checkout_root(folder), Path(positional[1])  # git reads a relative path from the root
    own = False
    if top and not value.is_absolute() and not options & {"--global", "--system"}:
        hooks = (top / value).resolve()
        own = top in hooks.parents and ".git" not in hooks.relative_to(top).parts and any((hooks / name).is_file() for name in HOOKS)
    return None if own else (
        "a hook is never bypassed: `core.hooksPath` is set only to a folder of the checkout that holds a git hook, by its"
        " path from the root (`.githooks`), with no `--global` or `--system`")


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
        f" file(s) ({names}): `git reset --keep {commits[0]}` moves the branch and keeps them, or stops"
        " and changes nothing where the move would overwrite one, and then commit or stash them first; to"
        " discard them, `git reset --hard` first")


def api_refusal(args: list[str]) -> str | None:
    """A `gh api` call that moves `main` or publishes a release."""
    path, method, fields, body, at = "", "", {}, False, 0
    while at < len(args):
        arg, value = args[at], None
        if arg.startswith("--") and "=" in arg:
            arg, value = arg.split("=", 1)
        elif re.match(r"-[XfFHqtp].", arg) and not arg.startswith("--"):
            arg, value = arg[:2], arg[2:].removeprefix("=")
        if value is None and arg in API_VALUED:
            at += 1
            value = args[at] if at < len(args) else ""
        if arg in ("-X", "--method"):
            method = (value or "").upper()
        elif arg in API_FIELDS:
            key, _, held = (value or "").partition("=")
            fields[key] = held.lower()
        elif arg == "--input":
            body = True
        elif not arg.startswith("-") and not path:
            path = re.sub(r"^(https://api\.github\.com)?/", "", arg).split("?", 1)[0].rstrip("/")
        at += 1
    if (method or ("POST" if fields or body else "GET")) == "GET":
        return None
    if MAIN_REF.fullmatch(path):
        return f"the agent never moves `{MAIN}`, by `gh api` either: land the branch through its PR"
    release = RELEASES.fullmatch(path)
    if release and method != "DELETE":
        draft = fields.get("draft")
        if draft in ("false", "0") or not release["one"] and draft != "true":
            return "a release is published by the owner alone, by `gh api` either"
    return None


def gh_refusal(words: list[str]) -> str | None:
    if words[1:2] == ["api"]:
        return api_refusal(words[2:])
    if words[1:3] == ["pr", "merge"] and {"--admin", "--admin=true"} & set(words[3:]):
        return Mistake("nothing merges past the required checks: no `gh pr merge --admin`")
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
    outside: list[Path | None] = []  # the folder outside each open `(`
    chain = parts(given.get("command") or "")
    for at, part in enumerate(chain):
        if isinstance(part, str):
            for mark in part:
                if mark == "(":
                    outside.append(folder)
                elif mark == ")" and outside:
                    folder = outside.pop()
            continue
        words = program(part)
        if not words:
            continue
        name = Path(words[0]).name
        if name == "cd":
            if not in_a_subshell(chain, at):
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

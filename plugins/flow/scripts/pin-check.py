#!/usr/bin/env python3
"""pin-check.py — the plugins installed for this project, and the one this session loaded, are
the version its settings ask for.

Use, from the project's checkout:
  python3 <plugin>/scripts/pin-check.py

It reads `.claude/settings.json`: each marketplace of `extraKnownMarketplaces` whose
source is a GitHub repository with a `ref`. For that marketplace it takes the plugins the
settings enable and those Claude Code has installed for the project (the project's entry
of `plugins/installed_plugins.json`, else the user's), and compares each installed
version with the `version` of the plugin's `plugin.json` at that `ref`, read with
`gh api`. A plugin the settings enable and that is not installed for the project fails
too. With no `ref`, nothing is checked.

A session keeps the plugins it loaded when it opened, whatever is installed since. The
script's own folder says which one this session loaded, for the plugin whose skill runs it
and for no other: a skill of `flow` checks `flow`, a skill of `app` checks `app`. Run from a
folder where Claude Code did not install it (a plain checkout), it checks no loaded version.

Versions, not commits: Claude Code keeps a plugin's files in a cache shared by every
project, one folder per version, written once; the commit it records for a project is a
label, and `claude plugin update` leaves a plugin whose version did not move (measured
2026-12-13, Claude Code 2.1.346). What it does not see: a cache folder of the right
version that a project with no `ref` filled from an unreleased commit.

It reads files and GitHub, and writes nothing. Python 3.10 or later. Exit codes: 0 the
versions are those of the `ref`, or no marketplace has a `ref`, said in one line; 1 a
version differs, each line naming both and what to do (the commands to run, one a line, or
a new session to open); 2 it could
not check (usage, a file it cannot read, GitHub unreachable), the reason on stderr.
"""

import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote


class Unreadable(Exception):
    """Exit code 2; the message says what."""


def project_root() -> Path:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    return Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else Path.cwd().resolve()


def read_json(file: Path, what: str) -> dict:
    try:
        held = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Unreadable(f"{what} ({file}) cannot be read: {error}") from error
    if not isinstance(held, dict):
        raise Unreadable(f"{what} ({file}) is not a JSON object")
    return held


def pinned(settings: dict) -> dict[str, tuple[str, str]]:
    """Marketplace name → (GitHub repository, ref), for each the settings pin."""
    found = {}
    for name, entry in (settings.get("extraKnownMarketplaces") or {}).items():
        source = entry.get("source") if isinstance(entry, dict) else None
        if isinstance(source, dict) and source.get("source") == "github" and source.get("repo") and source.get("ref"):
            found[name] = (str(source["repo"]), str(source["ref"]))
    return found


def at_ref(repo: str, ref: str, path: str) -> dict:
    """A JSON file of the repository as the ref has it."""
    url = f"repos/{repo}/contents/{quote(path)}?ref={quote(ref, safe='')}"
    try:
        result = subprocess.run(["gh", "api", url, "--jq", ".content"], capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Unreadable(f"`gh api {url}` did not run: {error}") from error
    if result.returncode != 0:
        raise Unreadable(f"`gh api {url}` failed: {(result.stderr or result.stdout).strip()}")
    try:
        held = json.loads(base64.b64decode(result.stdout))
    except ValueError as error:
        raise Unreadable(f"{path} at `{ref}` of {repo} is not JSON: {error}") from error
    if not isinstance(held, dict):
        raise Unreadable(f"{path} at `{ref}` of {repo} is not a JSON object")
    return held


def wanted(repo: str, ref: str) -> dict[str, str]:
    """Plugin name → the version its `plugin.json` holds at the ref, for the plugins the
    marketplace keeps in its own repository."""
    versions = {}
    for plugin in at_ref(repo, ref, ".claude-plugin/marketplace.json").get("plugins") or []:
        source = plugin.get("source") if isinstance(plugin, dict) else None
        if not isinstance(source, str) or not plugin.get("name"):
            continue
        folder = source.removeprefix("./").strip("/")
        manifest = at_ref(repo, ref, f"{folder}/.claude-plugin/plugin.json" if folder else ".claude-plugin/plugin.json")
        versions[str(plugin["name"])] = str(manifest.get("version", ""))
    return versions


def installed_for(entries: list, root: Path) -> dict | None:
    """What is installed for this project: its own entry, else the user's."""
    own = user = None
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        where = entry.get("projectPath")
        if entry.get("scope") in ("project", "local") and where and Path(where).resolve() == root:
            own = entry
        elif entry.get("scope") == "user":
            user = entry
    return own if own is not None else user


def loaded_from(entry: dict, here: Path) -> str | None:
    """The version of the plugin that holds this script, when `here` is a folder Claude Code
    installed the entry's plugin in: it keeps one folder per version, side by side."""
    where = entry.get("installPath")
    if not where or Path(where).parent.resolve() != here.parent.resolve():
        return None
    return str(read_json(here / ".claude-plugin" / "plugin.json", "the manifest of the plugin this session loaded").get("version", ""))


def check(root: Path, home: Path, here: Path) -> tuple[list[str], int]:
    file = root / ".claude" / "settings.json"
    settings = read_json(file, "the project's settings") if file.is_file() else {}
    pins = pinned(settings)
    if not pins:
        return ["No marketplace of .claude/settings.json has a `ref`: nothing is checked."], 0
    plugins = read_json(home / "plugins" / "installed_plugins.json", "Claude Code's list of installed plugins").get("plugins")
    if not isinstance(plugins, dict):
        raise Unreadable(f"Claude Code's list of installed plugins ({home / 'plugins' / 'installed_plugins.json'}) holds no `plugins`")
    enabled = {name for name, on in (settings.get("enabledPlugins") or {}).items() if on}
    same, differs, commands, reopen = [], [], [], []
    for marketplace, (repo, ref) in pins.items():
        updates = []
        for plugin, version in wanted(repo, ref).items():
            name = f"{plugin}@{marketplace}"
            entry = installed_for(plugins.get(name), root)
            if entry is None and name not in enabled:
                continue
            have = None if entry is None else str(entry.get("version", ""))
            loaded = None if entry is None else loaded_from(entry, here)
            if loaded is not None and loaded != have:
                reopen.append(f"{name}: this session loaded {loaded}, {have} is installed: open a new session.")
            if have == version:
                same.append(f"{name} {version}")
            elif have is None:
                differs.append(f"{name}: not installed for this project, `{ref}` holds {version}")
                updates.append(f"claude plugin install {name} --scope project")
            else:
                differs.append(f"{name}: installed {have}, `{ref}` holds {version}")
                updates.append(f"claude plugin update {name} --scope project")
        if updates:
            # The machine's entry of the marketplace is shared: point it at this project's ref first.
            commands += [f"claude plugin marketplace add {repo}#{ref} --scope project", *updates]
    if reopen and not differs:
        return reopen, 1
    if differs:
        return [*reopen, *differs, "Run from the project, one command a call, then restart the session:", *(f"  {command}" for command in commands)], 1
    refs = ", ".join(f"`{ref}`" for _, ref in pins.values())
    return [(", ".join(same) or "No plugin of a pinned marketplace is enabled or installed") + f": as {refs} asks."], 0


def main(argv: list[str]) -> int:
    if argv:
        print("usage: pin-check.py   (from the project's checkout, no argument)", file=sys.stderr)
        return 2
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    try:
        # Not resolved: `app` holds the script by a link, and its folder is the one that says who runs it.
        lines, code = check(project_root(), home, Path(__file__).absolute().parents[1])
    except Unreadable as unreadable:
        print(f"pin-check: {unreadable}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

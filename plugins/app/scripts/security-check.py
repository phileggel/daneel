#!/usr/bin/env python3
"""security-check.py — the security breaches a script can tell by their form, so no agent looks for them by reading.

  security-check.py [--base <ref>]
      reads the files of the checkout and compares with the commit the branch left <ref>
      at (default `origin/main`, else `main`). A file fails a check when it breaks it more
      often than on the base: a failure is one line per place the base does not have, the
      path and its line first, the check's name last. It never prints a secret.

    dangerous-call    a `.ts` or `.tsx` file of `src/`, tests apart, holds
                      `dangerouslySetInnerHTML`, `eval(` (the window's too), `new Function(`, a `setTimeout` or a
                      `setInterval` of a string, a `javascript:` URI, `document.write(`, or
                      sets `innerHTML` or `outerHTML`
    secret            any text file holds a secret by its form: a key `sk-…`, a GitHub token
                      (`ghp_…`, `github_pat_…`), a Slack token (`xoxb-…`), an AWS key
                      (`AKIA…`), a `PRIVATE KEY` block; one that holds `EXAMPLE` is none
    env-file          a `.env`, a `.env.local` or a `.env.<name>.local` is committed
    wide-reach        a file of `src-tauri/capabilities/` lets `shell` execute or spawn with no
                      `allow` list, or lets `http` reach `*`, `https://*` or `http://*`

What differs between projects is read from `.claude/daneel.json` as the base has it, key
`security-check`:
  `exempt`    per check, the paths it does not read, `*` allowed (default `{}`)

What it does not see: a secret with no known form (a password in a constant), or in a
lock file, a binary or a file git ignores; a call reached by another name; a comment of a
frontend file, which it does not read.

It reads the files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 no
failure; 1 at least one failure, each printed; 2 usage error, a setting it does not know,
or no base to compare with.
"""

import json
import posixpath
import re
import sys

from check_base import Files, Found, code_lines, guarded, load_settings, run_named_checks

SETTINGS = {"exempt": {}}
NOT_TEXT = re.compile(r"\.(?:png|ico|icns|jpe?g|gif|webp|bmp|svg|pdf|db|sqlite3?|woff2?|ttf|otf|eot|zip|gz|xlsx?|docx?|ods|mp[34]|wav|ogg|bin|exe|dll|lock)$"
                      r"|(?:^|/)(?:package-lock\.json|pnpm-lock\.yaml)$", re.I)
ENV_FILE = re.compile(r"\.env(?:\.(?:\w+\.)?local)?")
DANGEROUS = re.compile(
    r"(dangerouslySetInnerHTML)\b|(?:(?<![\w.$])|\b(?:window|globalThis|self)\.)(eval)\(|\bnew (Function)\(|\b(setTimeout|setInterval)\(\s*[\"'`]|[\"'`](javascript:)(?![\"'`](?!\s*\+))"
    r"|\.(innerHTML|outerHTML)\s*\+?=(?!=)|\b(document\.write(?:ln)?)\("
)
SECRET = re.compile(
    r"\b(sk-)(?=[\w-]*\d)[\w-]{20,}|\b(gh[pousr]_)[A-Za-z0-9]{36}|\b(github_pat_)\w{40,}|\b(xox[baprs]-)[\w-]{10,}|\b(AKIA)[0-9A-Z]{16}\b"
    r"|(-----BEGIN [A-Z ]*PRIVATE KEY)-----"
)


def read_by_this_script(path: str) -> bool:
    return NOT_TEXT.search(path) is None


def named(found: re.Match) -> str:
    return next(group for group in found.groups() if group)


def dangerous_call(files: Files, settings: dict) -> Found:
    return [(path, (number, f"`{named(held)}` runs text as code or as HTML: render the value, or call the function itself", line))
            for path, text in files.items()
            if path.startswith("src/") and path.endswith((".ts", ".tsx")) and not re.search(r"\.(?:test|spec)\.tsx?$", path)
            for number, line in code_lines(text) for held in DANGEROUS.finditer(line)]


def secret(files: Files, settings: dict) -> Found:
    return [(path, (number, f"a secret, by its form (`{named(held)}…`): revoke it, then read it from the environment", held[0]))
            for path, text in files.items() for number, line in enumerate(text.splitlines(), 1)
            for held in SECRET.finditer(line) if "EXAMPLE" not in held[0]]


def env_file(files: Files, settings: dict) -> Found:
    return [(path, (1, "an environment file is committed: ignore it, and revoke what it holds", path))
            for path in files if ENV_FILE.fullmatch(posixpath.basename(path))]


def wide_reach(files: Files, settings: dict) -> Found:
    found = []
    for path, text in files.items():
        if not (path.startswith("src-tauri/capabilities/") and path.endswith(".json")):
            continue
        try:
            permissions = json.loads(text)["permissions"]
        except (json.JSONDecodeError, KeyError, TypeError):
            continue        # the build says so
        for entry in permissions if isinstance(permissions, list) else []:
            name = entry.get("identifier") if isinstance(entry, dict) else entry
            allowed = entry.get("allow") if isinstance(entry, dict) else None
            if not isinstance(name, str):
                continue
            number = text.count("\n", 0, max(text.find(json.dumps(name)), 0)) + 1
            if name in ("shell:allow-execute", "shell:allow-spawn") and not allowed:
                found.append((path, (number, f"`{name}` runs any program: give it an `allow` list", name)))
            for target in allowed if name.startswith("http:") and isinstance(allowed, list) else []:
                url = target.get("url") if isinstance(target, dict) else target
                if isinstance(url, str) and re.fullmatch(r"(?:https?://)?\*+(?::\*)?(?:/\**)?", url):
                    found.append((path, (number, f"`{name}` reaches every host: name those the app calls", url)))
    return found


CHECKS = {"dangerous-call": dangerous_call, "secret": secret, "env-file": env_file, "wide-reach": wide_reach}


def main() -> int:
    return run_named_checks("security-check", "The security breaches a script can tell by their form.", CHECKS, read_by_this_script,
                            lambda root, base: load_settings(root, base, "security-check", SETTINGS))


if __name__ == "__main__":
    sys.exit(guarded("security-check", main))

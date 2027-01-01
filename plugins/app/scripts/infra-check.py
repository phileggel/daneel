#!/usr/bin/env python3
"""infra-check.py — what is mechanical in a project's workflows, settings, scripts, prompts and configuration, so no agent decides it by reading.

  infra-check.py [--base <ref>]
      reads the files below in the checkout and in the commit the branch left <ref> at
      (default `origin/main`, else `main`). A file fails a check when it breaks it more
      often than on the base: a failure is one line per place the base does not have, the
      path and its line first, the check's name last.

  Workflows (`.github/workflows/`)
    pinned-action        a `uses:` of a third party's action or workflow is at no 40-digit
                         commit; `actions/*` and `github/*` are no third party
    job-timeout          a job has no `timeout-minutes`, except one that calls a workflow
    kept-credentials     in a workflow that runs an agent (it names `claude-code-action`,
                         `claude -p`, `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY`), an
                         `actions/checkout` has no `persist-credentials: false`
    windows-shell        in a job on Windows, a `run:` step has no `shell:` and no
                         `defaults` give one, except a step whose `if:` names another system
    write-on-pull-request  a workflow that runs on `pull_request` or `pull_request_target`
                         grants `contents: write`, at its top or to a job with no `if:`
    required-job         a name of `required-checks.json` is no job's `name:`, nor its
                         key; a matrix job's may end with its values, `Build (linux)`;
                         `a / b` is the job `a` that calls a workflow
  Settings (`.claude/settings.json`)
    wide-allow           an allow entry is `Bash`, `Bash(*)`, or `Bash(<name> *)` or
                         `Bash(<name>:*)` with the name `bash`, `sh`, `rm`, `curl`, `wget`
                         or `sudo`
  Prompts (`.claude/**/*.md`, `CLAUDE.md`)
    compound-shell       a `bash` or `sh` block holds `&&`, `||`, `;`, `$(…)`
  Scripts (`scripts/`, `.githooks/`)
    bash-header          a bash file has no `#!/usr/bin/env bash`, or no
                         `set -euo pipefail` (`-uo` with a comment on the line, where it
                         goes on after a failure); one that another file sources, or whose comment
                         says it is `sourced`, is not read
    bash-eval            an `eval` on a variable, or a download piped into a shell
    python-header        a Python command (it has `__main__`, and is no test) has no
                         `#!/usr/bin/env python3`
    python-encoding      an `open()` in text mode has no `encoding`
    python-except        an `except:` names no exception
    python-eval          `eval` or `exec` on what is no literal, `os.system`, or
                         `shell=True` with a command that is no literal
  Configuration
    version              `package.json`, `src-tauri/Cargo.toml` and `tauri.conf.json` do not
                         hold one version; a file that states none is not compared
    bundle               in `tauri.conf.json`: `bundle.active` is not `true`, `targets` is
                         `all`, an installer's icon is missing (`.ico` for Windows, `.icns` for
                         macOS, `.png` for Linux), the updater has no `pubkey` or no
                         `endpoints`, a window has no `minWidth` or `minHeight`; or
                         `package.json` has no `tauri` script
    wide-capability      a capability grants `*` or `allow-*`, or names the window `*`
                         where `tauri.conf.json` has more than one
    any-version          a dependency's version is `*`

What differs between projects is read from `.claude/daneel.json` as the base has it, key
`infra-check`:
  `exempt`    per check, the paths it does not read, `*` allowed (default `{}`)
  `unpinned`  the actions that may go unpinned, `*` allowed
              (default `["actions/*", "github/*"]`)

It reads a workflow by its lines and their indentation. What it does not see: a workflow
written in YAML's flow style, or through an anchor; a job on Windows whose system comes
from another workflow's input; a required job whose `name:` is an expression, which it
takes for any name; what a script it calls does; a command written over several lines; a
Python function called by another name (`from os import system`).

It reads the files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 no
failure; 1 at least one failure, each printed; 2 usage error, a setting it does not know,
a `required-checks.json` it cannot read, or no base to compare with.
"""

import argparse
import ast
import fnmatch
import json
import posixpath
import re
import sys
from pathlib import Path

from check_base import Place, Stop, base_commit, git, guarded, load_settings, new_places, project_root, renamed, tracked

SETTINGS = {"exempt": {}, "unpinned": ["actions/*", "github/*"]}
WORKFLOWS = ".github/workflows/"
CONF = "src-tauri/tauri.conf.json"
CARGO = "src-tauri/Cargo.toml"
AGENT = re.compile(r"claude-code-action|\bclaude\s+-p\b|CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_API_KEY")

Files = dict[str, str]
Found = list[tuple[str, Place]]


def read_by_this_script(path: str) -> bool:
    return (
        (path.startswith((WORKFLOWS, "src-tauri/capabilities/")) and path.endswith((".yml", ".yaml", ".json")))
        or (path.startswith(("scripts/", ".githooks/")) and not path.endswith(".md"))
        or (path.startswith(".claude/") and path.endswith(".md"))
        or path in (".claude/settings.json", "CLAUDE.md", "package.json", "required-checks.json", CARGO, CONF)
    )


def at(text: str, needle: str) -> int:
    """The line that first holds the text, else 1."""
    index = text.find(needle)
    return text.count("\n", 0, index) + 1 if index >= 0 else 1


def parsed(files: Files, path: str) -> dict:
    """The JSON object of the file; empty when there is none, or when it is not one."""
    try:
        value = json.loads(files.get(path, "{}"))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def part(value, *names) -> dict:
    """The object at that path, or an empty one."""
    for name in names:
        value = value.get(name) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


# -------------------------------------------------------------------- workflows

Line = tuple[int, str]


def indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def block(lines: list[Line], name: str, column: int) -> list[Line] | None:
    """The lines under `name:` at that column, the value on its own line first; None
    without the key."""
    for index, (number, line) in enumerate(lines):
        found = re.match(rf"( {{{column}}})[\"']?{re.escape(name)}[\"']?:(?:\s+(.*))?$", line)
        if found:
            under = [(number, found[2])] if found[2] else []
            for later in lines[index + 1:]:
                if indent(later[1]) < column or (indent(later[1]) == column and not later[1].lstrip().startswith("- ")):
                    break
                under.append(later)
            return under
    return None


def value(lines: list[Line], name: str, column: int) -> str:
    """The scalar of the key, without its quotes and its comment; "" when there is none."""
    under = block(lines, name, column)
    return re.sub(r"\s+#.*", "", under[0][1]).strip().strip("\"'") if under else ""


def workflow(text: str) -> tuple[list[Line], list[tuple[str, int, list[Line], list[list[Line]]]]]:
    """The lines that hold something, and each job: its key, its line, its lines and its
    steps, each step's first dash read as a space."""
    lines = [(number, line.rstrip()) for number, line in enumerate(text.splitlines(), 1)
             if line.strip() and not line.lstrip().startswith("#")]
    jobs, under = [], block(lines, "jobs", 0) or []
    column = indent(under[0][1]) if under else 0
    for number, line in under:
        found = re.match(rf" {{{column}}}([\w-]+):\s*(?:#.*)?$", line)
        if found:
            body = block(under, found[1], column) or []
            inner = indent(body[0][1]) if body else 0
            steps: list[list[Line]] = []
            dashes = None
            for where, step in block(body, "steps", inner) or []:
                dashes = indent(step) if dashes is None else dashes
                if indent(step) == dashes and step.lstrip().startswith("-"):
                    steps.append([])
                    step = step.replace("-", " ", 1)
                if steps:
                    steps[-1].append((where, step))
            jobs.append((found[1], number, body, steps))
    return lines, jobs


def step_value(step: list[Line], name: str) -> str:
    return value(step, name, indent(step[0][1]))


def workflows(files: Files) -> list[tuple[str, str]]:
    return [(path, text) for path, text in files.items() if path.startswith(WORKFLOWS)]


def pinned_action(files: Files, settings: dict) -> Found:
    found = []
    for path, text in workflows(files):
        used = [block(lines, "uses", indent(lines[0][1])) for _, _, body, steps in workflow(text)[1] for lines in (body, *steps) if lines]
        for number, line in [under[0] for under in used if under]:
            named = re.split(r"\s", line.strip("\"'"))[0].strip("\"'")
            if named.startswith(("./", "$/", "docker://")):
                continue
            action, _, ref = named.partition("@")
            if not re.fullmatch(r"[0-9a-f]{40}", ref) and not any(fnmatch.fnmatchcase(action, name) for name in settings["unpinned"]):
                found.append((path, (number, f"`{action}` is at `{ref}`: pin it to the commit, the version in a comment", line)))
    return found


def job_timeout(files: Files, settings: dict) -> Found:
    return [(path, (number, f"the job `{key}` has no `timeout-minutes`", key))
            for path, text in workflows(files) for key, number, body, _ in workflow(text)[1]
            if body and block(body, "timeout-minutes", indent(body[0][1])) is None and block(body, "uses", indent(body[0][1])) is None]


def kept_credentials(files: Files, settings: dict) -> Found:
    found = []
    for path, text in workflows(files):
        lines, jobs = workflow(text)
        if not any(AGENT.search(line) for _, line in lines):
            continue
        for key, _, _, steps in jobs:
            for step in steps:
                if step_value(step, "uses").startswith("actions/checkout@") and not any(
                    re.search(r"persist-credentials:\s*[\"']?false", line) for _, line in step
                ):
                    found.append((path, (step[0][0], f"the job `{key}` checks out with its token kept, in a workflow that runs an agent: "
                                                     "`persist-credentials: false`", key)))
    return found


def windows_shell(files: Files, settings: dict) -> Found:
    found = []
    for path, text in workflows(files):
        lines, jobs = workflow(text)
        for key, _, body, steps in jobs:
            column = indent(body[0][1]) if body else 0
            system = " ".join(line for _, line in block(body, "runs-on", column) or [])
            strategy = [line for _, line in block(body, "strategy", column) or []]
            for axis in re.findall(r"matrix\.([\w-]+)", system):
                system += " ".join(held for held in strategy if re.search(rf"\b{axis}:", held) or held.lstrip().startswith("- "))
            given = [line for where in (block(lines, "defaults", 0), block(body, "defaults", column)) for _, line in where or []]
            if "windows" not in system.lower() or any("shell:" in line for line in given):
                continue
            for step in steps:
                if block(step, "run", indent(step[0][1])) is None or step_value(step, "shell"):
                    continue
                if re.search(r"==\s*'(?:linux|macos|ubuntu)|!=\s*'windows", step_value(step, "if"), re.I):
                    continue
                found.append((path, (step[0][0], f"a `run:` of the job `{key}`, on Windows, names no `shell:`", step[0][1])))
    return found


def write_on_pull_request(files: Files, settings: dict) -> Found:
    found = []
    for path, text in workflows(files):
        lines, jobs = workflow(text)
        triggers = " ".join(line for _, line in block(lines, "on", 0) or [])
        if not re.search(r"\bpull_request(?:_target)?\b", triggers):
            continue
        granted = [("the workflow", block(lines, "permissions", 0))]
        granted += [(f"the job `{key}`", block(body, "permissions", indent(body[0][1])))
                    for key, _, body, _ in jobs if body and block(body, "if", indent(body[0][1])) is None]
        for who, under in granted:
            for number, line in under or []:
                if re.search(r"\bcontents:\s*write\b|^\s*write-all\b", line):
                    found.append((path, (number, f"{who} has `contents: write` and runs on a pull request", who)))
    return found


def required_job(files: Files, settings: dict) -> Found:
    path = "required-checks.json"
    if path not in files:
        return []
    try:
        listed = json.loads(files[path])["checks"]
    except (json.JSONDecodeError, KeyError, TypeError):
        listed = None
    if not isinstance(listed, list) or not listed or not all(isinstance(name, str) and name for name in listed):
        raise Stop(f"{path} holds no `checks`, a list of names that is not empty")
    names = []
    for _, text in workflows(files):
        for key, _, body, _ in workflow(text)[1]:
            column = indent(body[0][1]) if body else 0
            stated = value(body, "name", column) or key
            pattern = re.escape(re.sub(r"\$\{\{.*?\}\}", "\0", stated)).replace(re.escape("\0"), ".+")
            strategy = block(body, "strategy", column) or []
            if "${{" not in stated and any(re.match(r"\s*(?:\{\s*)?matrix:", line) for _, line in strategy):
                pattern += r"(?: \(.+\))?"      # GitHub adds the matrix's values
            names.append(pattern + (r" / .+" if block(body, "uses", column) is not None else ""))
    return [(path, (at(files[path], json.dumps(name, ensure_ascii=False)), f"`{name}` is the name of no job: a pull request waits for it for ever", name))
            for name in listed if not any(re.fullmatch(pattern, name) for pattern in names)]


# ---------------------------------------------------------- settings and prompts

def wide_allow(files: Files, settings: dict) -> Found:
    path = ".claude/settings.json"
    allowed = part(parsed(files, path), "permissions").get("allow", [])
    wide = re.compile(r"Bash(?:\(\s*(?:\*|(?:bash|sh|rm|curl|wget|sudo)(?:\s*:?\*|\s+\*))\s*\))?")
    return [(path, (at(files[path], json.dumps(entry)), f"`{entry}` allows more than one command: name what is run", entry))
            for entry in allowed if isinstance(entry, str) and wide.fullmatch(entry)]


def compound_shell(files: Files, settings: dict) -> Found:
    found = []
    for path, text in files.items():
        if not path.endswith(".md"):
            continue
        fence = until = None
        for number, line in enumerate(text.splitlines(), 1):
            opened = re.match(r"\s*(```+|~~~+)\s*(\w*)", line)
            if opened:
                fence = None if fence is not None else opened[2]
                continue
            if fence not in ("bash", "sh", "shell"):
                until = None
                continue
            if until:       # the text of a heredoc is no command
                until = None if line.strip() == until else until
                continue
            heredoc = re.search(r"<<-?\s*[\"']?(\w+)", line)
            until = heredoc[1] if heredoc else None
            code = re.sub(r"'[^']*'", "''", line)
            code = re.sub(r'("(?:[^"\\]|\\.)*")|(?:^|(?<=\s))#.*', lambda found: found[1] or "", code)
            bare = re.sub(r'"(?:[^"\\]|\\.)*"', '""', code)
            held = re.search(r"&&|\|\||(?<!\\);", bare) or re.search(r"\$\((?!\()", code)
            if held:
                found.append((path, (number, f"`{held[0]}` in a command to run: one command per call, or the allow list does not match it", line)))
    return found


# --------------------------------------------------------------------- scripts

def scripts(files: Files, kind: str) -> list[tuple[str, str]]:
    def is_kind(path: str, text: str) -> bool:
        first = text.split("\n", 1)[0]
        named = {"bash": ".sh", "python": ".py"}[kind]
        return path.endswith(named) or ("." not in posixpath.basename(path) and re.match(rf"#!.*\b{kind}", first) is not None)
    return [(path, text) for path, text in files.items() if path.startswith(("scripts/", ".githooks/")) and is_kind(path, text)]


def bash_header(files: Files, settings: dict) -> Found:
    bash = scripts(files, "bash")
    sourced = {name for text in files.values() for name in re.findall(r"(?:^|[;&{(])\s*(?:source|\.)\s[^;&|\n]*?([\w.-]+\.sh)\b", text, re.M)}
    found = []
    for path, text in bash:
        if posixpath.basename(path) in sourced or re.search(r"^#.*\bsourced\b", text, re.M):
            continue
        if not text.startswith("#!/usr/bin/env bash"):
            found.append((path, (1, "a bash file starts with `#!/usr/bin/env bash`", "shebang")))
        if not re.search(r"^\s*set -(?:E?euo pipefail\b|E?uo pipefail\b.*#)", text, re.M):
            found.append((path, (1, "a bash file sets `set -euo pipefail`, or `set -uo pipefail` with a comment on that line saying why it goes on after a failure", "set")))
    return found


def bash_eval(files: Files, settings: dict) -> Found:
    return [(path, (number, "a variable or a download is run as a command: call the command itself", line))
            for path, text in scripts(files, "bash") for number, line in enumerate(text.splitlines(), 1)
            if not line.lstrip().startswith("#") and re.search(r"(?:^|[\s;&|(])eval\s[^#]*\$|\b(?:curl|wget)\b[^#]*\|\s*(?:sudo\s+)?(?:ba)?sh\b", line)]


def python_header(files: Files, settings: dict) -> Found:
    return [(path, (1, "a Python command starts with `#!/usr/bin/env python3`", "shebang")) for path, text in scripts(files, "python")
            if not re.search(r"(?:^|/)(?:tests/|test_)|_test\.py$", path) and re.search(r"^if __name__ == [\"']__main__[\"']", text, re.M) and not text.startswith("#!/usr/bin/env python3")]


def python_nodes(files: Files, kind) -> list[tuple[str, str, ast.AST]]:
    found = []
    for path, text in scripts(files, "python"):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue        # the project's own lint says so
        found += [(path, text.splitlines()[node.lineno - 1], node) for node in ast.walk(tree) if isinstance(node, kind)]
    return found


def python_encoding(files: Files, settings: dict) -> Found:
    found = []
    for path, line, call in python_nodes(files, ast.Call):
        if not (isinstance(call.func, ast.Name) and call.func.id == "open"):
            continue
        given = {word.arg: word.value for word in call.keywords}
        mode = call.args[1] if len(call.args) > 1 else given.get("mode", ast.Constant("r"))
        text_mode = isinstance(mode, ast.Constant) and "b" not in str(mode.value)
        if text_mode and len(call.args) < 4 and not {"encoding", None} & set(given):
            found.append((path, (call.lineno, "`open()` reads text in the machine's own encoding: pass `encoding=\"utf-8\"`", line)))
    return found


def python_except(files: Files, settings: dict) -> Found:
    return [(path, (node.lineno, "`except:` catches everything, an interruption included: name the exception", line))
            for path, line, node in python_nodes(files, ast.ExceptHandler) if node.type is None]


def python_eval(files: Files, settings: dict) -> Found:
    found = []
    for path, line, call in python_nodes(files, ast.Call):
        first = call.args[0] if call.args else None
        literal = isinstance(first, ast.Constant)
        name = ast.unparse(call.func)
        shell = any(word.arg == "shell" and isinstance(word.value, ast.Constant) and word.value.value is True for word in call.keywords)
        if (not literal and (name in ("eval", "exec") or shell)) or name == "os.system":
            found.append((path, (call.lineno, f"`{name}` runs text as code or through a shell: pass a list of arguments to `subprocess.run`", line)))
    return found


# --------------------------------------------------------------- configuration

def cargo_version(text: str) -> str | None:
    package = re.search(r"^\[package\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    stated = re.search(r'^version\s*=\s*"([^"]+)"', package[1], re.M) if package else None
    return stated[1] if stated else None


def version(files: Files, settings: dict) -> Found:
    stated = {"package.json": parsed(files, "package.json").get("version"), CARGO: cargo_version(files.get(CARGO, "")),
              CONF: parsed(files, CONF).get("version")}
    stated = {path: held for path, held in stated.items() if isinstance(held, str) and re.match(r"\d", held)}
    if len(set(stated.values())) < 2:
        return []
    path = next(iter(stated))
    return [(path, (at(files[path], stated[path]), "one version, not several: " + ", ".join(f"{name} {held}" for name, held in stated.items()), "version"))]


def bundle(files: Files, settings: dict) -> Found:
    conf, text, found = parsed(files, CONF), files.get(CONF, ""), []
    if not conf:
        return []       # none, or one that is not read as JSON

    def wrong(message: str, needle: str) -> None:
        found.append((CONF, (at(text, needle), message, message)))

    held = part(conf, "bundle")
    if held.get("active") is not True:
        wrong("`bundle.active` is not `true`: the build makes no installer", '"bundle"')
    if held.get("targets", "all") == "all":
        wrong("`bundle.targets` is `all`: name the installers the release ships", '"targets"')
    icons = [name for name in held.get("icon", []) if isinstance(name, str)]
    targets = held.get("targets", "all")
    targets = [targets] if isinstance(targets, str) else targets
    for ending, installers in ((".ico", {"nsis", "msi"}), (".icns", {"dmg", "app"}), (".png", {"deb", "rpm", "appimage"})):
        if (installers | {"all"}) & set(targets) and not any(name.endswith(ending) for name in icons):
            wrong(f"`bundle.icon` has no `{ending}`", '"icon"')
    updater = part(conf, "plugins", "updater")
    if updater or held.get("createUpdaterArtifacts"):
        for name in ("pubkey", "endpoints"):
            if not updater.get(name):
                wrong(f"the updater has no `{name}`", '"updater"')
    for index, window in enumerate(part(conf, "app").get("windows") or []):
        for name in ("minWidth", "minHeight"):
            if isinstance(window, dict) and name not in window:
                wrong(f"the window {window.get('label', index)} has no `{name}`", '"windows"')
    package = parsed(files, "package.json")
    if package and "tauri" not in part(package, "scripts"):
        found.append(("package.json", (at(files["package.json"], '"scripts"'), "there is no `tauri` script to run the CLI", "tauri")))
    return found


def wide_capability(files: Files, settings: dict) -> Found:
    found = []
    windows = part(parsed(files, CONF), "app").get("windows") or []
    for path, text in files.items():
        if not path.startswith("src-tauri/capabilities/"):
            continue
        held = parsed(files, path)
        for entry in held.get("permissions") or []:
            name = entry.get("identifier") if isinstance(entry, dict) else entry
            if isinstance(name, str) and re.fullmatch(r"\*|(?:[\w-]+:)*allow-\*", name):
                found.append((path, (at(text, json.dumps(name)), f"`{name}` grants every command: name those the window calls", name)))
        if "*" in (held.get("windows") or []) and len(windows) > 1:
            found.append((path, (at(text, '"windows"'), "the capability is given to every window: name the one that needs it", "windows")))
    return found


def any_version(files: Files, settings: dict) -> Found:
    found = []
    package = parsed(files, "package.json")
    for group in ("dependencies", "devDependencies", "optionalDependencies"):
        for name, held in part(package, group).items():
            if held == "*":
                found.append(("package.json", (at(files["package.json"], json.dumps(name)), f"`{name}` takes any version: give one", name)))
    section = ""
    for number, line in enumerate(files.get(CARGO, "").splitlines(), 1):
        header = re.match(r"\s*\[([^\]]+)\]", line)
        section = header[1] if header else section
        named = re.match(r'\s*([\w-]+)\s*=\s*(?:"\*"|\{.*\bversion\s*=\s*"\*")', line)
        if named and "dependencies" in section:
            table = section.partition("dependencies.")[2]       # `[dependencies.serde]`
            crate = table if table and named[1] == "version" else named[1]
            found.append((CARGO, (number, f"`{crate}` takes any version: give one", crate)))
    return found


CHECKS = {
    "pinned-action": pinned_action, "job-timeout": job_timeout, "kept-credentials": kept_credentials, "windows-shell": windows_shell,
    "write-on-pull-request": write_on_pull_request, "required-job": required_job, "wide-allow": wide_allow,
    "compound-shell": compound_shell, "bash-header": bash_header, "bash-eval": bash_eval, "python-header": python_header,
    "python-encoding": python_encoding, "python-except": python_except, "python-eval": python_eval, "version": version,
    "bundle": bundle, "wide-capability": wide_capability, "any-version": any_version,
}


# ------------------------------------------------------------------ the check

def settings_of(root: Path, base: str) -> dict:
    settings = load_settings(root, base, "infra-check", SETTINGS)
    exempt, unpinned = settings["exempt"], settings["unpinned"]
    if not isinstance(exempt, dict) or not all(
        isinstance(paths, list) and all(isinstance(path, str) for path in paths) for paths in exempt.values()
    ):
        raise Stop("infra-check.exempt in .claude/daneel.json is not an object of check to paths")
    unknown = set(exempt) - set(CHECKS)
    if unknown:
        raise Stop(f"infra-check.exempt in .claude/daneel.json names no check of this script: {', '.join(sorted(unknown))}")
    if not isinstance(unpinned, list) or not all(isinstance(name, str) for name in unpinned):
        raise Stop("infra-check.unpinned in .claude/daneel.json is not a list of actions")
    return settings


def files_now(root: Path) -> Files:
    return {path: (root / path).read_text(encoding="utf-8", errors="replace") for path in tracked(root) if read_by_this_script(path)}


def files_then(root: Path, base: str) -> Files:
    listed = git(root, "ls-tree", "-r", "-z", "--name-only", base).stdout.decode(errors="surrogateescape").split("\0")
    return {path: git(root, "show", f"{base}:{path}").stdout.decode(errors="replace") for path in listed if path and read_by_this_script(path)}


def places_by_file(files: Files, check, settings: dict) -> dict[str, list[Place]]:
    found: dict[str, list[Place]] = {}
    for path, place in check(files, settings):
        found.setdefault(path, []).append(place)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(prog="infra-check.py", description="What is mechanical in a project's tooling.")
    parser.add_argument("--base", metavar="<ref>", help="the base branch (default `origin/main`, else `main`)")
    args = parser.parse_args()
    root = project_root()
    base = base_commit(root, args.base)
    settings = settings_of(root, base)
    now, then, moves = files_now(root), files_then(root, base), renamed(root, base)
    failures = []
    kept = added = 0
    for name, check in CHECKS.items():
        places_now = places_by_file(now, check, settings)
        try:
            before = places_by_file(then, check, settings)
        except Stop:        # a file the base has unreadable, which the branch mends
            before = {}
        for path, places in sorted(places_now.items()):
            if any(fnmatch.fnmatchcase(path, pattern) for pattern in settings["exempt"].get(name, [])):
                continue
            new = new_places(places, before.get(moves.get(path, path), []))
            kept += len(places) - len(new)
            added += len(new)
            failures += [f"{path}:{number}: {message} ({name})" for number, message, _ in new]
    for failure in failures:
        print(failure)
    if failures:
        print(f"infra-check: {added} places to fix, in {len(now)} files read.")
        return 1
    print(f"infra-check: no failure. {len(now)} files read, {kept} places kept from the base and none added.")
    return 0


if __name__ == "__main__":
    sys.exit(guarded("infra-check", main))

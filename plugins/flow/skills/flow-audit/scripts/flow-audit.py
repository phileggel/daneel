#!/usr/bin/env python3
"""Deterministic figures for the /flow-audit skill.

Measures how work moved between two batch ends (releases or `batch/<date>` tags) — the pull requests merged, how long each
took from opening to merging, the longest one waited for its first CI round, the CI rounds and what failed, the runs a push to `main`
started that failed, how long each workflow
runs, how long the batch took, how many issues and Dependabot pull requests
were open at its start and at its end, the backlog by size against its ceiling, the tokens spent by kind of agent and by
model (`session_tokens.py`, read from this machine; the reviewers that run in CI are not in them) — and prints them as one JSON document, beside the
same figures for the batch before when asked. It also reads the repository itself:
which tools the usage log saw and which it never did, the paths the documents name that
no longer exist, and the length of the documents and prompts the agent works from,
beside the batch before. Last, `records`: the window's merged pull requests with their
commits, comments and reviews, the issues filed, closed or discussed in it with their
threads, the last two `batch-audit` issues and the open `flow` issues — the records the
auditor judges, read in a few GitHub calls instead of one per item. Anyone can comment on
a public repository: a comment or a review counts, here and in the lanes' figures, only from
the repository's workflow or an account tied to it (`issue.py`'s rule); `left_out` counts the others and
names their accounts, without their text, and `author_tied` is false on an issue such an
account filed. Then `lanes`: per
reviewer lane, its 🔴 and 🟡 findings on those pull requests and how each was graded. And
`leftovers`: what GitHub and the Project hold at the audit that a clean batch end leaves
none of, an open issue whose slices are all closed among them.

Usage, from the project's checkout:
    python3 <skill>/scripts/flow-audit.py v0.5.0                 # from that batch end to now
    python3 <skill>/scripts/flow-audit.py v0.5.0 v0.6.0          # between two batch ends
    python3 <skill>/scripts/flow-audit.py v0.5.0 v0.6.0 --previous v0.4.0
    python3 <skill>/scripts/flow-audit.py v0.5.0 --pretty
    python3 <skill>/scripts/flow-audit.py v0.5.0 --out logs/flow-audit.json

`--out` writes the document to that file in place of printing it, and makes the file's
folder when the checkout has none: a folder git ignores is in no clone.

A release is named by its tag, dated by the tag, published or not. A batch
that ended without a release is named by its `batch/<date>` tag, dated by the tag. A tag
that is not annotated has no date of its own: the script stops on it (exit 1). It stops
too (exit 1) when two batch ends it is given are not in the same order by date as by
commit, as after a tag was made again with the date of that day. The skill
posts the figures on the batch's `batch-audit` issue. This script has
no judgment — only counting.

The project measured is the git checkout of the working directory, never the plugin's
folder. What differs between projects is read from its `.claude/daneel.json`, key
`flow-audit` (`SETTINGS` below); a project without the file takes the defaults.
"""

from __future__ import annotations

import argparse
import fnmatch
import functools
import importlib.util
import json
import re
import shutil
import statistics
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path


def project_root() -> Path:
    """The checkout of the working directory: the project measured."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path.cwd()
    return Path(top)


ROOT = project_root()

# What a project may set in `.claude/daneel.json` under `flow-audit`, with its default.
SETTINGS = {
    # The workflow whose runs count the CI rounds of a branch: it runs on every push.
    "round_workflow": "Quality",
    # The conventional commit types of the project's commit rules.
    "commit_types": ["feat", "fix", "refactor", "chore", "docs", "test", "ci", "perf", "build"],
    # What the agent works from: rules, the workflow and every prompt. Their length is
    # stated beside the batch before, so a document that only grows is seen.
    "guides": [
        "CLAUDE.md",
        ".claude/skills/*/SKILL.md",
        ".claude/agents/*.md",
        ".claude/rules/*.md",
    ],
    # Records keep the paths of their day; every other document names paths that exist.
    "records": ["CHANGELOG.md"],
    # A backticked token is read as a path only when it starts at the repository root.
    "path_roots": ["src/", "docs/", "scripts/", ".github/", ".claude/"],
}


def load_settings(root: Path) -> dict:
    """The defaults, overridden key by key by the project's `.claude/daneel.json`."""
    path = root / ".claude" / "daneel.json"
    own = json.loads(path.read_text(encoding="utf-8")).get("flow-audit", {}) if path.exists() else {}
    unknown = set(own) - set(SETTINGS)
    if unknown:
        raise SystemExit(f"flow-audit: unknown settings in {path}: {', '.join(sorted(unknown))}")
    return {**SETTINGS, **own}


_SETTINGS = load_settings(ROOT)
ROUND_WORKFLOW = _SETTINGS["round_workflow"]
COMMIT_TYPES = set(_SETTINGS["commit_types"])
GUIDES = tuple(_SETTINGS["guides"])
RECORDS = tuple(_SETTINGS["records"])
PATH_ROOTS = tuple(_SETTINGS["path_roots"])

PULL_REQUEST_FIELDS = (
    "number,title,state,createdAt,mergedAt,closedAt,additions,headRefName,author"
)
ISSUE_FIELDS = "number,createdAt,closedAt"
# The bot's login as `gh` and the API give it.
DEPENDABOT_LOGINS = ("app/dependabot", "dependabot[bot]")
RUN_FIELDS = (
    "workflowName,headBranch,headSha,conclusion,event,createdAt,startedAt,updatedAt,url"
)
# The two halves of the usage log itself: they log the others and never themselves.
LOGGERS = ("usage_log.py", "usage-log.sh")
# A run that ended without passing; a cancelled one is counted apart — nothing ran to its end.
FAILED = ("failure", "timed_out", "startup_failure")
# The backlog and its ceiling are measured by the `backlog` skill's script, shared with
# the coder's check before it files a ticket.
_BACKLOG_PATH = Path(__file__).resolve().parents[2] / "backlog" / "scripts" / "backlog.py"
_spec = importlib.util.spec_from_file_location("backlog", _BACKLOG_PATH)
backlog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backlog)
NOT_WORK = backlog.NOT_WORK
# The Project is read by the plugin's own script, page after page: `gh project item-list`
# stops at its `--limit` and does not say that it left items out.
_PROJECT_PATH = Path(__file__).resolve().parents[3] / "scripts" / "project.py"
_spec = importlib.util.spec_from_file_location("project", _PROJECT_PATH)
project_py = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(project_py)
# Whose comment is read: the accounts `issue.py` reads.
_ISSUE_PATH = Path(__file__).resolve().parents[3] / "scripts" / "issue.py"
_spec = importlib.util.spec_from_file_location("issue", _ISSUE_PATH)
issue_py = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(issue_py)
# The tokens of the batch, read from the session's local records.
_TOKENS_PATH = Path(__file__).resolve().parent / "session_tokens.py"
_spec = importlib.util.spec_from_file_location("session_tokens", _TOKENS_PATH)
session_tokens = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(session_tokens)
PULL_REQUEST_LIMIT = 500
ISSUE_LIMIT = 500
RUN_LIMIT = 1000


def parse_moment(text: str) -> datetime:
    """A GitHub timestamp (`2026-10-04T05:31:00Z`) as an aware datetime."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _within(text: str | None, since: datetime, until: datetime) -> bool:
    return text is not None and since < parse_moment(text) <= until


def _minutes(start: str, end: str) -> float:
    return (parse_moment(end) - parse_moment(start)).total_seconds() / 60


def _rounded(value: float) -> float:
    return round(value, 1)


def commit_type(title: str) -> str:
    """The conventional type a pull request's title starts with, or `other`; a scope or
    a breaking mark (`chore(deps):`, `feat!:`) is read as its type."""
    head = re.sub(r"(\([^)]*\))?!?$", "", title.split(":", 1)[0].strip())
    return head if ":" in title and head in COMMIT_TYPES else "other"


def longest_wait(pull_requests: list[dict], runs: Sequence[dict]) -> dict | None:
    """Of `pull_requests`, the one that waited longest between its opening and its first
    round, and how long: a pull request that conflicts with its base gets no run until
    its branch is brought up to date, and no other figure shows it. A round is a run of
    the round workflow that the pull request started, from its opening to its end. A pull
    request that had none is left out; with no round at all, None. Of two that waited as
    long, the first. When GitHub's list of runs came back full, a pull request opened
    before its oldest run is left out too: its first round may be one the list cut."""
    waits = []
    oldest = min((parse_moment(run["createdAt"]) for run in runs), default=None) if len(runs) >= RUN_LIMIT else None
    for pr in pull_requests:
        opened, ended = parse_moment(pr["createdAt"]), parse_moment(pr.get("mergedAt") or pr["closedAt"])
        if oldest and opened < oldest:
            continue
        rounds = [
            parse_moment(run["createdAt"])
            for run in runs
            if run.get("event") == "pull_request"
            and run.get("workflowName") == ROUND_WORKFLOW
            and run.get("headBranch") == pr["headRefName"]
            and opened <= parse_moment(run["createdAt"]) <= ended
        ]
        if rounds:
            waits.append(((min(rounds) - opened).total_seconds() / 60, -pr["number"]))
    if not waits:
        return None
    minutes, number = max(waits)
    return {"minutes": _rounded(minutes), "pull_request": -number}


def measure_pull_requests(
    pull_requests: list[dict], since: datetime, until: datetime, runs: Sequence[dict] = ()
) -> dict:
    """The pull requests merged in the window, and those closed in it without merging;
    of both, the one that waited longest for its first round (`longest_wait`)."""
    merged = sorted(
        (pr for pr in pull_requests if _within(pr.get("mergedAt"), since, until)),
        key=lambda pr: pr["number"],
    )
    closed = [
        pr
        for pr in pull_requests
        if pr.get("mergedAt") is None and _within(pr.get("closedAt"), since, until)
    ]
    minutes = [_minutes(pr["createdAt"], pr["mergedAt"]) for pr in merged]
    by_type: dict[str, int] = {}
    for pr in merged:
        kind = commit_type(pr["title"])
        by_type[kind] = by_type.get(kind, 0) + 1
    return {
        "merged": len(merged),
        "first": merged[0]["number"] if merged else None,
        "last": merged[-1]["number"] if merged else None,
        "closed_without_merging": sorted(pr["number"] for pr in closed),
        "lines_added": sum(pr.get("additions", 0) for pr in merged),
        "mean_minutes_to_merge": _rounded(statistics.fmean(minutes))
        if minutes
        else None,
        "median_minutes_to_merge": _rounded(statistics.median(minutes))
        if minutes
        else None,
        # How long the batch took: from the first pull request opened to the last merged.
        "minutes_first_opened_to_last_merged": _rounded(
            _minutes(
                min(pr["createdAt"] for pr in merged),
                max(pr["mergedAt"] for pr in merged),
            )
        )
        if merged
        else None,
        "by_type": dict(sorted(by_type.items())),
        "longest_wait_for_a_first_round": longest_wait([*merged, *closed], runs),
    }


def sort_later_rounds(runs: list[dict], relation: Callable[[str, str], str | None]) -> dict:
    """Why each round after a branch's first came, each under one key, so the keys sum
    to the rounds beyond the first: after a failed check of the round before (a failed run
    of any workflow on its commit), with a commit on top; a rebase after a failed check, when
    the round before failed and the round's commit does not descend from it; a rebase, the
    same with the round before green (the push of `merge.py` among them); a fix, a commit
    pushed on top; or unreadable, when `relation(before, sha)` — GitHub's comparison of the
    two commits, `ahead`, `diverged`, … — cannot be read after a green round, so that a
    comparison GitHub refused never passes for a fix. After a failed round, an unreadable
    comparison counts as after a failed check.
    """
    first_seen: dict[tuple[str, str], str] = {}
    failed: set[str] = set()
    for run in runs:
        if run.get("conclusion") in FAILED:
            failed.add(run["headSha"])
        if run.get("workflowName") == ROUND_WORKFLOW:
            key = (run["headBranch"], run["headSha"])
            first_seen[key] = min(first_seen.get(key, run["createdAt"]), run["createdAt"])
    by_branch: dict[str, list[tuple[str, str]]] = {}
    for (branch, sha), seen in first_seen.items():
        by_branch.setdefault(branch, []).append((seen, sha))
    causes = {"after_a_failed_check": 0, "rebase_after_a_failed_check": 0, "rebase": 0, "fix": 0, "unreadable": 0}
    for rounds in by_branch.values():
        shas = [sha for _, sha in sorted(rounds)]
        for before, sha in zip(shas, shas[1:]):
            compared = relation(before, sha)
            if before in failed:
                key = "rebase_after_a_failed_check" if compared == "diverged" else "after_a_failed_check"
                causes[key] += 1
            else:
                if compared is None:
                    causes["unreadable"] += 1
                elif compared == "diverged":
                    causes["rebase"] += 1
                else:
                    causes["fix"] += 1
    return causes


def measure_ci(
    runs: list[dict],
    pull_requests: list[dict],
    since: datetime,
    until: datetime,
    reruns: Sequence[dict] = (),
    relation: Callable[[str, str], str | None] | None = None,
) -> dict:
    """The CI rounds of the window's pull request branches, what failed, how long runs take.

    A round is one pushed commit of a branch that the round workflow ran on; the rounds
    beyond the first of each branch are the ones a rebase or a fix cost. Runs are matched
    to a pull request by its branch, within the window: a pull request opened before the
    window loses the rounds it ran before it. A failure is counted per run, so a commit
    run again after a failure counts once as a round and once per failed run. `gh run list`
    shows a run's last attempt only: `reruns` carries the earlier attempts of each run that
    was re-run (`collect_reruns`), and their failures count too. With
    `relation`, the rounds beyond the first are sorted by their cause.

    `failed_on_main` is apart from the rounds: each run a push to `main` started that
    failed in the window, in its last attempt or an earlier one, with its workflow, its
    commit and its link. A pull request's run passed on that work: the failure is a flaky
    test, the machine, or two changes that do not hold together. A run `main` did not
    start by a push (a scheduled audit) is no finding of a batch.
    """
    branches = {
        pr["headRefName"]
        for pr in pull_requests
        if _within(pr.get("mergedAt"), since, until)
        or (pr.get("mergedAt") is None and _within(pr.get("closedAt"), since, until))
    }

    def in_window(items: list[dict]) -> list[dict]:
        return [
            run
            for run in items
            if run.get("event") == "pull_request"
            and run.get("headBranch") in branches
            and _within(run.get("createdAt"), since, until)
        ]

    in_window_runs = in_window(runs)
    rounds = {
        (run["headBranch"], run["headSha"])
        for run in in_window_runs
        if run.get("workflowName") == ROUND_WORKFLOW
    }
    branches_run = {branch for branch, _ in rounds}
    failures: dict[str, int] = {}
    cancelled: dict[str, int] = {}
    durations: dict[str, list[float]] = {}
    rerun_lines = []
    for rerun in in_window(list(reruns)):
        name = rerun.get("workflowName") or "unknown"
        failed = sum(conclusion in FAILED for conclusion in rerun.get("attempts", ()))
        failures[name] = failures.get(name, 0) + failed
        rerun_lines.append({"workflow": name, "branch": rerun.get("headBranch"), "failed_attempts": failed})
    for run in in_window_runs:
        name = run.get("workflowName") or "unknown"
        if run.get("conclusion") in FAILED:
            failures[name] = failures.get(name, 0) + 1
        if run.get("conclusion") == "cancelled":
            cancelled[name] = cancelled.get(name, 0) + 1
        if (
            run.get("conclusion") == "success"
            and run.get("startedAt")
            and run.get("updatedAt")
        ):
            durations.setdefault(name, []).append(
                _minutes(run["startedAt"], run["updatedAt"])
            )
    on_main = [
        run
        for run in [*runs, *reruns]
        if run.get("event") == "push"
        and run.get("headBranch") == "main"
        and _within(run.get("createdAt"), since, until)
        and (run.get("conclusion") in FAILED or any(conclusion in FAILED for conclusion in run.get("attempts", ())))
    ]
    failed_on_main = {run.get("url") or (run.get("headSha"), run["createdAt"]):  # a run and its earlier attempts: one line
                      {"workflow": run.get("workflowName") or "unknown", "commit": run.get("headSha"), "url": run.get("url")}
                      for run in sorted(on_main, key=lambda run: run["createdAt"])}
    figures = {
        "rounds": len(rounds),
        "branches": len(branches_run),
        "rounds_beyond_the_first": len(rounds) - len(branches_run),
        "failures_by_workflow": dict(sorted(failures.items())),
        "cancelled_by_workflow": dict(sorted(cancelled.items())),
        "reruns": rerun_lines,
        "failed_on_main": list(failed_on_main.values()),
        "median_minutes_by_workflow": {
            name: _rounded(statistics.median(values))
            for name, values in sorted(durations.items())
        },
    }
    if relation is not None:
        figures["later_rounds"] = sort_later_rounds(in_window_runs, relation)
    return figures


def _open_at(item: dict, moment: datetime) -> bool:
    closed = item.get("closedAt")
    return parse_moment(item["createdAt"]) <= moment and (
        closed is None or parse_moment(closed) > moment
    )


def measure_open(items: list[dict], since: datetime, until: datetime) -> dict:
    """How many of `items` were open when the window started and when it ended."""
    return {
        "at_start": sum(_open_at(item, since) for item in items),
        "at_end": sum(_open_at(item, until) for item in items),
    }


def dependabot_pull_requests(pull_requests: list[dict]) -> list[dict]:
    return [
        pr
        for pr in pull_requests
        if (pr.get("author") or {}).get("login") in DEPENDABOT_LOGINS
    ]


def measure(
    pull_requests: list[dict],
    runs: list[dict],
    since: datetime,
    until: datetime,
    reruns: Sequence[dict] = (),
    relation: Callable[[str, str], str | None] | None = None,
) -> dict:
    """Every figure of one window."""
    return {
        "since": since.isoformat(),
        "until": until.isoformat(),
        "pull_requests": measure_pull_requests(pull_requests, since, until, runs),
        "ci": measure_ci(runs, pull_requests, since, until, reruns, relation),
    }


def measure_usage(
    log_lines: list[str], since: datetime, until: datetime, tools: list[str]
) -> dict:
    """What the usage log saw in the window: runs and failures by tool, and the tools it never saw.

    The log is local and written outside CI only: a tool that only CI runs is never
    seen, and a log that starts after `since` covers part of the window. A recipe that
    runs no script of its own logs `started` and nothing else: a run with no outcome,
    counted apart, never as a failure.
    """
    runs: dict[str, int] = {}
    failed: dict[str, int] = {}
    no_outcome: dict[str, int] = {}
    stamps = []
    for line in log_lines:
        parts = line.rstrip("\n").split("\t")
        if len(parts) != 4 or not _within(parts[0], since, until):
            continue
        stamp, tool, _, outcome = parts
        stamps.append(stamp)
        runs[tool] = runs.get(tool, 0) + 1
        if outcome == "started":
            no_outcome[tool] = no_outcome.get(tool, 0) + 1
        elif outcome != "ok":
            failed[tool] = failed.get(tool, 0) + 1
    return {
        "first_line": min(stamps) if stamps else None,
        "runs": dict(sorted(runs.items())),
        "failed": dict(sorted(failed.items())),
        "no_outcome": dict(sorted(no_outcome.items())),
        "never_run": sorted(set(tools) - set(runs)),
    }


def dangling_paths(texts: dict[str, str], exists, ignored=lambda path: False) -> dict[str, dict[str, list[str]]]:
    """The paths each document names that are not in the repository: `dead`, and apart
    those git ignores (`ignored`), such as build output, which are absent from a checkout
    without being stale pointers.

    Only a backticked token that starts at the repository root is read as a path; a
    pattern or a placeholder (`docs/spec/*.md`, `docs/spec/TRI-NNN.md`) is not one.
    """
    found: dict[str, dict[str, list[str]]] = {"dead": {}, "ignored": {}}
    for document, text in sorted(texts.items()):
        gone: dict[str, list[str]] = {"dead": [], "ignored": []}
        for token in re.findall(r"`([^`\n]+)`", text):
            path = token.split(":", 1)[0].rstrip(".,;")
            if not path.startswith(PATH_ROOTS) or re.search(r"[{}*…<>\s]|NNN|\.\.\.", path):
                continue
            if exists(path) or path in gone["dead"] or path in gone["ignored"]:
                continue
            gone["ignored" if ignored(path) else "dead"].append(path)
        for kind, paths in gone.items():
            if paths:
                found[kind][document] = paths
    return found


def git_ignores(path: str) -> bool:
    """Whether git ignores `path`. A folder's pattern (`__preview__/`) matches only the
    path with its trailing slash while the folder is absent (measured 2026-11-01), so a
    path without one is tried both ways."""
    tries = [path] if path.endswith("/") else [path, path + "/"]
    return any(
        subprocess.run(["git", "check-ignore", "-q", "--", attempt], cwd=ROOT, capture_output=True).returncode == 0
        for attempt in tries
    )


def compare_lengths(now: dict[str, int], before: dict[str, int]) -> dict[str, dict]:
    """Each guide with its length now and at the batch before; None where it did not exist."""
    return {
        path: {"lines": now.get(path), "was": before.get(path)}
        for path in sorted(set(now) | set(before))
    }


def _git(*args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], check=True, capture_output=True, text=True, cwd=ROOT
        )
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"flow-audit: git {' '.join(args[:2])} failed: {error.stderr.strip()}"
        ) from error
    return result.stdout


def guide_lengths(revision: str) -> dict[str, int]:
    """The line count of every guide as it stood at `revision`."""
    files = _git("ls-tree", "-r", "--name-only", revision).splitlines()
    return {
        path: len(_git("show", f"{revision}:{path}").splitlines())
        for path in files
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in GUIDES)
    }


def known_tools(root: Path = ROOT) -> list[str]:
    """Every tool the usage log can name: the project's scripts that log themselves — one
    that only CI runs does not — and the recipes that run none."""
    folder = root / "scripts"
    scripts = [
        path.name
        for path in (folder.iterdir() if folder.is_dir() else ())
        if path.suffix in (".py", ".sh", ".mjs")
        and path.name not in LOGGERS
        and re.search(r"usage_log\.start\(\)|usage-log\.sh", path.read_text(encoding="utf-8"))
    ]
    justfile = root / "justfile"
    recipes = (
        re.findall(r'_used "([^"]+)"', justfile.read_text(encoding="utf-8"))
        if justfile.exists()
        else []
    )
    return sorted({*scripts, *recipes})


def measure_repository(
    since: datetime, until: datetime, now: str, before: str
) -> dict:
    """What the repository itself says: tools used, dead paths in the documents, guide lengths."""
    log = ROOT / "logs" / "usage.log"
    log_lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    documents = [
        path
        for path in _git("ls-files", "*.md").splitlines()
        if not path.startswith(RECORDS) and (ROOT / path).is_file()
    ]
    texts = {path: (ROOT / path).read_text(encoding="utf-8") for path in documents}
    return {
        "usage": measure_usage(log_lines, since, until, known_tools()),
        "dangling_paths": dangling_paths(texts, lambda path: (ROOT / path).exists(), git_ignores),
        "guides": compare_lengths(guide_lengths(now), guide_lengths(before)),
    }


def _gh_json(*args: str) -> object:
    if not shutil.which("gh"):
        raise SystemExit("flow-audit: the GitHub command line (gh) is not installed")
    try:
        result = subprocess.run(
            ["gh", *args], check=True, capture_output=True, text=True, timeout=120
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise SystemExit(
            f"flow-audit: gh {' '.join(args[:2])} failed: {error}"
        ) from error
    return json.loads(result.stdout or "null")


def _gh_json_lines(*args: str) -> list[dict]:
    """One JSON object per line, as `gh api --paginate --jq` prints them page after page."""
    if not shutil.which("gh"):
        raise SystemExit("flow-audit: the GitHub command line (gh) is not installed")
    try:
        result = subprocess.run(
            ["gh", *args], check=True, capture_output=True, text=True, timeout=300
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"flow-audit: gh {' '.join(args[:2])} failed: {error}") from error
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


@functools.lru_cache(maxsize=None)
def compared(before: str, sha: str) -> str | None:
    """How GitHub relates commit `sha` to `before` (`ahead`, `diverged`, …),
    read once per pair; None when it cannot say (a commit no longer on GitHub)."""
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{{owner}}/{{repo}}/compare/{before}...{sha}", "--jq", ".status"],
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=ROOT,
        )
        return result.stdout.strip() or None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None




# The records the auditor reads, fetched here in a few calls so that it judges them
# instead of gathering them one pull request and one issue at a time.
AUTHOR = "author { __typename login } authorAssociation"
AUTHORED = f"{AUTHOR} createdAt body"
PULL_REQUEST_RECORD = f"""
  number title body mergedAt
  labels(first: 50) {{ nodes {{ name }} }}
  commits(first: 100) {{ totalCount nodes {{ commit {{ messageHeadline }} }} }}
  comments(first: 100) {{ totalCount nodes {{ {AUTHORED} }} }}
  reviews(first: 100) {{ totalCount nodes {{ {AUTHOR} state submittedAt body
    comments(first: 100) {{ nodes {{ path body }} }} }} }}
"""
ISSUE_RECORD = f"""
  number title state stateReason createdAt closedAt body {AUTHOR}
  labels(first: 20) {{ nodes {{ name }} }}
  comments(first: 100) {{ totalCount nodes {{ {AUTHORED} }} }}
"""
ISSUE_SEARCH = f"""
query($q: String!, $endCursor: String) {{
  search(query: $q, type: ISSUE, first: 50, after: $endCursor) {{
    pageInfo {{ hasNextPage endCursor }}
    nodes {{ ... on Issue {{ {ISSUE_RECORD} }} }}
  }}
}}
"""
# Pull requests read per GraphQL call, each under its own alias.
RECORD_BATCH = 20


def _read(node: dict) -> bool:
    """True for what the repository's workflow or an account tied to the repository wrote."""
    author = node.get("author") or {}
    workflow = author.get("__typename") == "Bot" and author.get("login") == "github-actions"
    return workflow or node.get("authorAssociation") in issue_py.TIED


def _left_out(*lists: list[dict]) -> list[str]:
    """The account of each comment and review the auditor is not given."""
    return [(node.get("author") or {}).get("login") or "a deleted account"
            for nodes in lists for node in nodes if not _read(node)]


def _authored(nodes: list[dict]) -> list[dict]:
    return [
        {
            "author": (node.get("author") or {}).get("login"),
            "at": node.get("createdAt") or node.get("submittedAt"),
            "body": node.get("body") or "",
        }
        for node in nodes if _read(node)
    ]


def _cut(connection: dict) -> bool:
    """A list GitHub gave only part of: the auditor fetches the rest itself."""
    return connection.get("totalCount", 0) > len(connection.get("nodes", []))


def shape_pull_request(node: dict) -> dict:
    """A pull request as the auditor reads it: its body, commits, comments and reviews."""
    reviews = node["reviews"]["nodes"]
    return {
        "number": node["number"],
        "title": node["title"],
        "mergedAt": node["mergedAt"],
        "body": node.get("body") or "",
        "labels": [label["name"] for label in node["labels"]["nodes"]],
        "commits": [c["commit"]["messageHeadline"] for c in node["commits"]["nodes"]],
        "comments": _authored(node["comments"]["nodes"]),
        "reviews": [
            {
                **_authored([review])[0],
                "state": review["state"],
                "comments": review["comments"]["nodes"],
            }
            for review in reviews if _read(review)
        ],
        "left_out": _left_out(node["comments"]["nodes"], reviews),
        "cut": [
            name for name in ("commits", "comments", "reviews") if _cut(node[name])
        ],
    }


def shape_issue(node: dict) -> dict:
    """An issue as the auditor reads it: its body, labels and thread."""
    return {
        "number": node["number"],
        "title": node["title"],
        "state": node["state"],
        "stateReason": node.get("stateReason"),
        "createdAt": node["createdAt"],
        "closedAt": node.get("closedAt"),
        "labels": [label["name"] for label in node["labels"]["nodes"]],
        "author_tied": _read(node),
        "body": node.get("body") or "",
        "comments": _authored(node["comments"]["nodes"]),
        "left_out": _left_out(node["comments"]["nodes"]),
        "cut": ["comments"] if _cut(node["comments"]) else [],
    }


def issues_in_window(issues: list[dict], since: datetime, until: datetime) -> list[dict]:
    """The issues filed, closed or discussed in the window, oldest first."""
    return sorted(
        (
            issue
            for issue in issues
            if _within(issue["createdAt"], since, until)
            or _within(issue["closedAt"], since, until)
            or any(_within(c["at"], since, until) for c in issue["comments"])
        ),
        key=lambda issue: issue["number"],
    )


def collect_pull_request_records(numbers: list[int]) -> list[dict]:
    shaped = []
    for at in range(0, len(numbers), RECORD_BATCH):
        aliases = " ".join(
            f"p{n}: pullRequest(number: {n}) {{ {PULL_REQUEST_RECORD} }}"
            for n in numbers[at : at + RECORD_BATCH]
        )
        query = (
            "query($owner: String!, $repo: String!) {"
            f" repository(owner: $owner, name: $repo) {{ {aliases} }} }}"
        )
        data = _gh_json(
            "api", "graphql", "-F", "owner={owner}", "-F", "repo={repo}", "-f", f"query={query}"
        )
        shaped += [shape_pull_request(node) for node in data["data"]["repository"].values()]
    return sorted(shaped, key=lambda pr: pr["number"])


def search_issues(terms: str) -> list[dict]:
    nodes = _gh_json_lines(
        "api", "graphql", "--paginate", "-f", f"query={ISSUE_SEARCH}",
        "-F", f"q=repo:{{owner}}/{{repo}} is:issue {terms}",
        "--jq", ".data.search.nodes[]",
    )
    return [shape_issue(node) for node in nodes]


def collect_records(pull_requests: list[dict], since: datetime, until: datetime) -> dict:
    """Step 2 of the skill, read in bulk: the window's merged pull requests and issues,
    the last two `batch-audit` issues (the audit before) and the open `flow` issues."""
    merged = [
        pr["number"]
        for pr in pull_requests
        if pr.get("mergedAt") and _within(pr["mergedAt"], since, until)
    ]
    window = search_issues(f"updated:>={since.isoformat().replace('+00:00', 'Z')}")
    audits = sorted(
        search_issues(f"label:{NOT_WORK}"), key=lambda i: i["createdAt"], reverse=True
    )
    pulls, issues = collect_pull_request_records(merged), issues_in_window(window, since, until)
    flow = search_issues("is:open label:flow")
    # Over every issue read, each once: one that only a left-out account discussed is in no list.
    read = {issue["number"]: issue for issue in (*window, *audits[:2], *flow)}
    left_out = [account for item in (*pulls, *read.values()) for account in item["left_out"]]
    return {
        "pull_requests": pulls,
        "issues": issues,
        "left_out": {"comments": len(left_out), "accounts": sorted(set(left_out))},
        "batch_audits": audits[:2],
        "open_flow": flow,
    }


# A reviewer lane's report on a pull request starts with this marker; a finding is graded in
# a newer comment by a line carrying (a), (b) or (c) and the finding's opening words. The
# shapes are those `app`'s reviewers and merge guard use; a project without them has no lane.
# A report with nothing to read is this label on the pull request, and no comment.
CLEAN_LABEL = "reviewed:"
# Claude Code's own review runs on the machine and leaves no report: its findings are the
# grade lines that name it, in the pull request's body or comments.
CODE_REVIEW = re.compile(r"(?<![\w/])/code-review\b")
LANE_REPORT = re.compile(r"^<!-- review:(?P<lane>[\w-]+) -->")
GRADE_LETTER = re.compile(r"\(([abc])\)")
SEVERE_MARK = re.compile("[🔴🟡]")
SEVERITY_SIGN = re.compile("[🔴🟡🔵ℹ]")
SEVERE_COUNT = re.compile(r"[🔴🟡]\s*\d+\s+(?:critical|warning)")
SECTION_LINE = re.compile(
    r"^\s*(?:\*\*)?\s*([🔴🟡🔵]|ℹ️?)\s*(?:critical|warnings?|suggestions?)\s*(?:\([^)]*\))?"
    r"\s*:?\s*(?:\*\*)?\s*:?\s*$",
    re.IGNORECASE,
)
OPENING = 40  # the opening characters of a finding its grade line quotes


def _spaced(text: str) -> str:
    return " ".join(text.split())


def severe_findings(report: str) -> list[str]:
    """The opening words of each 🔴 and 🟡 finding of a lane's report: an item under a
    heading that carries one, or a line whose first severity sign is one and that does not
    only count them. A 🔴 or 🟡 after a 🔵 or ℹ️ is prose."""
    severe, found = False, []
    for line in report.splitlines():
        if line.lstrip().startswith("#") or SECTION_LINE.match(line):
            severe = bool(SEVERE_MARK.search(line))
            continue
        marks = SEVERE_MARK.findall(line)
        if marks and len(SEVERE_COUNT.findall(line)) == len(marks):
            continue
        if marks and SEVERE_MARK.match(SEVERITY_SIGN.search(line).group()):
            after = _spaced(SEVERE_MARK.split(line, maxsplit=1)[1]).lstrip(":—- ")
            found.append((after or _spaced(line))[:OPENING])
        elif severe and line.startswith("- "):
            found.append(_spaced(line[2:])[:OPENING])
    return found


def own_lines(findings: list[tuple[str, str]], grades: list[tuple[str, str]]) -> list[str | None]:
    """The grade line each finding takes, None where none is left for it, as in `app`'s
    merge guard. A finding is its opening words and when its report was written; a grade
    line is when it was written and its words. A line answers one finding, and is newer
    than that finding's report. Of two findings of the same opening words, which takes
    which line is not told: across two lanes their letters may be exchanged. The longest
    words choose first, so a short finding does not take the line of a longer one that
    happens to hold its words."""
    left, taken = list(range(len(grades))), {}
    for index in sorted(range(len(findings)), key=lambda i: -len(findings[i][0])):
        words, since = findings[index]
        chosen = next((g for g in left if grades[g][0] > since and words in grades[g][1]), None)
        taken[index] = None if chosen is None else grades[chosen][1]
        if chosen is not None:
            left.remove(chosen)
    return [taken[index] for index in range(len(findings))]


def measure_lanes(pull_requests: list[dict]) -> dict:
    """Per reviewer lane, over the window's merged pull requests: the reviews it made, its
    🔴 and 🟡 findings, and how each was graded — (a) fixed, (b) folded, filed or dropped, (c)
    rejected — or `ungraded`. A review is a report or the `reviewed:<lane>` label. A lane's newest report on a pull request counts; its grades are
    the lines of the newer comments, one line for one finding (`own_lines`). `code_review` counts the
    graded lines that name `/code-review`. `cut` lists the
    pull requests whose comments GitHub gave in part, so their figures may be short."""
    lanes: dict[str, dict] = {}
    for pr in pull_requests:
        comments = sorted(pr.get("comments", []), key=lambda comment: comment.get("at") or "")
        newest: dict[str, dict] = {}
        for comment in comments:
            lane = LANE_REPORT.match(comment["body"])
            if lane:
                newest[lane["lane"]] = comment
        grades = [
            (comment.get("at") or "", _spaced(line))
            for comment in comments if not LANE_REPORT.match(comment["body"])
            for line in comment["body"].splitlines() if GRADE_LETTER.search(line)
        ]
        findings = [(lane, words, report.get("at") or "") for lane, report in newest.items()
                    for words in severe_findings(report["body"])]
        clean = {label.removeprefix(CLEAN_LABEL) for label in pr.get("labels", []) if label.startswith(CLEAN_LABEL)}
        for lane in {**newest, **dict.fromkeys(sorted(clean))}:
            lanes.setdefault(
                lane, {"reports": 0, "findings": 0, "a": 0, "b": 0, "c": 0, "ungraded": 0}
            )["reports"] += 1
        for (lane, _, _), line in zip(findings, own_lines([(words, since) for _, words, since in findings], grades)):
            lanes[lane]["findings"] += 1
            lanes[lane][GRADE_LETTER.search(line)[1] if line else "ungraded"] += 1
    local = {"a": 0, "b": 0, "c": 0}
    for pr in pull_requests:
        for text in [pr.get("body") or "", *(one["body"] for one in pr.get("comments", []) if not LANE_REPORT.match(one["body"]))]:
            for line in text.splitlines():
                if CODE_REVIEW.search(line) and (grade := GRADE_LETTER.search(line)):
                    local[grade[1]] += 1
    return {
        "by_lane": dict(sorted(lanes.items())),
        "code_review": local,
        "cut": [pr["number"] for pr in pull_requests if "comments" in pr.get("cut", [])],
    }


def project_settings(root: Path) -> tuple[str, int] | None:
    """The Project `/flow:plan-batch` reads (`plan-batch.owner`, `.number`); None unset.
    A file or a number that cannot be read stops this check alone (SystemExit)."""
    path = root / ".claude" / "daneel.json"
    try:
        own = json.loads(path.read_text(encoding="utf-8")).get("plan-batch", {}) if path.exists() else {}
        return (own["owner"], int(own["number"])) if own.get("owner") and own.get("number") else None
    except (ValueError, AttributeError) as error:
        raise SystemExit(f"flow-audit: the Project in {path} cannot be read: {error}") from error


def _or_unknown(read: Callable[[], object]) -> object:
    """What `read` returns, or `{"unknown": why}` when GitHub could not be read."""
    try:
        return read()
    except SystemExit as error:
        return {"unknown": str(error)}


def leftovers(
    pull_requests: list[dict],
    open_issues: Callable[[], set[int]],
    branches: Callable[[], list[str]],
    releases: Callable[[], list[dict]],
    items: Callable[[], list[dict]] | None,
    batch_tag: str | None,
    coder_mark: str,
) -> dict:
    """What a clean batch end leaves none of, each a list (empty is clean) or
    `{"unknown": why}`: open PRs but Dependabot's; remote branches but `main`, a Dependabot
    one and a `design/<n>` whose issue `n` is open (a proposal kept there); draft releases
    but the batch's; on the Project, items In progress or In review, closed issues not
    Done, merged pull requests not Done (those `pull_requests` shows merged), open issues
    with no `size:` label — the owner's Inbox tickets apart, not yet refined. `items` None is no Project set; it may raise SystemExit, as each reader may."""
    def kept(branch: str, still_open: set[int]) -> bool:
        design = re.fullmatch(r"design/(\d+)", branch)
        return (branch == "main" or branch.startswith("dependabot/")
                or bool(design and int(design[1]) in still_open))

    def project() -> dict:
        if items is None:
            return {"unknown": "no Project set (`plan-batch.owner`, `.number`)"}
        open_issues = still_open()
        kinds: dict[str, list[dict]] = {}
        for item in items():
            kinds.setdefault((item.get("content") or {}).get("type"), []).append(item)
        listed = kinds.get("Issue", [])
        number = lambda item: item["content"]["number"]
        merged = {pr["number"] for pr in pull_requests if pr.get("state") == "MERGED"}
        unsized = [item for item in listed if number(item) in open_issues
                   and not any(label.startswith("size:") for label in item.get("labels") or [])]
        owner_inbox = [item for item in unsized if item.get("status") in (None, "Inbox")
                       and coder_mark not in (item.get("labels") or [])]
        return {
            "in_flight": [number(i) for i in listed if i.get("status") in ("In progress", "In review")],
            "closed_not_done": [number(i) for i in listed
                                if number(i) not in open_issues and i.get("status") != "Done"],
            "merged_not_done": [number(i) for i in kinds.get("PullRequest", [])
                                if number(i) in merged and i.get("status") != "Done"],
            "unsized": [number(i) for i in unsized if i not in owner_inbox],
            "owner_inbox_unrefined": [number(i) for i in owner_inbox],
        }

    still_open = functools.lru_cache(maxsize=None)(open_issues)
    dependabot = dependabot_pull_requests(pull_requests)
    return {
        "pull_requests": [pr["number"] for pr in pull_requests if pr.get("state") == "OPEN"
                          and pr not in dependabot],
        "branches": _or_unknown(lambda: [b for b in branches() if not kept(b, still_open())]),
        "draft_releases": _or_unknown(lambda: [r["tagName"] for r in releases()
                                               if r.get("isDraft") and r.get("tagName") != batch_tag]),
        "project": _or_unknown(project),
    }


def board_items(owner: str, number: int) -> list[dict]:
    """Every item of the Project, however many, each with its status, its labels and its
    content's type and number. A Project that cannot be read stops this check alone."""
    try:
        return project_py.Project(owner, str(number)).items
    except project_py.Refused as refused:
        raise SystemExit(f"flow-audit: the Project cannot be read: {refused}") from refused


def parents_all_slices_closed(issues: list[dict]) -> list[int]:
    """The open issues that have slices, every one of them closed. A parent weighs
    nothing in the backlog, so nothing else shows it: it is closed, or what is left of it
    is written as a slice."""
    return sorted(issue["number"] for issue in issues
                  if not issue.get("closedAt") and issue.get("subIssues")
                  and all(slice_.get("closedAt") for slice_ in issue["subIssues"]))


def collect_leftovers(pull_requests: list[dict], batch_tag: str | None, issues: list[dict]) -> dict:
    """`leftovers`, read from GitHub now: every open issue, apart from the window's list.
    `issues` is the backlog's list, each issue with its slices."""
    def project_items() -> list[dict]:
        return board_items(*project_settings(ROOT))
    try:
        items = project_items if project_settings(ROOT) else None
    except SystemExit:
        items = project_items
    return {"parents_all_slices_closed": parents_all_slices_closed(issues)} | leftovers(
        pull_requests,
        lambda: {issue["number"] for issue in _gh_json(
            "issue", "list", "--state", "open", "--limit", "1000", "--json", "number") or []},
        lambda: [b["name"] for b in _gh_json_lines(
            "api", "--paginate", "repos/{owner}/{repo}/branches", "--jq", ".[]")],
        lambda: list(_gh_json("release", "list", "--limit", "100", "--json", "tagName,isDraft") or []),
        items, batch_tag, backlog.load_settings(ROOT)["coder_mark"],
    )


def collect_reruns(earliest: datetime) -> list[dict]:
    """The runs re-run since `earliest`, each with the conclusions of its earlier attempts.

    `gh run list` has no attempt field: GitHub's REST list gives `run_attempt`, in one
    paginated call narrowed to the window, and each earlier attempt is read on its own.
    """
    rerun = _gh_json_lines(
        "api", "-X", "GET", "repos/{owner}/{repo}/actions/runs", "--paginate",
        "-f", "per_page=100", "-f", f"created=>={earliest.date().isoformat()}",
        "--jq", ".workflow_runs[] | select(.run_attempt > 1)"
        " | {id, run_attempt, name, head_branch, head_sha, html_url, event, created_at}",
    )
    return [
        {
            "workflowName": run["name"],
            "headBranch": run["head_branch"],
            "headSha": run.get("head_sha"),
            "url": run.get("html_url"),
            "event": run["event"],
            "createdAt": run["created_at"],
            "attempts": [
                (_gh_json("api", f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/attempts/{attempt}") or {}).get("conclusion")
                for attempt in range(1, run["run_attempt"])
            ],
        }
        for run in rerun
    ]


BATCH_TAG_PREFIX = "batch/"


def batch_end_moment(tag: str) -> datetime:
    """When the batch end `tag` happened: the tag's date, a release's `v*` tag or a
    `batch/<date>` tag alike. A release is the agent's once it is tagged;
    publishing it is the owner's and no figure waits on it. A commit, the repository's
    first before its first batch end, is dated by its commit date.

    A tag that is not annotated stops the audit: git dates it by its commit, and GitHub
    dates the pull request that commit merges a moment later, outside the window."""
    kind, _, made = _git("for-each-ref", f"refs/tags/{tag}", "--format=%(objecttype) %(creatordate:iso-strict)").strip().partition(" ")
    if kind == "commit":
        raise SystemExit(
            f"flow-audit: the tag {tag} is not annotated: its date is its commit's, not the batch end's, so the batch's "
            "last pull request falls outside the window. Nothing is measured. The owner replaces it, here and on origin, "
            "by an annotated tag on the same commit, dated just after the batch's last merge (`GIT_COMMITTER_DATE`, "
            "`git tag -a -f`). The agent does not: that rewrites a pushed tag."
        )
    if not made:
        try:
            made = _git("log", "-1", "--format=%cI", f"{tag}^{{commit}}", "--").strip()
        except SystemExit:
            made = ""
    if not made:
        raise SystemExit(f"flow-audit: no tag or commit {tag} in this checkout (git fetch --tags)")
    return parse_moment(made)


def _comes_before(older: str, newer: str) -> bool:
    """Whether the commit of `older` is the commit of `newer` or one before it in its history."""
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", f"{older}^{{commit}}", f"{newer}^{{commit}}"],
        capture_output=True, text=True, cwd=ROOT, check=False,
    )
    if result.returncode not in (0, 1):
        raise SystemExit(f"flow-audit: git merge-base {older} {newer} failed: {result.stderr.strip()}")
    return result.returncode == 0


def ensure_ends_in_order(ends: list[tuple[str, datetime]]) -> None:
    """Stop the audit when two batch ends that follow each other, oldest first, are not in
    that order by date and by commit. A tag made again is dated when it was made again:
    its window would be empty, or end before it starts, and read as a batch where nothing
    was merged."""
    for (older, was), (newer, then) in zip(ends, ends[1:]):
        by_commit = _comes_before(older, newer)
        if was <= then and by_commit:
            continue
        raise SystemExit(
            f"flow-audit: the batch ends {older} and {newer} are not in the same order by date as by commit: {older} is dated "
            f"{was.isoformat()} and {newer} {then.isoformat()}, and the commit of {older} "
            f"{'comes before' if by_commit else 'does not come before'} the commit of {newer}. Nothing is measured. "
            "Give the ends in the order of their commits (`<start> [<end>] --previous <the end before>`). If they are, "
            "one of the two tags was made again and is dated when it was made again: the owner replaces it, here and on "
            "origin, by an annotated tag on the same commit, dated just after its batch's last merge (`GIT_COMMITTER_DATE`, "
            "`git tag -a -f`). The agent does not: that rewrites a pushed tag."
        )


def collect() -> tuple[list[dict], list[dict]]:
    """The repository's pull requests and workflow runs, as GitHub lists them."""
    pull_requests = _gh_json(
        "pr",
        "list",
        "--state",
        "all",
        "--limit",
        str(PULL_REQUEST_LIMIT),
        "--json",
        PULL_REQUEST_FIELDS,
    )
    runs = _gh_json("run", "list", "--limit", str(RUN_LIMIT), "--json", RUN_FIELDS)
    return list(pull_requests or []), list(runs or [])


def truncated(
    pull_requests: list[dict], runs: list[dict], issues: list[dict], earliest: datetime
) -> list[str]:
    """What GitHub's lists cut short: a list that came back full and whose oldest item
    is later than the earliest moment asked for does not cover the window."""
    cut = []
    for name, items, limit in (
        ("pull requests", pull_requests, PULL_REQUEST_LIMIT),
        ("workflow runs", runs, RUN_LIMIT),
        ("issues", issues, ISSUE_LIMIT),
    ):
        if (
            len(items) >= limit
            and min(parse_moment(i["createdAt"]) for i in items) > earliest
        ):
            cut.append(name)
    return cut


def emit(report: dict, pretty: bool, out: Path | None) -> None:
    """Print the document, or write it to `out`, making the folder `out` is in."""
    document = json.dumps(report, indent=2 if pretty else None) + "\n"
    if out is None:
        sys.stdout.write(document)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(document, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "since",
        help="the release (or `batch/<date>` tag) the window starts after; before the first"
        " batch end, the repository's first commit",
    )
    parser.add_argument(
        "until", nargs="?", help="the release (or `batch/<date>` tag) the window ends at (default: now)"
    )
    parser.add_argument(
        "--previous", help="the batch end before `since`, to print its window too"
    )
    parser.add_argument("--pretty", action="store_true", help="indented JSON")
    parser.add_argument(
        "--out", type=Path, help="write the document to this file, making its folder, in place of printing it"
    )
    args = parser.parse_args(argv)

    since = batch_end_moment(args.since)
    until = batch_end_moment(args.until) if args.until else datetime.now(timezone.utc)
    earliest = batch_end_moment(args.previous) if args.previous else since
    ensure_ends_in_order(
        ([(args.previous, earliest)] if args.previous else []) + [(args.since, since)] + ([(args.until, until)] if args.until else [])
    )
    pull_requests, runs = collect()
    issues = list(
        _gh_json(
            "issue", "list", "--state", "all", "--limit", str(ISSUE_LIMIT), "--json", ISSUE_FIELDS
        )
        or []
    )
    reruns = collect_reruns(earliest)
    report = {"current": measure(pull_requests, runs, since, until, reruns, compared)}
    report["current"]["open"] = {
        "issues": measure_open(issues, since, until),
        "dependabot_pull_requests": measure_open(
            dependabot_pull_requests(pull_requests), since, until
        ),
    }
    own = backlog.load_settings(ROOT)
    every_issue = backlog.collect_backlog()
    report["current"]["backlog"] = backlog.measure_backlog(
        every_issue, since, until, own["coder_mark"], tuple(own["waived"]),
        own["target"],
    )
    report["records"] = collect_records(pull_requests, since, until)
    report["lanes"] = measure_lanes(report["records"]["pull_requests"])
    report["leftovers"] = collect_leftovers(pull_requests, args.until, every_issue)
    report["repository"] = measure_repository(
        since, until, args.until or "HEAD", args.since
    )
    if args.previous:
        report["previous"] = measure(pull_requests, runs, earliest, since, reruns)
    windows = [(since, until)] + ([(earliest, since)] if args.previous else [])
    spent = session_tokens.measure(session_tokens.records_folder(ROOT), windows)
    for batch, tokens in zip(("current", "previous"), spent):
        report[batch]["tokens"] = tokens
    report["truncated"] = truncated(pull_requests, runs, issues, earliest)
    if report["truncated"]:
        print(
            f"flow-audit: the list of {' and '.join(report['truncated'])} does not reach"
            " back to the earliest batch end asked for; the oldest figures are incomplete",
            file=sys.stderr,
        )
    emit(report, args.pretty, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

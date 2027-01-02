#!/usr/bin/env python3
"""Wait for the checks of a pull request and say how they ended.

Use:  python3 watch-pr.py            the pull request of the current branch
      python3 watch-pr.py 178        that pull request
Exit: 0 every check green · 1 a check failed · 2 GitHub unreachable, or nothing to ask it
      3 timed out · 4 the pull request is not open · 5 the pull request never reached the
      local commit · 6 every failure is a reviewer lane the CI account's usage limit stopped
      (the reset time is printed when the session gave it)

It reads the check runs of the head commit, the newest run per name, as `merge.py` does,
and it is done only once every check named in `required-checks.json` (at the checkout's
root) has reported. For the pull request of the current branch, no check is read before
GitHub knows the local commit: right after a push it still answers with the commit
before, whose checks are green. A push moves the watch to the new head. A failed poll is
retried: five in a row end the watch. When a check has failed and the required ones
still missing do not appear over four polls, the watch ends as failed: a job that starts
others (the reviewer lanes) failed before starting them.

Every line printed is something to act on (a failure when it lands, a stuck check, the
verdict), so the script can run under a monitor without noise. A reviewer lane that
failed without a report is explained from its newest lane comment (`<!-- review:<lane> -->`,
headed `## reviewer-<lane> — no report` or `— did not run …`): the stated reason, what
the session said, when that is the usage limit, the reset time, and when its commands
were refused, that it is a fault of the setup and no lane to run again. Anyone can comment
on a public repository's pull request: a lane's comment is one the workflow's own login wrote.

When the checks end, green or red, each 🔵 of a lane's newest report is printed, `🔵
reviewer-<lane>: <its words>`: it stops no merge, and the agent answers it with the
other findings (`run-entry` Step 8). Each 🔴 and 🟡 that `merge.py` would refuse as not
graded is printed too, `TO GRADE reviewer-<lane>, quoting: <its opening words>`: the
words its grade must hold, as `merge.py` reads them. Neither changes the exit code.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location("merge", Path(__file__).resolve().parent / "merge.py")
merge = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(merge)

PASSING = ("success", "skipped", "neutral")
LANE = "reviewer-"
WORKFLOW_LOGIN = "github-actions[bot]"  # only the repository's own workflow token posts as this login
# The heading of a lane comment that reports no review: "no report", "did not run (usage limit)".
STOPPED = re.compile(r"^## reviewer-\S+ — (?P<note>(?:no report|did not run)[^\n]*)$", re.M)
# The reason the workflow stated, in either wording a lane comment uses.
REASON = re.compile(r"(?:On the second try|Why it stopped:) (?P<reason>.+?)\.\n", re.S)
# The session's last words: one `> ` on the first line only; several lines run to the end.
SAID = re.compile(r"\n\nSession said:\n\n(?P<said>>.*)", re.S)
# "You've hit your usage limit. Your limit resets 11:50am (UTC)." — the time, as the session gave it.
USAGE_LIMIT = re.compile(
    r"\b(?:usage|rate) limit\b.*?\bresets?\b(?: at)?\s+(?P<when>\d{1,2}(?::\d{2})?\s*(?:am|pm)?(?:\s*\(?UTC\)?)?)", re.I | re.S
)
SEVERITY = re.compile("[🔴🟡🔵ℹ]")
LANE_COMMENT = re.compile(r"^<!-- review:(?P<lane>[\w-]+) -->")
# A line that only counts (`🔴 0 critical, 🟡 1 warning(s), 🔵 2 suggestion(s) across 3 file(s).`).
COUNT = re.compile(r"🔵\s*\d+\s+suggestion")
# A section title written without `#`: a sign and a section word alone (`**🔵 Suggestions**`).
SECTION = re.compile(r"^[\s*]*(?:[🔴🟡🔵]|ℹ️?)\s*(?:critical|warnings?|suggestions?)\s*(?:\([^)]*\))?[\s:*]*$", re.I)
LIMITED = re.compile(r"\b(?:usage|rate|session|weekly) limit\b", re.I)


def root() -> Path:
    """The checkout the script runs in."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return Path.cwd()
    return Path(top)


ROOT = root()


class GitHubError(Exception):
    """GitHub could not be asked, or did not answer: worth another try."""


@dataclass(frozen=True)
class Run:
    id: int
    name: str
    status: str
    conclusion: str
    url: str
    completed_at: str

    @property
    def done(self) -> bool:
        return self.status == "completed"

    @property
    def stuck(self) -> bool:
        """GitHub recorded an end but still reports the run in progress."""
        return not self.done and bool(self.completed_at)


def parse_runs(lines: str) -> list[Run]:
    runs = []
    for line in lines.splitlines():
        if line.strip():
            raw = json.loads(line)
            runs.append(
                Run(int(raw["id"]), raw["name"], raw["status"], raw.get("conclusion") or "", raw.get("html_url") or "", raw.get("completed_at") or "")
            )
    return runs


def latest(runs: Iterable[Run]) -> list[Run]:
    """One run per name: a re-run has a higher id and replaces the earlier one."""
    newest: dict[str, Run] = {}
    for run in runs:
        if run.name not in newest or run.id > newest[run.name].id:
            newest[run.name] = run
    return list(newest.values())


def verdict(runs: list[Run], required: list[str]) -> tuple[str, list[str]]:
    """("running", what is awaited), ("failing", the failed checks) or ("green", [])."""
    names = {run.name for run in runs}
    waiting = [name for name in required if name not in names] + [run.name for run in runs if not run.done]
    if waiting:
        return "running", waiting
    failing = sorted(run.name for run in runs if run.conclusion not in PASSING)
    return ("failing", failing) if failing else ("green", [])


def _failure(run: Run) -> str:
    return f"{run.name}: {run.conclusion} — {run.url}"


SAID_LIMIT = 200


def _plain(text: str) -> str:
    """The text with its control characters dropped and capped: the session read an unreviewed diff,
    so its words are printed as data, never as escapes or a wall of text."""
    text = "".join(char for char in text if char.isprintable())
    return text if len(text) <= SAID_LIMIT else text[:SAID_LIMIT] + "…"


def no_report(comment: str) -> tuple[str, str, str] | None:
    """(the heading's note, the reason the workflow stated, what the session said) when a
    lane's comment reports that it wrote no review; None for a report."""
    heading = STOPPED.search(comment)
    if not heading:
        return None
    reason = REASON.search(comment)
    said = SAID.search(comment)
    words = " ".join(line.removeprefix(">").strip() for line in said.group("said").splitlines() if line.strip()) if said else ""
    note = heading.group("note").strip()
    return _plain(note), _plain(reason.group("reason") if reason else note), _plain(words)


def usage_limit_reset(said: str) -> str | None:
    """The reset time when the session's words say a usage limit stopped it, as they give it."""
    found = USAGE_LIMIT.search(said)
    return found.group("when").strip() if found else None


def suggestions(report: str) -> list[str]:
    """The 🔵 findings of a lane's report: each top-level item under a heading that carries
    🔵, and any other line whose first severity sign is one and that does not count them."""
    under, found = "", []  # the sign of the section the line is in
    for line in report.splitlines():
        first = SEVERITY.search(line)
        if line.lstrip().startswith("#") or SECTION.match(line):
            under = first.group() if first else ""
        elif under and line.startswith("- "):
            if under == "🔵":
                found.append(_plain(line[2:].strip()))
        elif first and first.group() == "🔵" and not COUNT.search(line):
            found.append(_plain(line.split("🔵", 1)[1].strip(" :—-*")))
    return found


def tell_suggestions(comments: list[str], out: Callable[[str], None]) -> None:
    """Print each 🔵 of each lane's newest comment, the pull request's comments oldest first."""
    newest = {}
    for body in comments:
        lane = LANE_COMMENT.match(body)
        if lane:
            newest[lane["lane"]] = body
    for lane, body in sorted(newest.items()):
        for words in suggestions(body):
            out(f"🔵 {LANE}{lane}: {words}")


def tell_ungraded(comments: list[dict], out: Callable[[str], None]) -> None:
    """Print each 🔴 and 🟡 `merge.py` would refuse, with the words its grade must quote.
    The accounts' permissions are asked only when a lane's report holds such a finding, whoever wrote it."""
    if any(merge.LANE_COMMENT.match(comment["body"]) and merge.severe_findings(comment["body"]) for comment in comments):
        for lane, words in merge.ungraded_findings(merge.with_permissions(comments)):
            out(f"TO GRADE {LANE}{lane}, quoting: {_plain(words)}")


def explain(failed: list[Run], comment_of: Callable[[str], str | None], out: Callable[[str], None]) -> int:
    """Say why each failed reviewer lane wrote no report.

    6 when every failure is a lane the usage limit stopped (nothing to fix, re-run after the reset);
    1 as soon as any check failed for another reason, that failure being the one to read first.
    """
    limited = 0
    for run in failed:
        if not run.name.startswith(LANE):
            continue
        comment = comment_of(run.name[len(LANE):])
        if comment is None:
            out(f"{run.name}: no lane comment to read")
            continue
        stopped = no_report(comment)
        if stopped is None:
            continue
        note, reason, said = stopped
        out(f"{run.name}: {note} — {reason}; session said: {said or '(nothing)'}")
        when = usage_limit_reset(said)
        if when:
            out(f"USAGE LIMIT: {run.name} resets {when} — re-run that job then, nothing to fix")
            limited += 1
        elif LIMITED.search(note):
            out(f"USAGE LIMIT: {run.name} — re-run that job once the limit has reset, nothing to fix")
            limited += 1
        elif "commands refused" in note:
            out(f"SETUP FAULT: {run.name} — its commands were refused: not a finding, and running it again changes nothing; say so to the owner")
    return 6 if limited and limited == len(failed) else 1


def watch(
    read_head: Callable[[], str],
    read_runs: Callable[[str], list[Run]],
    required: list[str],
    out: Callable[[str], None],
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    interval: float = 30,
    timeout: float = 1800,
    max_errors: int = 5,
    patience: int = 4,
    expected: str = "",
    push_patience: int = 10,
    report_failed: Callable[[list[Run]], None] | None = None,
) -> int:
    """`expected` is the local commit of the watched branch, or "" to watch whatever the head is.

    `report_failed` is handed the failed runs when the watch ends with 1, so the caller can explain them.
    """
    deadline = clock() + timeout
    head, errors, stalled, waiting = "", 0, 0, ["the first answer"]
    told: set[tuple[str, str]] = set()
    behind = 0
    while True:
        try:
            sha = read_head()
            # Checks are read only once the pull request is on the pushed commit.
            lagging = bool(expected) and sha != expected and not head
            runs = [] if lagging else latest(read_runs(sha))
        except GitHubError as error:
            errors += 1
            out(f"poll error ({errors}/{max_errors}): {error}")
            if errors >= max_errors:
                out(f"GITHUB UNREACHABLE after {max_errors} tries")
                return 2
        else:
            errors = 0
            if lagging:
                behind += 1
                if behind == 1:
                    out(f"waiting for GitHub to know {expected[:7]}: the pull request is still on {sha[:7]}")
                if behind >= push_patience:
                    out(f"OUT OF STEP: the pull request is on {sha[:7]}, the local branch on {expected[:7]} — push or pull, then watch again")
                    return 5
                waiting = [f"the pushed commit {expected[:7]}"]
                sleep(interval)
                if clock() >= deadline:
                    out(f"TIMED OUT after {timeout:g} s, still waiting on: {', '.join(waiting)}")
                    return 3
                continue
            if sha != head:
                if head:
                    out(f"head moved to {sha[:7]}")
                head, told, stalled = sha, set(), 0
            for run in runs:
                kind = "stuck" if run.stuck else "failed" if run.done and run.conclusion not in PASSING else ""
                if kind and (run.name, kind) not in told:
                    told.add((run.name, kind))
                    out(_failure(run) if kind == "failed" else f"{run.name}: stuck in_progress with a completion time — {run.url}")
            state, names = verdict(runs, required)
            if state == "green":
                out(f"ALL CHECKS GREEN on {sha[:7]}")
                return 0
            failed = [run for run in sorted(runs, key=lambda r: r.name) if run.done and run.conclusion not in PASSING]
            # Everything that reported is done and something failed: what is still missing may never come.
            stalled = stalled + 1 if failed and all(run.done for run in runs) else 0
            if state == "failing" or stalled >= patience:
                never = f" (never reported: {', '.join(names)})" if state == "running" else ""
                out(f"FINISHED WITH FAILURES on {sha[:7]}{never}:")
                for run in failed:
                    out(f"  {_failure(run)}")
                if report_failed:
                    report_failed(failed)
                return 1
            waiting = names
        sleep(interval)
        if clock() >= deadline:
            out(f"TIMED OUT after {timeout:g} s on {head[:7] or 'no head'}, still waiting on: {', '.join(waiting)}")
            return 3


class NotOpen(Exception):
    """The pull request is merged or closed: nothing left to watch."""


class CannotWatch(Exception):
    """Trying again would change nothing: no `gh`, no pull request for the branch."""


def gh(*args: str) -> str:
    try:
        result = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60, cwd=ROOT)
    except FileNotFoundError as error:
        raise CannotWatch("gh is not installed") from error
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitHubError(str(error)) from error
    if result.returncode != 0:
        said = (result.stderr or result.stdout).strip()
        raise GitHubError(said.splitlines()[-1] if said else "gh failed")
    return result.stdout


def head_of(pull: str | None) -> str:
    """The head commit of the pull request (of the current branch when none is named)."""
    try:
        answer = gh("pr", "view", *([pull] if pull else []), "--json", "headRefOid,state")
    except GitHubError as error:
        if "no pull requests found" in str(error) or "Could not resolve to a PullRequest" in str(error):
            raise CannotWatch(str(error)) from error
        raise
    try:
        data = json.loads(answer)
        state, head = data["state"], data["headRefOid"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise GitHubError("gh pr view did not answer a pull request") from error
    if state != "OPEN":
        raise NotOpen(state)
    return head


def expected_head(pull_branch: str, local_branch: str, local_head: str) -> str:
    """The commit the watch waits for: the local one when the pull request is the current branch's."""
    return local_head if pull_branch == local_branch else ""


def local_commit(pull: str | None, say: Callable[[str], None]) -> str:
    """The local commit to wait for, or "" when the watched pull request is another branch's.

    When it cannot be read, the watch says so in one line and watches whatever head GitHub gives.
    """
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=ROOT).stdout.strip()

    try:
        branch = json.loads(gh("pr", "view", *([pull] if pull else []), "--json", "headRefName"))["headRefName"]
        return expected_head(branch, git("branch", "--show-current"), git("rev-parse", "HEAD"))
    except (GitHubError, CannotWatch, json.JSONDecodeError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        say(f"the local commit could not be read ({error}): watching whatever head GitHub gives")
        return ""


def comments_of(pull: str | None) -> list[dict] | None:
    """The pull request's comments, oldest first, or None when they cannot be read."""
    try:
        number = json.loads(gh("pr", "view", *([pull] if pull else []), "--json", "number"))["number"]
        lines = gh("api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "--paginate", "--jq", merge.COMMENT_FIELDS)
        return [json.loads(line) for line in lines.splitlines() if line.strip()]
    except (GitHubError, CannotWatch, json.JSONDecodeError, KeyError, TypeError):
        return None


def comment_of(comments: list[str], lane: str) -> str | None:
    """The newest of the workflow's comments for a reviewer lane, or None."""
    return next((body for body in reversed(comments) if body.startswith(f"<!-- review:{lane} -->")), None)


def runs_of(sha: str) -> list[Run]:
    answer = gh(
        "api", f"repos/{{owner}}/{{repo}}/commits/{sha}/check-runs?filter=latest", "--paginate",
        "--jq", ".check_runs[] | {id, name, status, conclusion, html_url, completed_at}",
    )
    try:
        return parse_runs(answer)
    except (json.JSONDecodeError, KeyError) as error:
        raise GitHubError("the check runs could not be read") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pull", nargs="?", help="pull request number (default: the current branch's)")
    parser.add_argument("--interval", type=float, default=30, help="seconds between two polls (default 30)")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds before giving up (default 1800)")
    args = parser.parse_args(argv)

    def say(line: str) -> None:
        print(line, flush=True)

    try:
        required = json.loads((ROOT / "required-checks.json").read_text(encoding="utf-8"))["checks"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        say("CANNOT WATCH: required-checks.json cannot be read")
        return 2
    if not isinstance(required, list) or not required or not all(isinstance(c, str) and c for c in required):
        say('CANNOT WATCH: required-checks.json: "checks" must be a non-empty list of check names')
        return 2

    failed: list[Run] = []
    try:
        code = watch(
            lambda: head_of(args.pull), runs_of, required, say, time.sleep, time.monotonic, args.interval, args.timeout,
            expected=local_commit(args.pull, say), report_failed=failed.extend,
        )
        if code not in (0, 1):
            return code
        everyone = comments_of(args.pull)
        if everyone is None:
            say("the pull request's comments could not be read: read each lane's report yourself, its 🔵 included")
        comments = [comment["body"] for comment in everyone or [] if comment["login"] == WORKFLOW_LOGIN]
        tell_ungraded(everyone or [], say)
        tell_suggestions(comments, say)
        return explain(failed, lambda lane: comment_of(comments, lane), say) if code == 1 else code
    except NotOpen as state:
        say(f"PULL REQUEST {state}: nothing to watch")
        return 4
    except CannotWatch as reason:
        say(f"CANNOT WATCH: {reason}")
        return 2


if __name__ == "__main__":
    sys.exit(main())

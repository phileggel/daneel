#!/usr/bin/env python3
"""Leaves a lane's report on its pull request, and says whether the lane's check passes.

A lane's CI session writes its report under `.review/` (protocol.md § The report). After
the session, the project's workflow, or this plugin's review action, runs this from the
project's checkout:

Use:  python3 review-report.py <pull request number> <lane> <run url> [<session log> [<copy>]]
        <run url>      the workflow run, linked from the comment
        <session log>  the session's execution log, read to say why a lane wrote no report
        <copy>         where a copy of that log is written, scrubbed, for the workflow to keep
Exit: 0 the report is posted and holds no critical; or it holds nothing to read, and the
        label `reviewed:<lane>` is set in place of a comment
      1 the report is posted and holds a critical; or the lane wrote no report, and a
        comment says so (`no report`, `did not run (usage limit)`, or `did not run
        (commands refused)` when the session's log counts permission denials)
      2 a usage error, or the comment could not be posted

GitHub notifies the author of each comment, so a report with no 🔴, 🟡 or 🔵, and no older
fault (ℹ️) listed, posts none: the label is the record `lane-reviewed.py` reads, and the
report is printed in the job's log, scrubbed too. Where the
label cannot be set, the report is posted as a comment.

The comment begins with `<!-- review:<lane> -->`, as `lane-reviewed.py` and `merge.py` read
it, and is a new comment each time: the grades that follow a report are read against it.

A session reads a diff nobody reviewed yet, which could steer it into writing a token:
what leaves the runner (the comment, the job's log, the session log's copy) is scrubbed of the shapes of a
token, and of the exact value of every environment variable named `SCRUB_…`.

The report's criticals: the first `N critical` it counts. A report that counts none is
clean when it holds no finding line that begins with 🔴 and at least one of the signs a
report is written with (✅, 🟡, 🔵), or is the protocol's `review skipped` reply. Any other
report cannot be read, and fails the check as a missing report does.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CLEAN, CRITICAL, UNPOSTED = 0, 1, 2
LIMIT = 60000  # GitHub caps a comment at 65 536 characters: the head of a long report is kept
SAID = 1500  # the end of the session's last message, quoted when there is no report
SHAPES = (
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}"), "[redacted-token]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "[redacted-token]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[redacted-token]"),
    (re.compile(r"\b(ANTHROPIC_API_KEY|CLAUDE_CODE_OAUTH_TOKEN|GITHUB_TOKEN|GH_TOKEN)=[^\s\"]+"), r"\1=[redacted]"),
)
COUNT = re.compile(r"(\d+) critical")
FINDING = re.compile(r"^(#+ +|- +)?🔴", re.MULTILINE)
SIGNS = re.compile("[🔴🟡🔵ℹ]")
ZERO = re.compile(r"[🔴🟡🔵] 0 ")
SKIPPED = re.compile(r"^ℹ️ No .+ files modified — review skipped\.", re.MULTILINE)
USAGE_LIMIT = re.compile(r"hit your (session|usage|weekly) limit|usage limit reached", re.IGNORECASE)


def scrubbed(text: str) -> str:
    for name, value in os.environ.items():
        if name.startswith("SCRUB_") and value:
            text = text.replace(value, "[redacted-token]")
    for shape, mask in SHAPES:
        text = shape.sub(mask, text)
    return text


def criticals(report: str) -> int:
    """How many criticals the report holds; 1 for a report that cannot be read."""
    counted = COUNT.search(report)
    if counted:
        return int(counted[1])
    if FINDING.search(report):
        return 1
    if re.search("✅|🟡|🔵", report) or SKIPPED.search(report):
        return 0
    return 1


def nothing_to_read(report: str) -> bool:
    """A readable report with no finding and no older fault listed."""
    return criticals(report) == 0 and not SIGNS.search(ZERO.sub("", SKIPPED.sub("", report)))


def newest_report(lane: str) -> Path | None:
    reports = sorted(Path(".review").glob(f"reviewer-{lane}-*.md"), key=lambda file: (file.stat().st_mtime, file.name))
    return reports[-1] if reports else None


def result_of(log: str) -> dict:
    """The session's result event, from its execution log; empty when there is none."""
    try:
        events = json.loads(log)
    except json.JSONDecodeError:
        return {}
    events = events if isinstance(events, list) else [events]
    results = [event for event in events if isinstance(event, dict) and event.get("type") == "result"]
    return results[-1] if results else {}


def refused(result: dict) -> int:
    """How many of the session's commands were refused, as its result event counts them."""
    listed = result.get("permission_denials")
    count = result.get("permission_denials_count")
    return len(listed) if isinstance(listed, list) and listed else count if isinstance(count, int) else 0


def no_report(lane: str, url: str, log: str) -> str:
    """The comment of a lane that wrote no report: why it stopped, and what it said last."""
    result = result_of(log)
    said = str(result.get("result") or "")[-SAID:].strip()
    if result:
        stopped = f"the session ended as `{result.get('subtype', 'unknown')}` after {result.get('num_turns', '?')} turn(s)"
    else:
        stopped = "the session's log could not be read"
    if USAGE_LIMIT.search(said):
        heading = "did not run (usage limit)"
        advice = ("The reviewer's session was stopped by the usage limit before it read anything. "
                  "Run the failed jobs again once the limit has reset.")
    elif refused(result):
        heading = "did not run (commands refused)"
        advice = (f"The session's commands were refused {refused(result)} time(s), so it wrote no report. This is a fault of the "
                  "setup, not a finding: running the lane again changes nothing. On a pull request a bot opened, the Claude "
                  "action denies every command that starts with a shell or an interpreter, whatever the workflow grants.")
    else:
        heading = "no report"
        advice = "The reviewer wrote no report; the check fails until it does."
    quoted = "\n".join("> " + line for line in (said or "(no final message)").splitlines())
    return (f"<!-- review:{lane} -->\n## reviewer-{lane} — {heading}\n\n{advice} ([run]({url}))\n\n"
            f"Why it stopped: {stopped}.\n\nThe session said:\n\n{quoted}\n")


def label(number: str, lane: str) -> bool:
    """Record a clean review as a label: lanes that end together each add their own."""
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}/labels", "-f", f"labels[]=reviewed:{lane}"],
            capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"review-report: the label `reviewed:{lane}` could not be set: {error}", file=sys.stderr)
        return False
    if result.returncode != 0:
        print(f"review-report: the label `reviewed:{lane}` could not be set: {(result.stderr or result.stdout).strip()}", file=sys.stderr)
    return result.returncode == 0


def post(number: str, body: str) -> bool:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "comment.md"
        file.write_text(body, encoding="utf-8")
        try:
            result = subprocess.run(["gh", "pr", "comment", number, "--body-file", str(file)],
                                    capture_output=True, text=True, check=False, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"review-report: the comment could not be posted: {error}", file=sys.stderr)
            return False
    if result.returncode != 0:
        print(f"review-report: the comment could not be posted: {(result.stderr or result.stdout).strip()}", file=sys.stderr)
    return result.returncode == 0


def main(argv: list[str]) -> int:
    if not 3 <= len(argv) <= 5 or not argv[0].isdigit():
        print("usage: review-report.py <pull request number> <lane> <run url> [<session log> [<copy>]]", file=sys.stderr)
        return UNPOSTED
    number, lane, url = argv[:3]
    log = ""
    if len(argv) > 3 and Path(argv[3]).is_file():
        log = scrubbed(Path(argv[3]).read_text(encoding="utf-8", errors="replace"))
        if len(argv) > 4:
            Path(argv[4]).write_text(log, encoding="utf-8")
    report = newest_report(lane)
    if report is None:
        found = 1
        body = scrubbed(no_report(lane, url, log))
        print(f"reviewer-{lane}: " + ("commands refused, no report" if "(commands refused)" in body.splitlines()[1] else "no report"))
    else:
        text = scrubbed(report.read_text(encoding="utf-8", errors="replace"))
        found = criticals(text)
        if nothing_to_read(text) and label(number, lane):
            print(f"reviewer-{lane}: nothing found, label `reviewed:{lane}` set. The report:")
            for written in text.splitlines():
                # The runner obeys `::` at a line's start, and its older `##[` anywhere in one.
                print("  | " + written.replace("##[", "## ["))
            return CLEAN
        body = f"<!-- review:{lane} -->\n{text[:LIMIT].rstrip()}\n\n[run]({url})\n"
    if not post(number, body):
        return UNPOSTED
    if found:
        print(f"reviewer-{lane}: {found} critical finding(s), or a report that cannot be read: see the comment on PR #{number}")
        return CRITICAL
    print(f"reviewer-{lane}: no critical")
    return CLEAN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

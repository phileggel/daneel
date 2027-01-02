#!/usr/bin/env python3
"""The `review` check of a daneel pull request.

  review.py prepare <tree> <output>   writes what the reviewer reads, from the pull request,
                                      the issues it closes and the diff in <tree>
  review.py gate <claude-json> <comment>   writes the pull request comment and decides
  review.py local <title> <body-file>      runs the same review on this machine, before the
                                           push, and prints the comment; posts nothing

`gate` exits 0 when the goal is achieved, the change is tested where it can be and no finding
is critical; 1 when one of those fails; 2 when the reviewer gave no usable verdict, which
refuses the merge too.

`local` exits as `gate` does. It judges what is committed against `origin/main`, whose
prompt, model and tools it uses as the workflow does, in a temporary copy; work not
committed is refused (2).

`prepare` reads PR_NUMBER, BASE_SHA, HEAD_SHA and GITHUB_REPOSITORY. Nothing here runs the
branch's code.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

PASSED, REFUSED, NO_VERDICT = 0, 1, 2
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", re.IGNORECASE)
SEVERITIES = (("critical", "🔴 Critical"), ("warning", "🟡 Warning"), ("info", "🔵 Info"))
GOALS = {"achieved", "partial", "not_achieved", "not_stated"}
TESTS = {"proven", "not_testable", "missing"}
COMMENT_LIMIT = 60000
REASON_LIMIT = 300


def closing_issues(body: str | None) -> list[int]:
    """The issues a pull request's body closes, in order, each once."""
    return list(dict.fromkeys(int(number) for number in CLOSING.findall(body or "")))


def read_verdict(output: str) -> dict | None:
    """The verdict in `claude -p --output-format json`'s output, or None when it holds none
    that can be trusted: a failed run, or a verdict of the wrong shape."""
    try:
        result = json.loads(output)
    except ValueError:
        return None
    if not isinstance(result, dict) or result.get("is_error"):
        return None
    verdict = result.get("structured_output")
    try:
        known = (
            verdict["goal"]["status"] in GOALS
            and verdict["tests"]["status"] in TESTS
            and all(finding["severity"] in dict(SEVERITIES) for finding in verdict["findings"])
        )
    except (KeyError, TypeError):
        return None
    return verdict if known else None


def no_verdict_reason(output: str) -> str:
    """What the run's log says when there is no verdict: Claude's own error, as its output
    goes to a file nobody sees."""
    if not output:
        return "the reviewer wrote nothing"
    try:
        result = json.loads(output)
    except ValueError:
        return f"not JSON: {output[:REASON_LIMIT]}"
    if not isinstance(result, dict):
        return "not a JSON object"
    if result.get("is_error"):
        return f"{result.get('api_error_status')}: {str(result.get('result'))[:REASON_LIMIT]}"
    return "the verdict is missing or has the wrong shape"


def refusals(verdict: dict) -> list[str]:
    """Why this verdict refuses the merge. Warnings and info never do."""
    reasons = []
    if verdict["goal"]["status"] != "achieved":
        reasons.append(f"goal: {verdict['goal']['status']}")
    if verdict["tests"]["status"] == "missing":
        reasons.append("tests: missing")
    critical = sum(finding["severity"] == "critical" for finding in verdict["findings"])
    if critical:
        reasons.append(f"{critical} critical")
    return reasons


def render(verdict: dict | None) -> str:
    """The pull request comment."""
    if verdict is None:
        return "## review — ❌ no verdict\n\nThe reviewer gave no usable verdict, so this refuses the merge. See the run's log.\n"
    reasons = refusals(verdict)
    headline = f"❌ refused ({', '.join(reasons)})" if reasons else "✅ passed"
    lines = [
        f"## review — {headline}",
        "",
        f"**Goal — {verdict['goal']['status']}.** {verdict['goal']['stated']}",
        "",
        verdict["goal"]["evidence"],
        "",
        f"**Tests — {verdict['tests']['status']}.** {verdict['tests']['evidence']}",
    ]
    for severity, title in SEVERITIES:
        found = [finding for finding in verdict["findings"] if finding["severity"] == severity]
        if found:
            lines += ["", f"### {title}"]
            lines += [f"- `{f['file']}:{f['line']}` {f['claim']} → {f['fix']}" for f in found]
    return "\n".join(lines)[:COMMENT_LIMIT] + "\n"


def gh_json(path: str) -> dict:
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout)


def neutralise(tree: Path) -> None:
    """The branch's tree is read, so nothing in it may be loaded as instructions or settings."""
    for found in list(tree.rglob("CLAUDE.md")):
        found.rename(found.with_name("CLAUDE.md.branch"))
    for found in list(tree.rglob(".claude")):
        if found.is_dir():
            subprocess.run(["rm", "-rf", str(found)], check=True)


def prepare(tree: Path, output: Path) -> int:
    repo, number = os.environ["GITHUB_REPOSITORY"], os.environ["PR_NUMBER"]
    base, head = os.environ["BASE_SHA"], os.environ["HEAD_SHA"]
    pull = gh_json(f"repos/{repo}/pulls/{number}")
    write_context(f"Pull request #{number}: {pull['title']}", pull.get("body"), repo, tree, base, head, output)
    neutralise(tree)
    return 0


def write_context(title: str, body: str | None, repo: str, tree: Path, base: str, head: str, output: Path) -> None:
    """What the reviewer reads."""
    diff = subprocess.run(
        ["git", "-C", str(tree), "diff", f"{base}...{head}"], check=True, capture_output=True, text=True
    ).stdout
    parts = [f"# {title}", "", body or "(no body)"]
    for issue_number in closing_issues(body):
        issue = gh_json(f"repos/{repo}/issues/{issue_number}")
        parts += ["", f"# Closed issue #{issue_number}: {issue['title']}", "", issue.get("body") or "(no body)"]
    parts += ["", "# Diff", "", "```diff", diff, "```"]
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")


def gate(claude_json: Path, comment: Path) -> int:
    output = claude_json.read_text(encoding="utf-8") if claude_json.exists() else ""
    verdict = read_verdict(output)
    comment.write_text(render(verdict), encoding="utf-8")
    if verdict is None:
        print(f"No verdict: {no_verdict_reason(output)}", file=sys.stderr)
        return NO_VERDICT
    return REFUSED if refusals(verdict) else PASSED


def reviewer_command(main: Path) -> list[str]:
    """The workflow's own call of the reviewer, with the `claude` of this machine."""
    workflow = (main / ".github/workflows/review.yml").read_text(encoding="utf-8")
    call = re.search(r"npx --yes @anthropic-ai/claude-code@\S+ (.*?)\s+< ", workflow, re.DOTALL)
    if not call:
        raise ValueError("review.yml calls the reviewer in a way `local` cannot read")
    words = ["claude", *shlex.split(call[1])]
    return [(main / held[1]).read_text(encoding="utf-8").rstrip("\n") if (held := re.fullmatch(r"\$\(cat (\S+)\)", word)) else word for word in words]


def local(title: str, body_file: Path) -> int:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()

    body = body_file.read_text(encoding="utf-8")
    if git("status", "--porcelain"):
        print("Work is not committed: the review judges commits alone.", file=sys.stderr)
        return NO_VERDICT
    git("fetch", "--quiet", "origin", "main")
    top, base, head = git("rev-parse", "--show-toplevel"), git("rev-parse", "origin/main"), git("rev-parse", "HEAD")
    with tempfile.TemporaryDirectory() as folder:
        # As in the workflow: `main` where the reviewer runs, the branch in `pr`.
        main_tree, context, answer, comment = Path(folder) / "main", Path(folder) / "context.md", Path(folder) / "claude.json", Path(folder) / "comment.md"
        for tree, commit in ((main_tree, base), (main_tree / "pr", head)):
            git("clone", "--quiet", "--no-checkout", top, str(tree))
            git("-C", str(tree), "checkout", "--quiet", "--detach", commit)
        write_context(f"Pull request: {title}", body, "{owner}/{repo}", main_tree / "pr", base, head, context)
        neutralise(main_tree / "pr")
        with context.open(encoding="utf-8") as asked, answer.open("w", encoding="utf-8") as said:
            subprocess.run(reviewer_command(main_tree), cwd=main_tree, stdin=asked, stdout=said, check=False)
        code = gate(answer, comment)
        print(comment.read_text(encoding="utf-8"), end="")
    return code


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "prepare":
        return prepare(Path(argv[1]), Path(argv[2]))
    if len(argv) == 3 and argv[0] == "gate":
        return gate(Path(argv[1]), Path(argv[2]))
    if len(argv) == 3 and argv[0] == "local":
        try:
            return local(argv[1], Path(argv[2]))
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"No review: {getattr(error, 'stderr', None) or error}", file=sys.stderr)
            return NO_VERDICT
    print(__doc__, file=sys.stderr)
    return NO_VERDICT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

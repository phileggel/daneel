#!/usr/bin/env python3
"""Rebase the current feature branch onto the target, land it once CI is green, clean up.

Use:  python3 merge.py [-t TARGET]      run from the feature branch, in the checkout
Exit: 0 landed · 1 refused or failed (the reason and the way back are printed)

The merge guard: the branch must be the head of an open pull request whose every check
run is green, and every check named in `required-checks.json` (at the checkout's root)
must be among them. Every 🔴 and 🟡 of each reviewer lane's newest comment (headed
`<!-- review:<lane> -->`), an item under a 🔴 or 🟡 heading or any line whose first severity
sign is one, must be graded in a newer comment: a line of its own with (a), (b) or (c) and
the finding's opening words, the 40 characters a refusal prints. A report or a grade counts only from the repository's
own workflow (`github-actions[bot]`) or an account whose permission on the repository is
`admin` or `write`, asked of GitHub once per account; any other account's comment is ignored,
and so is one whose permission GitHub did not give. A rule or an ADR waits for the
owner's yes (loop § 2): when the branch creates or removes a rule of a rules document,
adds a line to what is not a finding, or adds or removes an ADR (`proposal-view.py rules --since
<target> --keys` lists each one's key), the pull request's body holds, for each key, a
line with that key, the word `validated` and the `#NNN` of the issue or pull request
whose comment records the yes; a line that denies (`not validated yet`) does not count.
While the target is red, only the pull request that closes the issue citing the failed
run lands (`main-state.py` says what red is). When the rebase moved the tested tree (the target advanced), the
rebased branch is pushed and the merge stops until CI has run on it, unless the rebase
changed record files only (`record_paths`) or nothing at all.

One entry lands as one commit: a fix pushed after the first push is a `fixup!` commit
(`git commit --fixup <sha>`), and the rebase folds it into the commit it names. Folding
rewrites commits and leaves the tree as CI tested it, so the checks stand. A branch of
several commits (a file split in a commit of its own, then the change) keeps them: once
its fixups are folded, GitHub cannot squash it into one, so the folded branch is pushed,
the merge stops until CI has run on it, and the next run lands its commits as they are.
`push.py` folds such a branch at each push, so this is met only where a `fixup!` reached
the remote unfolded.

GitHub merges the pull request's tested head; nothing here pushes the target. Squashed
under the folded commit's message when the branch carried `fixup!` commits (with its
author's address, left out for a bot's commit, which GitHub refuses), rebased
otherwise: the target has a ruleset that accepts only a commit whose checks passed, and
the repository allows rebase and squash merges. The only push is of the task's own
branch, with lease, once its fixups are folded or it is rebased (the method's exception
to never force-pushing, which `push.py` shares). A rebase that conflicts is aborted and left to the
agent, who resolves it and re-runs: origin then still holds the commits as they were, which
the local branch once pointed at, so the push replaces them. A commit origin holds that
the local branch never held refuses the merge.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

if os.environ.get("NO_COLOR"):
    RED = GREEN = BLUE = NC = ""
else:
    RED = "\033[0;31m"
    GREEN = "\033[0;32m"
    BLUE = "\033[0;34m"
    NC = "\033[0m"

HERE = Path(__file__).resolve().parent
VIEW = HERE.parents[2] / "proposal-view" / "proposal-view.py"
RERUN = f"python3 {HERE / 'merge.py'}"
STATE = HERE.parents[2] / "scripts" / "main-state.py"
WATCH = f"python3 {HERE / 'watch-pr.py'}"

# What a project may set in `.claude/daneel.json` under `run-entry`, with its default.
SETTINGS = {
    # Record files: a move of the target made only of them cannot change what the checks
    # proved, since none is read against the code. An entry ending in `/` is a folder
    # (its `.md` files), any other one a file.
    "record_paths": ["docs/adr/"],
}
# Keys of `run-entry` the skill reads, not this script: known, so not refused.
SKILL_SETTINGS = {"recipes"}


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=check)


def fail(msg: str, *recovery_lines: str) -> NoReturn:
    print(f"{RED}❌ {msg}{NC}", file=sys.stderr)
    for line in recovery_lines:
        print(f"{BLUE}   {line}{NC}", file=sys.stderr)
    sys.exit(1)


def root() -> Path:
    return Path(git("rev-parse", "--show-toplevel").stdout.strip())


def settings(top: Path) -> dict:
    """The defaults, overridden key by key by the project's `.claude/daneel.json`."""
    path = top / ".claude" / "daneel.json"
    try:
        own = json.loads(path.read_text(encoding="utf-8")).get("run-entry", {}) if path.exists() else {}
    except (OSError, ValueError) as exc:
        fail(f"Could not read {path}: {exc}")
    unknown = set(own) - set(SETTINGS) - SKILL_SETTINGS
    if unknown:
        fail(f"Unknown run-entry settings in {path}: {', '.join(sorted(unknown))}")
    return {**SETTINGS, **{key: own[key] for key in SETTINGS if key in own}}


def _git_dir() -> Path:
    return Path(git("rev-parse", "--git-dir").stdout.strip())


def _rebase_in_progress() -> bool:
    """True if a rebase was started but not yet finished or aborted."""
    gdir = _git_dir()
    return (gdir / "rebase-merge").is_dir() or (gdir / "rebase-apply").is_dir()


def gh(*args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(["gh", *args], capture_output=True, text=True, check=False, timeout=60)
    except FileNotFoundError:
        fail("gh is not installed — the merge guard cannot read the checks.")
    except subprocess.TimeoutExpired:
        fail(f"gh {args[0]} {args[1]} did not answer within 60 s — is GitHub reachable?")


PASSING = {"success", "skipped", "neutral"}


def _required_checks() -> list[str]:
    path = root() / "required-checks.json"
    try:
        checks = json.loads(path.read_text(encoding="utf-8"))["checks"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fail(f"Could not read {path.name}: {exc}")
    if not isinstance(checks, list) or not checks or not all(isinstance(c, str) and c for c in checks):
        fail(f'{path.name}: "checks" must be a non-empty list of check names')
    return checks


def _open_pull_request(branch: str, target: str) -> tuple[int, str]:
    """Number and head sha of the open pull request from `branch` into `target`."""
    result = gh(
        "pr", "list", "--head", branch, "--base", target, "--state", "open",
        "--json", "number,headRefOid", "--limit", "1",
    )
    if result.returncode != 0:
        fail("Could not list pull requests.", (result.stderr or "").strip())
    prs = json.loads(result.stdout or "[]")
    if not prs:
        fail(
            f"No open pull request from {branch} into {target}.",
            "Every change goes through the harness — open one and let it run:",
            f"  git push -u origin {branch}",
            f"  gh pr create --base {target} --body-file <the body's file>",
        )
    return int(prs[0]["number"]), str(prs[0]["headRefOid"])


def _check_runs(sha: str) -> dict[str, tuple[str, str]]:
    """Latest check run per name on `sha`: name -> (status, conclusion).

    A re-run creates a new run with the same name and a higher id; the
    highest id wins whatever order the API lists them in.
    """
    result = gh(
        "api", f"repos/{{owner}}/{{repo}}/commits/{sha}/check-runs?filter=latest",
        "--paginate",
        "--jq", '.check_runs[] | [.id, .name, .status, (.conclusion // "")] | @tsv',
    )
    if result.returncode != 0:
        fail(f"Could not read the check runs of {sha[:7]}.", (result.stderr or "").strip())
    latest: dict[str, tuple[int, str, str]] = {}
    for line in result.stdout.splitlines():
        run_id, name, status, conclusion = (line.split("\t") + ["", "", ""])[:4]
        if name not in latest or int(run_id) > latest[name][0]:
            latest[name] = (int(run_id), status, conclusion)
    return {name: (status, conclusion) for name, (_, status, conclusion) in latest.items()}


def record_files_only(files: list[str], record_paths: list[str]) -> bool:
    folders = tuple(p for p in record_paths if p.endswith("/"))
    names = {p for p in record_paths if not p.endswith("/")}
    return all(f in names or (f.endswith(".md") and f.startswith(folders)) for f in files)


def _rebase_left_the_checks_standing(before: str, after: str, record_paths: list[str]) -> bool:
    """True when the tree the checks ran on and the tree about to land are identical, or differ by record files only.

    Comparing the two trees, not the target's history, means a branch stacked
    on commits that have since merged, or one whose `fixup!` commits were just
    folded, is not sent for a re-run: what CI tested is what lands.
    """
    diff = git("diff", "--name-only", before, after, check=False)
    if diff.returncode != 0:
        fail(f"Could not compare {before[:7]} with {after[:7]}.", (diff.stderr or "").strip())
    return record_files_only([f for f in diff.stdout.splitlines() if f], record_paths)


FOLD_PREFIXES = ("fixup! ", "squash! ", "amend! ")


def _fold_commits(target: str, branch: str) -> list[str]:
    """Titles of the commits of `branch` not in `target` that ask to be folded into another."""
    log = git("log", "--format=%s", f"{target}..{branch}", check=False)
    if log.returncode != 0:
        fail(f"Could not list the commits of {branch}.", (log.stderr or "").strip())
    return [title for title in log.stdout.splitlines() if title.startswith(FOLD_PREFIXES)]


def commits_after_the_fold(target: str, before: str, branch: str) -> int:
    """How many commits `branch` holds once the `fixup!` commits it carried (`before`, its
    head before the rebase) are folded; 0 for a branch that carried none."""
    if not _fold_commits(target, before):
        return 0
    count = git("rev-list", "--count", f"{target}..{branch}", check=False)
    if count.returncode != 0:
        fail(f"Could not count the commits of {branch}.", (count.stderr or "").strip())
    return int(count.stdout.strip())


def refuse_unreadable_folds(target: str, branch: str) -> None:
    """Stop before the rebase on a `squash!` or `amend!` commit: it would land a message no check has read."""
    unreadable = [t for t in _fold_commits(target, branch) if not t.startswith("fixup! ")]
    if unreadable:
        fail(
            f"`{branch}` carries squash!/amend! commits; only fixup! commits are folded.",
            *(f"  {title}" for title in unreadable),
            "Drop or reword each one (git rebase), carry its change as `git commit --fixup <sha>` instead,",
            "push, let CI run, then re-run.",
        )


def refuse_unfolded_fixups(target: str, branch: str, before: str) -> None:
    """Stop after the rebase on a `fixup!` commit that named no commit of the branch.

    It was not folded, and must not reach the target: its title would become a
    changelog line. The branch goes back to `before`, its head before the rebase.
    """
    unfolded = _fold_commits(target, branch)
    if unfolded:
        # The rebase has just completed, so the tree is clean: this only moves the branch back.
        restored = git("reset", "--hard", before, check=False).returncode == 0
        fail(
            f"`{branch}` carries fixup! commits that name no commit of the branch.",
            *(f"  {title}" for title in unfolded),
            "Branch was restored to its original state (no rewrite)."
            if restored
            else f"Branch is rebased; its original head was {before[:7]}.",
            "Give each the exact title of the commit it fixes (`git commit --fixup <sha>` does), then re-run.",
        )


def restore_unpushed(branch: str, before: str) -> None:
    """After a stop that pushed nothing, put the branch back on `before`, its head before
    the rebase: a rebased branch origin does not hold would be refused at the next run as
    one whose origin is ahead. A branch the stop pushed is left as pushed."""
    head = git("rev-parse", branch).stdout.strip()
    pushed = git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}", check=False)
    if head == before or (pushed.returncode == 0 and pushed.stdout.strip() == head):
        return
    if git("reset", "--quiet", "--hard", before, check=False).returncode == 0:
        print(f"{BLUE}ℹ {branch} is back on {before[:7]}, as it was before the rebase.{NC}", file=sys.stderr)
    else:
        print(f"{RED}❌ {branch} is rebased; its original head was {before[:7]} (git reset --hard {before[:7]}).{NC}", file=sys.stderr)


def commits_only_origin_holds(branch: str) -> int | None:
    """How many commits of `origin/<branch>` the local branch never held: those no commit
    the branch has pointed at reaches (its reflog, and where it points now). None when git
    could not say.

    After a rebase the agent resolved by hand, origin still holds the commits as they were
    before it. The local branch pointed at them, so nothing of them is lost when the push
    replaces them: they do not count. A commit pushed from elsewhere was never the local
    branch's, and counts. Patches are not compared: a resolved conflict changes the patch."""
    held = git("reflog", "show", "--format=%H", branch, check=False)
    if held.returncode != 0:
        return None
    known = sorted(set(held.stdout.split()) | {branch})
    count = git("rev-list", "--count", "--ignore-missing", f"origin/{branch}", "--not", *known, check=False)
    if count.returncode != 0 or not count.stdout.strip().isdigit():
        return None
    return int(count.stdout.strip())


def ensure_nothing_only_on_origin(branch: str) -> None:
    """Refuse the merge while `origin/<branch>` holds a commit the local branch never held."""
    if git("fetch", "--quiet", "origin", branch, check=False).returncode != 0:
        fail(
            f"Could not fetch origin/{branch}.",
            "Origin is unreachable or the branch was deleted server-side.",
            f"Investigate: git fetch origin {branch}",
        )
    # Fail closed if a count itself fails.
    ahead = git("rev-list", "--count", f"{branch}..origin/{branch}", check=False)
    if ahead.returncode != 0:
        fail(
            f"Could not compare {branch} with origin/{branch}.",
            f"Investigate: git rev-list --count {branch}..origin/{branch}",
        )
    if ahead.stdout.strip() == "0":
        return
    only_origin = commits_only_origin_holds(branch)
    if only_origin is None:
        fail(
            f"Could not compare {branch} with origin/{branch}.",
            f"Investigate: git reflog show {branch}",
        )
    if only_origin:
        fail(
            f"origin/{branch} has {only_origin} commit(s) the local {branch} never held.",
            f"The merge would replace or delete origin/{branch} and lose those commits.",
            f"  git pull --ff-only origin {branch}    # incorporate them",
            f"  git pull --rebase origin {branch}     # if local has also diverged",
            "Then re-run the merge. Discarding them is the owner's call, never the agent's.",
        )
    print(
        f"{BLUE}ℹ origin/{branch} holds {ahead.stdout.strip()} commit(s) as they were before the local "
        f"{branch} was rewritten; the push replaces them.{NC}",
        file=sys.stderr,
    )


def rebase_folding_fixups(target: str) -> subprocess.CompletedProcess[str]:
    """Rebase the current branch onto `target`, folding each `fixup!` commit into the commit it names."""
    return subprocess.run(
        ["git", "rebase", "--interactive", "--autosquash", target],
        capture_output=True,
        text=True,
        check=False,
        # The todo list git proposes is taken as it is: nobody edits it.
        env={**os.environ, "GIT_SEQUENCE_EDITOR": "true"},
    )


def worktree_holding(branch: str, listing: str, here: str) -> str | None:
    """The path of another worktree that has `branch` checked out, from the output of
    `git worktree list --porcelain`; None when no other worktree holds it."""
    path = ""
    for line in listing.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree "):]
        elif line == f"branch refs/heads/{branch}" and path != here:
            return path
    return None


def reviewer_heading(comments: list[str], check_name: str) -> str | None:
    """What a reviewer lane's sticky comment says of itself: the text after the dash of
    its `## reviewer-<lane> — …` heading ("no report", "did not run (usage limit)"), or
    None when the lane has no comment or its heading carries no such note."""
    lane = check_name.removeprefix("reviewer-")
    marker = f"<!-- review:{lane} -->"
    for body in reversed(comments):
        if not body.startswith(marker):
            continue
        for line in body.splitlines():
            if line.startswith(f"## {check_name} — "):
                note = line.split(" — ", 1)[1].strip()
                # A report's own heading counts files; only a note about the run is told.
                return note if not note[:1].isdigit() else None
        return None
    return None


def _reviewer_notes(number: int, failed: list[str]) -> dict[str, str]:
    """For the reviewer checks that completed without passing, what each one's sticky
    comment says of its run, read from the workflow's own comments alone. Best effort: the refusal is the product, the note an aid —
    a slow or failing call gives no note, never another error."""
    lanes = [name for name in failed if name.startswith("reviewer-")]
    if not lanes:
        return {}
    try:
        result = subprocess.run(
            [
                "gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "--paginate",
                "--jq", COMMENT_FIELDS,
            ],
            capture_output=True, text=True, check=False, timeout=30,
        )
        comments = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return {}
    comments = [comment["body"] for comment in comments if comment.get("login") == WORKFLOW_LOGIN]
    notes = {name: reviewer_heading(comments, name) for name in lanes}
    return {name: note for name, note in notes.items() if note}


LANE_COMMENT = re.compile(r"^<!-- review:(?P<lane>[\w-]+) -->")
GRADE = re.compile(r"\([abc]\)")
QUOTED = 40  # the opening characters of a finding its grading line quotes
# Whose comment is read as a report or a grade. Anyone can comment on a public
# repository's pull request; only the repository's own workflow token posts as the bot,
# and only an account the repository lets write has one of these permissions. The
# comment's `author_association` is not read: it depends on who asks (a member whose
# membership of the organisation is private reads as CONTRIBUTOR to a workflow's token).
WORKFLOW_LOGIN = "github-actions[bot]"
# The address GitHub gives every app's commits: `<id>+<name>[bot]@users.noreply.github.com`.
BOT_EMAIL = "[bot]@users.noreply.github.com"
WRITE = {"admin", "write"}  # GitHub reports `maintain` as write and `triage` as read
COMMENT_FIELDS = ".[] | {body, created_at, updated_at, login: .user.login} | @json"


def permission_of(login: str) -> str | None:
    """The account's permission on the repository (`admin`, `write`, `read` or `none`),
    None when GitHub did not give it: an unknown login, a token that may not ask, no answer."""
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{{owner}}/{{repo}}/collaborators/{login}/permission", "--jq", ".permission"],
            capture_output=True, text=True, check=False, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def with_permissions(comments: list[dict], ask=None) -> list[dict]:
    """Each comment with its author's `permission`, asked once per account. A bot is not
    asked: the workflow's own login is trusted by name, another bot is not trusted. An
    account whose permission GitHub did not give is named, since its grades then count
    for nothing."""
    ask = ask or permission_of
    known: dict[str, str | None] = {}
    for comment in comments:
        login = comment.get("login")
        if login and not login.endswith("[bot]") and login not in known:
            known[login] = ask(login)
            if known[login] is None:
                print(f"{BLUE}ℹ The permission of {login} on the repository could not be read: "
                      f"its comments count as neither a report nor a grade.{NC}", file=sys.stderr)
    return [{**comment, "permission": known.get(comment.get("login"))} for comment in comments]


def trusted(comment: dict) -> bool:
    """True for a comment of the repository's workflow or of an account the repository
    lets write (`with_permissions`). A comment that does not say who wrote it is not trusted."""
    return comment.get("login") == WORKFLOW_LOGIN or comment.get("permission") in WRITE


def _words(text: str) -> str:
    return " ".join(text.split())


MARK = re.compile("[🔴🟡]")
SIGN = re.compile("[🔴🟡🔵ℹ]")
COUNTED = re.compile(r"[🔴🟡]\s*\d+\s+(?:critical|warning)")
# A section line written without `#`: a sign and a section word alone (`🟡 Warnings`,
# `**🔵 Suggestions**`, `🔴 Critical (must fix)`).
SECTION = re.compile(
    r"^\s*(?:\*\*)?\s*([🔴🟡🔵]|ℹ️?)\s*(?:critical|warnings?|suggestions?)\s*(?:\([^)]*\))?"
    r"\s*:?\s*(?:\*\*)?\s*:?\s*$",
    re.IGNORECASE,
)


def severe_findings(body: str) -> list[str]:
    """The 🔴 and 🟡 findings of a lane comment, by their opening words: each top-level
    `- ` item under a heading that carries 🔴 or 🟡, and any other line whose first severity
    sign is one, wherever the reviewer wrote it (`**B — Rule quality**: 🟡 …`). A 🔴 or 🟡
    after a 🔵 or ℹ️ is prose (`🔵 rather than 🟡 because …`). A heading is no finding,
    nor is a line that only counts them (`🔴 1 critical, 🟡 2 warning(s) …`). A section line
    with no `#` (`🟡 Warnings`, `🔵 Suggestions`) is a heading too, opening or closing the
    severe items by its sign. The words start after the mark when the line has one. A line
    read by mistake asks for a grade too many; none read lets a finding merge ungraded.
    🔵 and ℹ️ need no grade."""
    severe, found = False, []
    for line in body.splitlines():
        section = SECTION.match(line)
        if line.lstrip().startswith("#") or section:
            severe = bool(MARK.search(line))
            continue
        marks = MARK.findall(line)
        if marks and len(COUNTED.findall(line)) == len(marks):
            continue
        if marks and MARK.match(SIGN.search(line).group()):
            after = _words(MARK.split(line, maxsplit=1)[1]).lstrip(":—- ")
            found.append((after or _words(line))[:QUOTED])
        elif severe and line.startswith("- "):
            found.append(_words(line[2:])[:QUOTED])
    return found


def own_lines(findings: list[tuple[str, str]], grades: list[tuple[str, str]]) -> list[str | None]:
    """The grade line each finding takes, None where none is left for it. A finding is its
    opening words and when its report was written; a grade line is when it was written
    and its words. A line answers one finding: two findings of the same opening words, of
    one lane or of two, need two lines that hold them, each newer than its finding's
    report. Which of the two takes which line is not told: the words are the same. The
    longest words choose first, so a short finding does not take the line of a longer one
    that happens to hold its words."""
    left, taken = list(range(len(grades))), {}
    for index in sorted(range(len(findings)), key=lambda i: -len(findings[i][0])):
        words, since = findings[index]
        chosen = next((g for g in left if grades[g][0] > since and words in grades[g][1]), None)
        taken[index] = None if chosen is None else grades[chosen][1]
        if chosen is not None:
            left.remove(chosen)
    return [taken[index] for index in range(len(findings))]


def ungraded_findings(comments: list[dict]) -> list[tuple[str, str]]:
    """(lane, opening words) of each 🔴 or 🟡 in a lane's newest comment that no newer
    comment grades: a line carrying (a), (b) or (c) and the finding's opening words. A
    line grades one finding (`own_lines`).
    `comments` are the pull request's, with `body`, `login`, `permission` and
    `updated_at` (a sticky comment is edited in place), else `created_at`. One that is not
    `trusted` is neither a report nor a grade."""
    def when(comment: dict) -> str:
        return comment.get("updated_at") or comment["created_at"]
    comments = [comment for comment in comments if trusted(comment)]
    newest: dict[str, dict] = {}
    for comment in sorted(comments, key=when):
        lane = LANE_COMMENT.match(comment["body"])
        if lane:
            newest[lane["lane"]] = comment
    grades = [(when(comment), _words(line))
              for comment in comments if not LANE_COMMENT.match(comment["body"])
              for line in comment["body"].splitlines() if GRADE.search(line)]
    findings = [(lane, words, when(report)) for lane, report in newest.items()
                for words in severe_findings(report["body"])]
    lines = own_lines([(words, since) for _, words, since in findings], grades)
    return [(lane, words) for (lane, words, _), line in zip(findings, lines) if line is None]


def ensure_findings_graded(number: int) -> None:
    """Refuse the merge while a reviewer's 🔴 or 🟡 has no grade newer than its comment."""
    result = gh(
        "api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "--paginate",
        "--jq", COMMENT_FIELDS,
    )
    if result.returncode != 0:
        fail(f"Could not read the comments of PR #{number}, so not their grades.", (result.stderr or "").strip())
    try:
        comments = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    except json.JSONDecodeError as exc:
        fail(f"The comments of PR #{number} could not be read: {exc}")
    ungraded = ungraded_findings(with_permissions(comments))
    if ungraded:
        fail(
            f"PR #{number}: {len(ungraded)} reviewer finding(s) with no grade newer than their comment.",
            *(f"  reviewer-{lane}: {words}" for lane, words in ungraded),
            "Grade each in one PR comment, one line per finding: (a), (b) or (c) and its words above (loop § 5):",
            f"  gh pr comment {number} --body-file <the grades' file>",
            f"Then re-run `{RERUN}`.",
        )
    print(f"{GREEN}✓ PR #{number}: every 🔴 and 🟡 graded.{NC}", file=sys.stderr)


def unvalidated(keys: list[str], body: str) -> list[str]:
    """The keys no line of the pull request's body validates: a line counts when it holds
    the key and, the keys left aside, the word `validated`, a `#NNN` and no word that
    denies (`not validated yet` does not count). A key of several words (`not a finding`)
    is read whatever its case."""
    names = {key: re.compile(rf"(?<![\w-]){re.escape(key)}(?![\w-])", re.IGNORECASE if " " in key else 0) for key in keys}

    def says_yes(line: str) -> bool:
        said = re.sub(r"not a finding", " ", line, flags=re.IGNORECASE)
        for key in sorted(names, key=len, reverse=True):  # a key's own words say nothing: `014-no-orm.md`, `012-input-is-validated.md`
            said = names[key].sub(" ", said)
        return bool(re.search(r"\bvalidated\b", said, re.IGNORECASE) and re.search(r"#\d+", said)
                    and not re.search(r"\b(?:not|never|no|nor|without)\b|n't\b", said, re.IGNORECASE))

    lines = [line for line in body.splitlines() if says_yes(line)]
    return [key for key in keys if not any(names[key].search(line) for line in lines)]


def ensure_rules_validated(number: int, target: str) -> None:
    """Refuse the merge while the branch creates or removes a rule or an ADR that the
    pull request's body does not say the owner validated (loop § 2)."""
    listed = subprocess.run([sys.executable, str(VIEW), "rules", "--since", target, "--keys"], capture_output=True, text=True, check=False)
    if listed.returncode != 0:
        fail("Could not read what the branch does to the rules documents and the ADRs.", (listed.stderr or "").strip())
    keys = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    if not keys:
        return
    result = gh("pr", "view", str(number), "--json", "body", "--jq", ".body")
    if result.returncode != 0:
        fail(f"Could not read the body of PR #{number}, so not what it says the owner validated.", (result.stderr or "").strip())
    missing = unvalidated(keys, result.stdout)
    if missing:
        fail(
            f"PR #{number} creates or removes a rule or an ADR its body does not say the owner validated: {', '.join(missing)}.",
            "Show it to the owner, on a page of the scratchpad (loop § 2):",
            f"  python3 {VIEW} rules --since {target} --out <page>",
            "On the owner's yes, a comment on the issue records it. Then the PR's body says, for each one above, on a line:",
            "  the key as printed, `validated`, and the `#NNN` that holds that comment",
            f"  gh pr edit {number} --body-file <the body's file>",
            "On the owner's no, take it out of the branch.",
            f"Then re-run `{RERUN}`.",
        )
    print(f"{GREEN}✓ PR #{number}: the owner validated {', '.join(keys)}.{NC}", file=sys.stderr)


def ensure_target_not_red(number: int, target: str) -> None:
    """Refuse the merge while the target is red now, unless this pull request is the fix."""
    state = subprocess.run(
        [sys.executable, str(STATE), "--branch", target, "--fixed-by", str(number)], capture_output=True, text=True, check=False
    )
    if state.returncode != 0:
        fail(f"PR #{number} is not merged.", *state.stderr.strip().splitlines(), f"Then re-run `{RERUN}`.")


def land_guarded(branch: str, target: str, before: str, after: str, config: dict) -> int:
    """The merge guard, then the merge: green checks on exactly these commits, every
    finding graded, every new rule and ADR validated, the target not red; only then does GitHub merge."""
    number, head = ensure_checks_green(branch, target, before, after, config)
    ensure_findings_graded(number)
    ensure_rules_validated(number, target)
    ensure_target_not_red(number, target)
    land_by_github(number, head, target, before, branch)
    return number


def ensure_checks_green(branch: str, target: str, before: str, after: str, config: dict) -> tuple[int, str]:
    """Refuse the merge unless CI is green on exactly the commits about to land.

    Returns the pull request's number and its tested head.
    """
    number, head = _open_pull_request(branch, target)
    if after != head:
        # GitHub squashes a tested head that carries fixups into one commit only: a branch
        # that folds into several is pushed folded, and lands as it is once CI ran on it.
        several = commits_after_the_fold(target, before, branch)
        standing = before == head and several <= 1 and _rebase_left_the_checks_standing(before, after, config["record_paths"])
        # GitHub merges the tested head itself: a rebase that left the checks standing
        # needs no push.
        if not standing:
            push = git("push", "--force-with-lease", "origin", branch, check=False)
            if push.returncode != 0:
                fail(
                    f"Local {branch} ({after[:7]}) is not the head of PR #{number} ({head[:7]}) and the push failed.",
                    (push.stderr or "").strip(),
                )
        if standing:
            print(
                f"{BLUE}ℹ The rebase left the tested tree as it was, record files aside; the checks of {head[:7]} stand.{NC}",
                file=sys.stderr,
            )
        else:
            why = (
                f"its fixups are folded, and its {several} commits land as they are" if before == head and several > 1
                else "the rebase moved the commits" if before == head
                else "the local branch was ahead of the pull request"
            )
            fail(
                f"{branch} pushed as {after[:7]} — {why}.",
                f"CI runs on it now: {WATCH} {number}",
                f"Re-run `{RERUN}` when every check is green.",
            )
    runs = _check_runs(head)
    missing = [name for name in _required_checks() if name not in runs]
    failing = sorted(
        name
        for name, (status, conclusion) in runs.items()
        if status != "completed" or conclusion not in PASSING
    )
    # A reviewer that did not run is told apart from one that found a critical.
    # Only for a check that has finished: a lane still running has a stale comment.
    notes = _reviewer_notes(number, [name for name in failing if runs[name][0] == "completed"])
    not_green = [
        f"{name}: {runs[name][0] if runs[name][0] != 'completed' else runs[name][1]}"
        + (f" — {notes[name]}" if name in notes else "")
        for name in failing
    ]
    if missing or not_green:
        fail(
            f"PR #{number} is not green on {head[:7]}.",
            *(f"  missing: {name}" for name in missing),
            *(f"  {line}" for line in not_green),
            f"Watch: {WATCH} {number} — then re-run `{RERUN}`.",
        )
    print(f"{GREEN}✓ PR #{number}: every check green on {head[:7]}.{NC}", file=sys.stderr)
    return number, head


def merge_method(target: str, before: str, branch: str) -> list[str]:
    """How GitHub lands the pull request, as `gh pr merge` options.

    A branch that carried `fixup!` commits (`before`, its head before the rebase) is
    squashed under the message and author of the commit they were folded into, so the
    entry still lands as one commit; any other branch is rebased, its commits as they are.

    GitHub takes `--author-email` only from the addresses of the account that merges, and
    refuses any other ("Invalid email address"). A bot's commit (Dependabot's) is squashed
    without it: GitHub then gives the commit the pull request's author, the bot.
    """
    if not _fold_commits(target, before):
        return ["--rebase"]
    log = git("log", "--format=%H", f"{target}..{branch}", check=False)
    folded = log.stdout.split()
    if log.returncode != 0 or len(folded) != 1:
        fail(
            f"`{branch}` folds into {len(folded)} commits; GitHub squashes a pull request into one.",
            f"Its commits land as they are once the folded branch is pushed and CI is green on it: re-run `{RERUN}`.",
        )
    subject, body, email = (
        git("log", "-1", f"--format={part}", folded[0]).stdout.strip() for part in ("%s", "%b", "%ae")
    )
    squash = ["--squash", "--subject", subject, "--body", body]
    return squash if email.endswith(BOT_EMAIL) else [*squash, "--author-email", email]


def delete_remote_branch(branch: str) -> str:
    """Delete `origin/<branch>`: "deleted", "gone" (already removed elsewhere) or "failed".

    A failed delete is re-checked against the remote rather than parsed: GitHub
    deletes a merged branch itself (delete_branch_on_merge), and racing it
    rejects the push with a message that varies.
    """
    result = git("push", "--delete", "origin", branch, check=False)
    if result.returncode == 0:
        return "deleted"
    still_there = git("ls-remote", "--exit-code", "--heads", "origin", branch, check=False)
    if still_there.returncode == 2:  # --exit-code: the remote answered and holds no such ref
        return "gone"
    print(f"{RED}❌ Failed to delete origin/{branch}:{NC}", file=sys.stderr)
    for line in (result.stderr or "no stderr").strip().splitlines():
        print(f"{BLUE}   {line}{NC}", file=sys.stderr)
    print(f"{BLUE}   Retry manually once unblocked: git push --delete origin {branch}{NC}", file=sys.stderr)
    return "failed"


def land_by_github(number: int, head: str, target: str, before: str, branch: str) -> None:
    method = merge_method(target, before, branch)
    result = gh("pr", "merge", str(number), *method, "--match-head-commit", head)
    if result.returncode != 0:
        fail(
            f"GitHub refused to merge PR #{number}.",
            (result.stderr or "").strip(),
            f"Inspect: gh pr view {number} (a ruleset that asks the branch to be up to date refuses it) — then re-run `{RERUN}`.",
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-t", "--target", default="main", help="Target branch to merge into (default: main).")
    args = parser.parse_args()
    target = args.target
    here = str(root())
    config = settings(Path(here))

    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

    # Pre-flight 1 — not already on the target.
    if branch == target:
        fail(f"Already on {target} — nothing to merge.", f"Run from a feature branch (not {target}).")

    # Pre-flight 2 — clean working tree (both staged and unstaged).
    if (
        git("diff", "--quiet", check=False).returncode != 0
        or git("diff", "--cached", "--quiet", check=False).returncode != 0
    ):
        fail("Working tree has uncommitted changes.", "Commit or stash them, then re-run.")

    # Pre-flight 3 — no rebase in progress (from a previous interrupted run).
    if _rebase_in_progress():
        fail(
            "A rebase is already in progress in this repo.",
            "Finish or abandon it first:",
            "  git rebase --continue   # after resolving conflicts",
            "  git rebase --abort      # to abandon",
            "Then re-run.",
        )

    # Pre-flight 4 — the target is not checked out in another worktree: the merge checks
    # the target out here, which git refuses when another folder holds it.
    holder = worktree_holding(target, git("worktree", "list", "--porcelain").stdout, here)
    if holder:
        fail(
            f"`{target}` is checked out in {holder}: the merge cannot run from this worktree.",
            "Merge from that folder instead, once it is clean and this worktree is pushed:",
            f"  git worktree remove {shlex.quote(here)}",
            f"  git -C {shlex.quote(holder)} checkout {shlex.quote(branch)}",
            f"  then, from {shlex.quote(holder)}: {RERUN}",
        )

    # Pre-flight 5 — target branch exists locally.
    if git("rev-parse", "--verify", "--quiet", target, check=False).returncode != 0:
        fail(f"Target branch {target} does not exist locally.", f"Create or fetch it: git fetch origin {target}:{target}")

    # Pre-flight 6 — origin holds no commit the local branch never held: the remote branch
    # is replaced by a push or deleted at the end, and such a commit would vanish silently.
    if git("rev-parse", "--verify", "--quiet", f"origin/{branch}", check=False).returncode == 0:
        ensure_nothing_only_on_origin(branch)

    # Step 1 — sync local target with origin (skip if no remote).
    has_origin_target = git("rev-parse", "--verify", "--quiet", f"origin/{target}", check=False).returncode == 0
    result = git("checkout", target, check=False)
    if result.returncode != 0:
        fail(
            f"Could not checkout `{target}`.",
            f"detail: {result.stderr.strip() or '(no stderr captured)'}",
            "Common causes: untracked files conflict, uncommitted changes. Inspect: git status",
        )
    if has_origin_target:
        if git("pull", "--ff-only", "--quiet", "origin", target, check=False).returncode != 0:
            fail(
                f"Could not fast-forward pull origin/{target}.",
                f"Local {target} has diverged from origin/{target}, or origin is unreachable.",
                f"Investigate: git fetch origin {target}",
                f"  git log {target}..origin/{target}",
            )
    else:
        print(f"{BLUE}ℹ No origin/{target} remote — skipping pull.{NC}", file=sys.stderr)

    # Step 2 — rebase the branch onto the target, folding its fixups. On conflict the
    # rebase is aborted: the branch is never left half-rewritten.
    result = git("checkout", branch, check=False)
    if result.returncode != 0:
        fail(f"Could not checkout `{branch}`.", f"detail: {result.stderr.strip() or '(no stderr captured)'}", "Inspect: git status")
    before = git("rev-parse", branch).stdout.strip()
    refuse_unreadable_folds(target, branch)
    if rebase_folding_fixups(target).returncode != 0:
        abort = git("rebase", "--abort", check=False)
        if abort.returncode != 0:
            fail(
                f"Cannot merge `{branch}` into `{target}`: rebase has conflicts AND `git rebase --abort` failed.",
                f"abort stderr: {abort.stderr.strip() or '(no stderr captured)'}",
                "Branch is mid-rebase. Inspect `git status`, then `git rebase --abort` or `--continue` manually.",
            )
        fail(
            f"Cannot merge `{branch}` into `{target}`: rebase has conflicts.",
            "Branch was restored to its original state (no rewrite).",
            "Resolve manually and re-run:",
            f"  git rebase {target}    # walk through the conflicts",
            "  # ...fix conflicting files, then git add + git rebase --continue",
            f"  {RERUN}",
        )
    refuse_unfolded_fixups(target, branch, before)
    after = git("rev-parse", branch).stdout.strip()

    try:
        # Step 3 — the merge guard: green checks on exactly these commits; then land.
        number = land_guarded(branch, target, before, after, config)
    except BaseException:
        # A stop, an interrupt during the wait, or a git error: the same way back.
        if git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != branch:
            git("checkout", branch, check=False)
        restore_unpushed(branch, before)
        raise

    # Step 4 — bring the local target to what landed.
    result = git("checkout", target, check=False)
    if result.returncode != 0 or git("pull", "--ff-only", "--quiet", "origin", target, check=False).returncode != 0:
        fail(
            f"PR #{number} is merged, but the local `{target}` could not be brought up to date.",
            f"Manually: git checkout {target}",
            "  git pull --ff-only",
            f"  git push --delete origin {branch}",
            f"  git branch -D {branch}",
        )

    # Step 5 — delete the remote branch (GitHub may have deleted it already: benign).
    remote_state = "skipped"  # one of: skipped, deleted, gone, failed
    if has_origin_target and git("rev-parse", "--verify", "--quiet", f"origin/{branch}", check=False).returncode == 0:
        remote_state = delete_remote_branch(branch)

    # Step 6 — delete the local branch. GitHub's commits are not the local ones, so git
    # may not see the branch as merged: it goes when what landed is its tree.
    landed = git("diff", "--quiet", after, target, check=False).returncode == 0
    result = git("branch", "-D" if landed else "-d", branch, check=False)
    if result.returncode != 0 and not landed:
        print(
            f"{BLUE}ℹ PR #{number} is merged; {target} moved since, so the local {branch} is kept: "
            f"git branch -D {branch} once you have checked it.{NC}",
            file=sys.stderr,
        )
    elif result.returncode != 0:
        fail(
            f"Could not delete local branch {branch}.",
            "The branch is merged into target, but git refused the delete —",
            f"most likely a stale upstream config. Inspect: git branch -vv | grep {branch}",
            f"Force-delete if confirmed: git branch -D {branch}",
        )

    parts = ["local"]
    if remote_state == "deleted":
        parts.append("remote")
    elif remote_state == "failed":
        parts.append("remote delete failed — see above")
    print(
        f"{GREEN}✅ {branch} merged into {target} by GitHub (PR #{number}), and deleted ({' + '.join(parts)}).{NC}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

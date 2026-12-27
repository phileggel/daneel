#!/usr/bin/env python3
"""project.py — reads and moves the items of the project's GitHub Project, so no skill
builds those commands, or looks up their ids, by hand.

  project.py board
      where the Project stands, for `/flow:plan-batch`: its items by Status (the Done
      ones counted), the `needs-owner` issues, the open issues not on the Project, the
      open Dependabot PRs, every open PR with its checks, the points and sizes of the last
      two batches beside `plan-batch.target`, and the last two `batch-audit` issues. A part GitHub did not give says
      `unknown`, never none.
  project.py batch [--name]
      the batch, for `/app:run-batch`: every item that holds the Batch of the Queued
      items (the latest, when they hold several; with none Queued, the Batch of the
      first row that holds one, since `set` puts a batch in the first rows), in row
      order, each with its Status. With `--name`, that Batch alone, for the script that
      tags the batch's end: nothing when no item holds a Batch, or when the project
      sets no Project.
  project.py next
      what `/app:run-entry` takes with no argument: the first In progress or In review
      issue without `needs-owner` that has an open PR on its branch (`<type>/<number>-…`),
      to resume; else the Queued items in row order, for the agent to take the first
      that is ready.
  project.py start <issue> [--dry-run]
      the issue's Status becomes In progress; an issue that is not on the Project is
      added first.
  project.py back <issue> [--dry-run]
      the issue's Status becomes Ready: an item of the batch that is not run.
  project.py slice <slice> <parent> [--dry-run]
      the slice's issue is added to the Project if it is not on it, Queued, in its
      parent's Batch, in the row right after its parent. A parent that holds no Batch
      is in no batch: nothing is written, and the line printed says so.
  project.py set <batch> <item>... [--dry-run]
      the batch the owner approved: each item, in the order given, gets that Batch and
      the Status Queued, the first in the Project's first row and each next one right
      after the one before. An item is an issue's number (`123`, `#123`) or a pull
      request's (`pr:45`); one that is not on the Project is added. Every other Queued
      item goes back to Ready. Nothing is written until every item is found. A Batch
      that names an ended batch is refused: one a `batch/<batch>` tag holds, or one a
      Done item holds while none that holds it is Queued, In progress or In review. A
      batch's tag takes its Batch, so one name is one batch.

The Project is the project's: `.claude/daneel.json`, key `plan-batch`, gives its `owner`
and `number` (and `workflow`, which `/flow:plan-batch` reads). Its optional `target` is a
batch's size in points (S 1, M 2, L 4, XL 8, no size 2): the board prints it. Its fields are the
method's: Status, with the options the command needs, and Batch.

`--dry-run` reads as usual and prints each command that would write, running none.

It talks to GitHub through `gh`, one command per call. It reads the Project by one
query of its own, 100 items a page, asking only for what it reads (each item's Status,
Batch, number, title and labels). A command that writes and fails
stops it there: what was written before stays written, each done step is printed, and
running the same command again does the whole of it again, to the same end.

Exit codes: 0 done, or what was asked printed; 1 refused, the reason printed (no
Project set, a `target` that is no whole number above 0, a parent or an issue sent back that is not on the Project, a field missing,
a Batch that names an ended batch, a `gh` call that failed);
2 usage error.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

SETTINGS = {"owner", "number", "workflow", "target"}  # what a piece reads under `plan-batch`
WEIGHTS = {"size:S": 1, "size:M": 2, "size:L": 4, "size:XL": 8}  # `method.md` § 3, as `backlog.py` weighs an issue
NO_SIZE = 2
STATUSES = ("Inbox", "Ready", "Queued", "In progress", "In review", "Done")
BATCH = re.compile(r"\d{4}-\d{2}-\d{2}(\.\d|[a-z])?")  # a second batch that day: `.2`, or a letter
ITEM = re.compile(r"(?:#?(\d+)|pr:(\d+))", re.IGNORECASE)
BRANCH = re.compile(r"[^/]+/(\d+)-")  # `<type>/<number>-<slug>`: the branch of an issue's task
MOVE = "mutation($p:ID!,$i:ID!,$a:ID){updateProjectV2ItemPosition(input:{projectId:$p,itemId:$i,afterId:$a}){clientMutationId}}"
MOVE_FIRST = "mutation($p:ID!,$i:ID!){updateProjectV2ItemPosition(input:{projectId:$p,itemId:$i}){clientMutationId}}"
KINDS = {"Issue": "issues", "PullRequest": "pull"}
# The Project in one query: its id, its two fields and its items, 100 a page, with only
# what the commands read. `gh project item-list` asks for every field of every item.
BOARD = """query($owner:String!,$number:Int!,$after:String){repositoryOwner(login:$owner){... on ProjectV2Owner{projectV2(number:$number){
id
status:field(name:"Status"){... on ProjectV2SingleSelectField{id options{id name}}}
batch:field(name:"Batch"){... on ProjectV2Field{id}}
items(first:100,after:$after){pageInfo{hasNextPage endCursor} nodes{id
status:fieldValueByName(name:"Status"){... on ProjectV2ItemFieldSingleSelectValue{name}}
batch:fieldValueByName(name:"Batch"){... on ProjectV2ItemFieldTextValue{text}}
content{__typename ... on Issue{number title labels(first:20){nodes{name}}} ... on PullRequest{number title labels(first:20){nodes{name}}} ... on DraftIssue{title}}}}}}}}"""


class Refused(Exception):
    """Exit code 1; the message says why."""


class NoProject(Refused):
    """The project's settings name no Project."""


def told(args: tuple[str, ...]) -> str:
    """A `gh` call as a refusal names it: a query by what it does, not by its text."""
    if args[:2] != ("api", "graphql"):
        return f"gh {' '.join(args[:3])}"
    moved = next((arg[2:] for arg in args if arg.startswith("i=")), None)
    return f"gh api graphql (the move of item {moved})" if moved else "gh api graphql (the read of the Project)"


def gh(*args: str) -> str:
    """What `gh` prints. A call that fails is refused with what `gh` said."""
    if not shutil.which("gh"):
        raise Refused("the GitHub command line (gh) is not installed")
    try:
        result = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired as error:
        raise Refused(f"{told(args)} gave no answer in 120 seconds") from error
    if result.returncode != 0:
        said = (result.stderr.strip() or result.stdout.strip() or f"exit code {result.returncode}").splitlines()[0]
        raise Refused(f"{told(args)} failed: {said}")
    return result.stdout


def read(*args: str) -> object:
    try:
        return json.loads(gh(*args) or "null")
    except ValueError as error:
        raise Refused(f"{told(args)} did not answer in JSON: {error}") from error


def settings(root: Path) -> tuple[str, str, int | None]:
    """The Project's owner and number, and a batch's target if one is set, from the project's `.claude/daneel.json`."""
    path = root / ".claude" / "daneel.json"
    try:
        own = json.loads(path.read_text(encoding="utf-8")).get("plan-batch", {}) if path.exists() else {}
    except (OSError, ValueError, AttributeError) as error:
        raise Refused(f"{path} cannot be read: {error}") from error
    unknown = set(own) - SETTINGS
    if unknown:
        raise Refused(f"unknown plan-batch settings in {path}: {', '.join(sorted(unknown))}")
    if not own.get("owner") or not own.get("number"):
        raise NoProject(f"no Project set: `plan-batch.owner` and `plan-batch.number` in {path} (`/flow:init` sets them)")
    target = own.get("target")
    if target is not None and (type(target) is not int or target < 1):
        raise Refused(f"`plan-batch.target` in {path} is {target!r}: a batch's size is a whole number of points above 0")
    return str(own["owner"]), str(own["number"]), target


class Project:
    """The Project as GitHub gives it, each part read once, when first asked for."""

    def __init__(self, owner: str, number: str, target: int | None = None, dry: bool = False):
        self.owner, self.number, self.target, self.dry = owner, number, target, dry
        self._board = self._refused = self._repository = None

    def board(self) -> dict:
        """The Project's id, fields and items, in row order. What GitHub refused once is
        not asked again."""
        if self._refused:
            raise self._refused
        if self._board is None:
            try:
                self._board = self._read_board()
            except Refused as refused:
                self._refused = refused
                raise
        return self._board

    def _read_board(self) -> dict:
        board, after = {"items": []}, None
        while True:
            page = read("api", "graphql", "-f", f"query={BOARD}", "-f", f"owner={self.owner}", "-F", f"number={self.number}",
                        *(("-f", f"after={after}") if after else ()))
            try:
                found = page["data"]["repositoryOwner"]["projectV2"]
                items = found["items"]
            except (KeyError, TypeError) as error:
                raise Refused(f"{self.owner} has no Project {self.number} that this account can read") from error
            board["id"] = found["id"]
            board["fields"] = {name: found[key] for name, key in (("Status", "status"), ("Batch", "batch")) if found.get(key)}
            for node in items["nodes"]:
                content = node.get("content") or {}
                labels = [label["name"] for label in (content.get("labels") or {}).get("nodes", [])]
                board["items"].append({
                    "id": node["id"], "status": (node.get("status") or {}).get("name"), "batch": (node.get("batch") or {}).get("text"),
                    "labels": labels, "title": content.get("title", ""),
                    "content": {"type": content.get("__typename"), "number": content.get("number"), "title": content.get("title", "")}})
            if not items["pageInfo"]["hasNextPage"]:
                return board
            after = items["pageInfo"]["endCursor"]

    @property
    def items(self) -> list[dict]:
        return self.board()["items"]

    @property
    def fields(self) -> dict:
        return self.board()["fields"]

    @property
    def id(self) -> str:
        return self.board()["id"]

    @property
    def repository(self) -> str:
        """`owner/name` of the checkout's repository, for the URL of what is added."""
        if self._repository is None:
            self._repository = read("repo", "view", "--json", "nameWithOwner")["nameWithOwner"]
        return self._repository

    def find(self, kind: str, number: int) -> dict | None:
        return next((item for item in self.items if item.get("content", {}).get("type") == kind
                     and item["content"].get("number") == number), None)

    def field(self, name: str) -> str:
        if name not in self.fields:
            raise Refused(f"the Project has no field {name} (`/flow:init` makes it)")
        return self.fields[name]["id"]

    def option(self, status: str) -> str:
        self.field("Status")
        found = next((option["id"] for option in self.fields["Status"].get("options", []) if option["name"] == status), None)
        if not found:
            raise Refused(f"the Project's Status has no option {status} (`/flow:init` makes it)")
        return found

    def write(self, *args: str) -> str:
        """Runs a command that writes, or with `--dry-run` prints it."""
        if self.dry:
            print("would run: gh " + " ".join(arg if re.fullmatch(r"[\w@%+=:,./-]+", arg) else "'" + arg + "'" for arg in args))
            return ""
        return gh(*args)

    def add(self, kind: str, number: int) -> str:
        """Adds an issue or a pull request of the repository; its item's id."""
        url = f"https://github.com/{self.repository}/{KINDS[kind]}/{number}"
        added = self.write("project", "item-add", self.number, "--owner", self.owner, "--url", url, "--format", "json")
        try:
            return "<new-item-id>" if self.dry else json.loads(added)["id"]
        except (ValueError, KeyError, TypeError) as error:
            raise Refused(f"gh project item-add gave no item id for {url}: {added.strip()[:200]}") from error

    def set_status(self, item: str, status: str) -> None:
        self.write("project", "item-edit", "--project-id", self.id, "--id", item,
                   "--field-id", self.field("Status"), "--single-select-option-id", self.option(status))

    def set_batch(self, item: str, batch: str) -> None:
        self.write("project", "item-edit", "--project-id", self.id, "--id", item, "--field-id", self.field("Batch"), "--text", batch)

    def move(self, item: str, after: str | None) -> None:
        """Puts the item in the row after another's, or in the first row."""
        if after:
            self.write("api", "graphql", "-f", f"query={MOVE}", "-f", f"p={self.id}", "-f", f"i={item}", "-f", f"a={after}")
        else:
            self.write("api", "graphql", "-f", f"query={MOVE_FIRST}", "-f", f"p={self.id}", "-f", f"i={item}")


def name(item: dict) -> str:
    content = item.get("content", {})
    if content.get("type") == "PullRequest":
        return f"PR #{content.get('number')}"
    return f"#{content['number']}" if content.get("number") else "(draft)"


def line(item: dict, labels: bool = False) -> str:
    tags = f"  [{', '.join(item.get('labels') or [])}]" if labels and item.get("labels") else ""
    return f"{name(item)}{tags}  {item.get('title') or item.get('content', {}).get('title', '')}"


def batch_of(items: list[dict]) -> str | None:
    """The batch's name: the Batch of the Queued items, else of the first row that holds
    one. `set` puts a batch in the first rows, and a name does not say which batch is the
    latest: `2026-01-18` given a day ahead sorts above the `2026-01-17.5` set after it."""
    queued = [item["batch"] for item in items if item.get("status") == "Queued" and item.get("batch")]
    return max(queued) if queued else next((item["batch"] for item in items if item.get("batch")), None)


def show_batch(project: Project) -> list[str]:
    batch = batch_of(project.items)
    if not batch:
        return ["No batch: no item holds a Batch."]
    rows = [item for item in project.items if item.get("batch") == batch]
    width = max(len(item.get("status") or "") for item in rows)
    return [f"Batch {batch}: {len(rows)} items, in row order", *(f"{item.get('status') or '':<{width}}  {line(item)}" for item in rows)]


def ended(project: Project, batch: str) -> str | None:
    """Why `batch` names a batch that has ended, or None. Its tag says so. Where no tag
    holds it, so do its items when one is Done and none is Queued, In progress or In review."""
    tags = read("api", f"repos/{project.repository}/git/matching-refs/tags/batch/{batch}") or []
    if any(tag.get("ref") == f"refs/tags/batch/{batch}" for tag in tags):
        return f"the tag batch/{batch} holds it"
    holders = [item for item in project.items if item.get("batch") == batch]
    done = [item for item in holders if item.get("status") == "Done"]
    if done and not any(item.get("status") in ("Queued", "In progress", "In review") for item in holders):
        return f"{name(done[0])} holds it, Done, and no item that holds it is still to run"
    return None


def show_next(project: Project) -> list[str]:
    pulls = read("pr", "list", "--state", "open", "--limit", "200", "--json", "number,headRefName")
    branches = {}
    for pull in pulls or []:
        match = BRANCH.match(pull.get("headRefName") or "")
        if match:
            branches.setdefault(int(match[1]), pull)
    for item in project.items:
        number = item.get("content", {}).get("number")
        if (item.get("status") in ("In progress", "In review") and item.get("content", {}).get("type") == "Issue"
                and "needs-owner" not in (item.get("labels") or []) and number in branches):
            pull = branches[number]
            return [f"Resume: {line(item)}", f"its PR #{pull['number']}, on {pull['headRefName']}"]
    queued = [item for item in project.items if item.get("status") == "Queued"]
    if not queued:
        return ["Nothing to resume, and no Queued item."]
    return ["Nothing to resume. Queued, in row order: the first that is ready is the next.", *map(line, queued)]


def checks(pull: dict) -> str:
    """A pull request's checks, counted by how they ended."""
    ends = Counter((check.get("conclusion") or check.get("state") or check.get("status") or "pending").lower()
                   for check in pull.get("statusCheckRollup") or [])
    return ", ".join(f"{count} {end}" for end, count in sorted(ends.items())) or "no check"


def points(item: dict) -> int:
    return next((WEIGHTS[label] for label in item.get("labels") or [] if label in WEIGHTS), NO_SIZE)


def show_board(project: Project) -> list[str]:
    out = []

    def part(title: str, lines) -> None:
        """One part of the board; `unknown` when GitHub did not give it."""
        try:
            rows = lines()
        except Refused as refused:
            rows = [f"unknown: {refused}"]
        out.extend(["", f"## {title}", *(rows or ["none"])])

    def by_status() -> list[str]:
        rows = []
        for status in STATUSES:
            held = [item for item in project.items if item.get("status") == status]
            if status == "Done":
                rows.append(f"Done: {len(held)}")
                continue
            rows += [f"{status}: {len(held)}", *(f"  {line(item, labels=True)}" + (f"  (Batch {item['batch']})" if item.get("batch") else "")
                                                  for item in held)]
        loose = [item for item in project.items if item.get("status") not in STATUSES]
        return rows + ([f"No Status: {len(loose)}", *(f"  {line(item, labels=True)}" for item in loose)] if loose else [])

    issues: list = []

    def needs_owner() -> list[str]:
        issues[:] = read("issue", "list", "--state", "open", "--limit", "500", "--json", "number,title,labels")
        return [f"#{issue['number']}  {issue['title']}" for issue in issues
                if "needs-owner" in [label["name"] for label in issue.get("labels", [])]]

    def off_the_project() -> list[str]:
        if not issues:
            issues[:] = read("issue", "list", "--state", "open", "--limit", "500", "--json", "number,title,labels")
        on = {item.get("content", {}).get("number") for item in project.items if item.get("content", {}).get("type") == "Issue"}
        return [f"#{issue['number']}  [{', '.join(label['name'] for label in issue.get('labels', []))}]  {issue['title']}"
                for issue in issues if issue["number"] not in on]

    pulls: list = []

    def dependabot() -> list[str]:
        pulls[:] = read("pr", "list", "--state", "open", "--limit", "200", "--json", "number,title,headRefName,author,statusCheckRollup")
        return [f"PR #{pull['number']}  {pull['title']}  ({checks(pull)})" for pull in pulls
                if "dependabot" in (pull.get("author") or {}).get("login", "")]

    def open_pulls() -> list[str]:
        if not pulls:
            pulls[:] = read("pr", "list", "--state", "open", "--limit", "200", "--json", "number,title,headRefName,author,statusCheckRollup")
        return [f"PR #{pull['number']}  {pull['headRefName']}  {pull['title']}  ({checks(pull)})" for pull in pulls
                if "dependabot" not in (pull.get("author") or {}).get("login", "")]

    def last_batches() -> list[str]:
        rows = [f"Target: {project.target} points (`plan-batch.target`)"] if project.target else []
        for batch in sorted({item["batch"] for item in project.items if item.get("batch")}, reverse=True)[:2]:
            held = [item for item in project.items if item.get("batch") == batch]
            sizes = Counter(label for item in held for label in item.get("labels") or [] if label.startswith("size:"))
            done = sum(points(item) for item in held if item.get("status") == "Done")  # one sent back to Ready keeps its Batch
            rows.append(f"Batch {batch}: {len(held)} items, {sum(map(points, held))} points, {done} of them Done" + (", " + ", ".join(f"{count} {size}" for size, count in sorted(sizes.items())) if sizes else ", no size label"))
        return rows

    def audits() -> list[str]:
        found = read("issue", "list", "--state", "all", "--label", "batch-audit", "--limit", "2", "--json", "number,title,state")
        return [f"#{issue['number']}  {issue['title']}  ({issue['state'].lower()})" for issue in found or []]

    part(f"The Project {project.owner}/{project.number}, by Status", by_status)
    part("needs-owner", needs_owner)
    part("Open issues not on the Project", off_the_project)
    part("Open Dependabot PRs", dependabot)
    part("Other open PRs", open_pulls)
    part("The last two batches", last_batches)
    part("The last two batch audits", audits)
    return out[1:]


def start(project: Project, issue: int) -> list[str]:
    project.option("In progress")  # refused before anything is written
    item = project.find("Issue", issue)
    project.set_status(item["id"] if item else project.add("Issue", issue), "In progress")
    return [f"#{issue}: In progress" + ("" if item else ", added to the Project")]


def back(project: Project, issue: int) -> list[str]:
    item = project.find("Issue", issue)
    if not item:
        raise Refused(f"#{issue} is not on the Project {project.owner}/{project.number}")
    project.set_status(item["id"], "Ready")
    return [f"#{issue}: back to Ready"]


def slice_after(project: Project, issue: int, parent: int) -> list[str]:
    above = project.find("Issue", parent)
    if not above:
        raise Refused(f"the parent #{parent} is not on the Project {project.owner}/{project.number}")
    if not above.get("batch"):
        return [f"#{issue} is not Queued: its parent #{parent} holds no Batch, so it is in no batch."]
    project.field("Batch"), project.option("Queued")  # refused before anything is written
    item = project.find("Issue", issue)
    ident = item["id"] if item else project.add("Issue", issue)
    project.set_status(ident, "Queued")
    project.set_batch(ident, above["batch"])
    project.move(ident, above["id"])
    return [f"#{issue}: Queued, Batch {above['batch']}, right after #{parent}"]


def set_batch(project: Project, batch: str, refs: list[str]) -> list[str]:
    if not BATCH.fullmatch(batch):
        raise Refused(f"{batch!r} is no batch date: `2026-01-31`, or `2026-01-31.2` for a second batch that day")
    wanted = []
    for ref in refs:
        match = ITEM.fullmatch(ref)
        if not match:
            raise Refused(f"{ref!r} is no item: an issue's number (`123`) or a pull request's (`pr:45`)")
        wanted.append(("Issue", int(match[1])) if match[1] else ("PullRequest", int(match[2])))
    twice = [f"{'pr:' if kind == 'PullRequest' else '#'}{number}" for (kind, number), count in Counter(wanted).items() if count > 1]
    if twice:
        raise Refused(f"named twice: {', '.join(twice)}")
    project.field("Batch"), project.option("Queued"), project.option("Ready")  # refused before anything is written
    found = [project.find(kind, number) for kind, number in wanted]
    why = ended(project, batch)
    if why:
        raise Refused(f"Batch {batch} names a batch that has ended: {why}. Give this batch a name no batch holds, "
                      "as `2026-01-31.2` for a second batch that day")
    held = {item["id"] for item in found if item}
    back = [item for item in project.items if item.get("status") == "Queued" and item["id"] not in held]
    above = None
    for row, ((kind, number), item) in enumerate(zip(wanted, found), 1):
        ident = item["id"] if item else project.add(kind, number)
        project.set_batch(ident, batch)
        project.set_status(ident, "Queued")
        project.move(ident, above)
        above = ident
        print(f"{'PR #' if kind == 'PullRequest' else '#'}{number}: Batch {batch}, Queued, row {row}" + ("" if item else ", added to the Project"))
    for item in back:
        project.set_status(item["id"], "Ready")
        print(f"{name(item)}: back to Ready, the batch before left it Queued")
    return [f"Batch {batch}: {len(wanted)} items set."]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="project.py", description="Reads and moves the items of the project's GitHub Project.")
    kinds = parser.add_subparsers(dest="kind", required=True)
    for kind, text in (("board", "where the Project stands"), ("next", "the item to resume, else the Queued ones")):
        kinds.add_parser(kind, help=text)
    zero = kinds.add_parser("batch", help="the batch, in row order")
    zero.add_argument("--name", action="store_true", help="the batch's Batch alone, or nothing")
    one = kinds.add_parser("start", help="an issue's Status becomes In progress")
    one.add_argument("issue", type=int, metavar="<issue>")
    four = kinds.add_parser("back", help="an issue's Status becomes Ready")
    four.add_argument("issue", type=int, metavar="<issue>")
    two = kinds.add_parser("slice", help="a slice is Queued right after its parent")
    two.add_argument("issue", type=int, metavar="<slice>")
    two.add_argument("parent", type=int, metavar="<parent>")
    three = kinds.add_parser("set", help="the batch the owner approved")
    three.add_argument("batch", metavar="<batch>")
    three.add_argument("items", nargs="+", metavar="<item>")
    for writer in (one, two, three, four):
        writer.add_argument("--dry-run", action="store_true", help="print each command that would write, and run none")
    args = parser.parse_args(argv)
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        root = Path(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else Path.cwd()
        try:
            project = Project(*settings(root), dry=getattr(args, "dry_run", False))
        except NoProject:
            if args.kind == "batch" and args.name:
                return 0
            raise
        if args.kind == "board":
            lines = show_board(project)
        elif args.kind == "batch" and args.name:
            lines = [batch_of(project.items)] if batch_of(project.items) else []
        elif args.kind == "batch":
            lines = show_batch(project)
        elif args.kind == "next":
            lines = show_next(project)
        elif args.kind == "start":
            lines = start(project, args.issue)
        elif args.kind == "back":
            lines = back(project, args.issue)
        elif args.kind == "slice":
            lines = slice_after(project, args.issue, args.parent)
        else:
            lines = set_batch(project, args.batch, args.items)
    except Refused as refused:
        print(f"project: {refused}", file=sys.stderr)
        return 1
    if lines:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())

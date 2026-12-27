"""Tests for flow's project.py — the Project's items read and moved by one script — run with
`python3 -m unittest discover -s tests`. `gh` is a stand-in that records each call: no test
talks to GitHub, and every command that writes is asserted whole."""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/flow/scripts/project.py"
SPEC = importlib.util.spec_from_file_location("project", SCRIPT)
project = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(project)

FIELDS = {
    "status": {"id": "F_status", "options": [{"id": f"O_{name.lower().replace(' ', '_')}", "name": name} for name in project.STATUSES]},
    "batch": {"id": "F_batch"},
}
PAGE = 4  # the stand-in's page, so that the items of a test come in two pages


def item(ident, number, status, batch=None, labels=(), kind="Issue", title=None):
    found = {"id": ident, "status": status, "labels": list(labels), "title": title or f"Title of {number}",
             "content": {"type": kind, "number": number, "title": title or f"Title of {number}", "repository": "acme/shop"}}
    return found | ({"batch": batch} if batch else {})


ITEMS = [
    item("I_10", 10, "Done", "2026-01-10", ["size:S"]),
    item("I_20", 20, "In review", "2026-01-17", ["feature", "size:M"]),
    item("I_21", 21, "Queued", "2026-01-17", ["bug", "size:S"]),
    item("I_45", 45, "Queued", "2026-01-17", kind="PullRequest", title="bump the actions group"),
    item("I_22", 22, "Queued", "2026-01-17", ["task"]),
    item("I_30", 30, "Ready", labels=["feature", "needs-owner"]),
    item("I_31", 31, "Inbox"),
]
PULLS = [
    {"number": 50, "headRefName": "feat/20-refund", "title": "feat: refund", "author": {"login": "acme-dev"},
     "statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}, {"status": "IN_PROGRESS", "conclusion": ""}]},
    {"number": 45, "headRefName": "dependabot/github_actions/all", "title": "bump the actions group",
     "author": {"login": "app/dependabot"}, "statusCheckRollup": [{"state": "SUCCESS"}]},
]
ISSUES = [
    {"number": 30, "title": "Title of 30", "labels": [{"name": "feature"}, {"name": "needs-owner"}]},
    {"number": 31, "title": "Title of 31", "labels": []},
    {"number": 40, "title": "A new idea", "labels": [{"name": "feature"}]},
]
WRITES = (("project", "item-edit"), ("project", "item-add"))


def node(entry):
    """An item as GitHub's GraphQL gives it to the script's query."""
    content = entry["content"]
    return {"id": entry["id"], "status": {"name": entry["status"]} if entry.get("status") else None,
            "batch": {"text": entry["batch"]} if entry.get("batch") else None,
            "content": {"__typename": content["type"], "number": content["number"], "title": content["title"],
                        "labels": {"nodes": [{"name": label} for label in entry["labels"]]}}}


class Gh:
    """Stands in for `gh`: answers each read from what the test holds, records every call."""

    def __init__(self, items=None, fail=None, tags=()):
        self.items, self.fail, self.calls, self.tags = ITEMS if items is None else items, fail, [], tags

    def __call__(self, *args):
        self.calls.append(args)
        if self.fail and self.fail(args):
            raise project.Refused(f"{project.told(args)} failed: boom")
        if args[:4] == ("api", "graphql", "-f", f"query={project.BOARD}"):
            if self.items == "no project":
                return json.dumps({"data": {"repositoryOwner": {"projectV2": None}}})
            start = int(args[-1].removeprefix("after=")) if args[-1].startswith("after=") else 0
            more = start + PAGE < len(self.items)
            return json.dumps({"data": {"repositoryOwner": {"projectV2": {"id": "P_1", **FIELDS, "items": {
                "pageInfo": {"hasNextPage": more, "endCursor": str(start + PAGE) if more else None},
                "nodes": [node(entry) for entry in self.items[start:start + PAGE]]}}}}})
        if args[:2] == ("repo", "view"):
            return json.dumps({"nameWithOwner": "acme/shop"})
        if args[0] == "api" and args[1].startswith("repos/acme/shop/git/matching-refs/tags/"):
            prefix = args[1].removeprefix("repos/acme/shop/git/matching-refs/")
            return json.dumps([{"ref": f"refs/tags/{tag}"} for tag in self.tags if f"tags/{tag}".startswith(prefix)])
        if args[:2] == ("project", "item-add"):
            return json.dumps({"id": "I_new"})
        if args[:2] == ("pr", "list"):
            return json.dumps(PULLS)
        if args[:2] == ("issue", "list"):
            audits = [{"number": 90, "title": "Batch 2026-01-10", "state": "CLOSED"}]
            return json.dumps(audits if "batch-audit" in args else ISSUES)
        return ""

    @property
    def writes(self):
        return [call for call in self.calls if call[:2] in WRITES or call[:3] == ("api", "graphql", "-f") and call[3].startswith("query=mutation")]


def status(ident, option):
    return ("project", "item-edit", "--project-id", "P_1", "--id", ident, "--field-id", "F_status", "--single-select-option-id", option)


def batch(ident, date):
    return ("project", "item-edit", "--project-id", "P_1", "--id", ident, "--field-id", "F_batch", "--text", date)


def after(ident, above):
    return ("api", "graphql", "-f", f"query={project.MOVE}", "-f", "p=P_1", "-f", f"i={ident}", "-f", f"a={above}")


def first(ident):
    return ("api", "graphql", "-f", f"query={project.MOVE_FIRST}", "-f", "p=P_1", "-f", f"i={ident}")


class Board(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.settings({"plan-batch": {"owner": "acme", "number": 7, "workflow": "docs/workflow.md"}})
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.top)  # no git checkout: the settings are read from the working directory
        self.use(Gh())

    def settings(self, content):
        (self.top / ".claude").mkdir(exist_ok=True)
        (self.top / ".claude/daneel.json").write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def use(self, gh):
        self.gh = gh
        patch = unittest.mock.patch.object(project, "gh", gh)
        patch.start()
        self.addCleanup(patch.stop)

    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = project.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def done(self, *args):
        code, out, err = self.run_it(*args)
        self.assertEqual((code, err), (0, ""))
        return out

    def refused(self, *args):
        code, out, err = self.run_it(*args)
        self.assertEqual(code, 1, out)
        return err


class NoRealGitHub(Board):
    def test_the_script_s_own_gh_is_never_reached(self):
        self.done("batch")
        self.assertIs(project.gh, self.gh)

    def test_the_project_is_read_by_one_query_a_page_with_the_owner_and_the_number_of_the_settings(self):
        self.done("start", "22")  # the seventh item's neighbour: on the second page
        read = ("api", "graphql", "-f", f"query={project.BOARD}", "-f", "owner=acme", "-F", "number=7")
        self.assertEqual(self.gh.calls[:2], [read, (*read, "-f", "after=4")])
        self.assertEqual(len(self.gh.calls), 3)  # two pages, then the one command that writes

    def test_the_query_asks_for_no_more_than_the_commands_read(self):
        self.assertTrue(project.BOARD.startswith("query("))
        self.assertIn("items(first:100,after:$after)", project.BOARD)
        self.assertNotIn("fieldValues(", project.BOARD)  # every field of every item is what makes a read dear
        self.assertNotIn("mutation", project.BOARD)

    def test_a_project_the_account_cannot_read_is_refused(self):
        self.use(Gh(items="no project"))
        self.assertEqual(self.refused("batch"), "project: acme has no Project 7 that this account can read\n")


class Start(Board):
    def test_the_issue_s_status_becomes_in_progress_by_one_command(self):
        self.assertEqual(self.done("start", "21"), "#21: In progress\n")
        self.assertEqual(self.gh.writes, [status("I_21", "O_in_progress")])

    def test_an_issue_that_is_not_on_the_project_is_added_first(self):
        self.assertEqual(self.done("start", "40"), "#40: In progress, added to the Project\n")
        self.assertEqual(self.gh.writes, [
            ("project", "item-add", "7", "--owner", "acme", "--url", "https://github.com/acme/shop/issues/40", "--format", "json"),
            status("I_new", "O_in_progress")])

    def test_an_issue_github_does_not_add_is_refused(self):
        self.use(Gh(fail=lambda args: args[:2] == ("project", "item-add")))
        self.assertEqual(self.refused("start", "99"), "project: gh project item-add 7 failed: boom\n")
        self.assertEqual(len(self.gh.writes), 1)


class Back(Board):
    def test_the_issue_s_status_becomes_ready_by_one_command(self):
        self.assertEqual(self.done("back", "21"), "#21: back to Ready\n")
        self.assertEqual(self.gh.writes, [status("I_21", "O_ready")])

    def test_an_issue_that_is_not_on_the_project_is_refused_and_nothing_is_written(self):
        self.assertEqual(self.refused("back", "40"), "project: #40 is not on the Project acme/7\n")
        self.assertEqual(self.gh.writes, [])

    def test_with_dry_run_it_prints_the_command_and_runs_none(self):
        self.assertEqual(self.done("back", "21", "--dry-run").splitlines(), [
            "would run: gh project item-edit --project-id P_1 --id I_21 --field-id F_status --single-select-option-id O_ready",
            "#21: back to Ready"])
        self.assertEqual(self.gh.writes, [])


class Slice(Board):
    def test_a_slice_already_on_the_project_is_queued_in_its_parent_s_batch_right_after_it(self):
        self.assertEqual(self.done("slice", "31", "20"), "#31: Queued, Batch 2026-01-17, right after #20\n")
        self.assertEqual(self.gh.writes, [status("I_31", "O_queued"), batch("I_31", "2026-01-17"), after("I_31", "I_20")])

    def test_a_slice_that_is_not_on_the_project_is_added_first_by_its_issue_s_url(self):
        self.done("slice", "40", "20")
        self.assertEqual(self.gh.writes, [
            ("project", "item-add", "7", "--owner", "acme", "--url", "https://github.com/acme/shop/issues/40", "--format", "json"),
            status("I_new", "O_queued"), batch("I_new", "2026-01-17"), after("I_new", "I_20")])

    def test_a_parent_off_the_project_is_refused_before_anything_is_written(self):
        self.assertEqual(self.refused("slice", "40", "99"), "project: the parent #99 is not on the Project acme/7\n")
        self.assertEqual(self.gh.writes, [])

    def test_a_parent_in_no_batch_leaves_its_slice_as_it_is_and_says_so(self):
        self.assertEqual(self.done("slice", "40", "30"), "#40 is not Queued: its parent #30 holds no Batch, so it is in no batch.\n")
        self.assertEqual(self.gh.writes, [])


class SetBatch(Board):
    def test_each_item_gets_the_batch_and_queued_in_the_order_given_and_the_rest_goes_back_to_ready(self):
        out = self.done("set", "2026-01-24", "#30", "22", "pr:45")
        self.assertEqual(self.gh.writes, [
            batch("I_30", "2026-01-24"), status("I_30", "O_queued"), first("I_30"),
            batch("I_22", "2026-01-24"), status("I_22", "O_queued"), after("I_22", "I_30"),
            batch("I_45", "2026-01-24"), status("I_45", "O_queued"), after("I_45", "I_22"),
            status("I_21", "O_ready"),  # Queued by the batch before, and not in this one
        ])
        self.assertEqual(out, "#30: Batch 2026-01-24, Queued, row 1\n#22: Batch 2026-01-24, Queued, row 2\n"
                              "PR #45: Batch 2026-01-24, Queued, row 3\n#21: back to Ready, the batch before left it Queued\n"
                              "Batch 2026-01-24: 3 items set.\n")

    def test_a_second_batch_of_a_day_takes_a_number_or_a_letter(self):
        for date in ("2026-01-24.2", "2026-01-24b"):
            self.use(Gh())
            self.done("set", date, "22")
            self.assertEqual(self.gh.writes[0], batch("I_22", date))

    def test_an_item_that_is_not_on_the_project_is_added_an_issue_or_a_pull_request(self):
        self.done("set", "2026-01-24b", "40", "pr:60")
        self.assertEqual(self.gh.writes[0], ("project", "item-add", "7", "--owner", "acme", "--url", "https://github.com/acme/shop/issues/40", "--format", "json"))
        self.assertEqual(self.gh.writes[4], ("project", "item-add", "7", "--owner", "acme", "--url", "https://github.com/acme/shop/pull/60", "--format", "json"))
        self.assertEqual(self.gh.writes[1:4], [batch("I_new", "2026-01-24b"), status("I_new", "O_queued"), first("I_new")])

    def test_what_is_in_progress_or_in_review_is_left_as_it_is(self):
        self.done("set", "2026-01-24", "22")
        self.assertNotIn("I_20", [call[call.index("--id") + 1] for call in self.gh.writes if "--id" in call])

    def test_nothing_is_written_until_every_item_and_the_date_read_right(self):
        for args, why in ((("tomorrow", "22"), "'tomorrow' is no batch date"), (("2026-01-24", "22", "x1"), "'x1' is no item"),
                          (("2026-01-24", "22", "#22"), "named twice: #22"), (("2026-01-24", "pr:45", "PR:45"), "named twice: pr:45")):
            self.assertIn(why, self.refused("set", *args))
        self.assertEqual(self.gh.writes, [])

    def test_a_batch_a_tag_holds_has_ended_and_its_name_is_refused(self):
        self.use(Gh(tags=("batch/2026-01-24", "batch/2026-01-24.2")))
        self.assertEqual(self.refused("set", "2026-01-24", "22"),
                         "project: Batch 2026-01-24 names a batch that has ended: the tag batch/2026-01-24 holds it. "
                         "Give this batch a name no batch holds, as `2026-01-31.2` for a second batch that day\n")
        self.assertEqual(self.gh.writes, [])
        self.assertIn(("api", "repos/acme/shop/git/matching-refs/tags/batch/2026-01-24"), self.gh.calls)

    def test_a_tag_of_a_longer_name_does_not_hold_the_batch(self):
        self.use(Gh(tags=("batch/2026-01-24.2",)))  # GitHub answers by prefix: `.2` is another batch
        self.done("set", "2026-01-24", "22")
        self.assertEqual(self.gh.writes[0], batch("I_22", "2026-01-24"))

    def test_a_name_only_done_items_outside_the_list_hold_is_an_ended_batch_s(self):
        self.assertEqual(self.refused("set", "2026-01-10", "22"),
                         "project: Batch 2026-01-10 names a batch that has ended: #10 holds it, Done, and no item that holds it is still to run. "
                         "Give this batch a name no batch holds, as `2026-01-31.2` for a second batch that day\n")
        self.assertEqual(self.gh.writes, [])

    def test_a_batch_under_way_is_set_again_under_its_name_beside_what_it_shipped(self):
        shipped = [item("I_19", 19, "Done", "2026-01-17"), *ITEMS]
        self.use(Gh(items=shipped))
        self.done("set", "2026-01-17", "22", "30")  # 22 holds the name already: the same batch, planned again
        self.assertEqual(self.gh.writes[0], batch("I_22", "2026-01-17"))

    def test_a_batch_under_way_is_set_again_with_none_of_the_items_that_hold_its_name(self):
        shipped = [item("I_19", 19, "Done", "2026-01-17"), *ITEMS]
        for left in ("Queued", "In progress", "In review"):
            self.use(Gh(items=[entry | {"status": left} if entry["id"] == "I_21" else entry for entry in shipped
                               if entry["id"] in ("I_19", "I_21", "I_30", "I_31")]))
            self.done("set", "2026-01-17", "30", "31")  # 21 still holds the name and is not Done: the batch has not ended
            self.assertEqual(self.gh.writes[0], batch("I_30", "2026-01-17"), left)

    def test_an_item_sent_back_to_ready_does_not_keep_its_batch_under_way(self):
        self.use(Gh(items=[item("I_19", 19, "Done", "2026-01-17"), item("I_21", 21, "Ready", "2026-01-17")]))
        self.assertIn("names a batch that has ended: #19 holds it, Done", self.refused("set", "2026-01-17", "21"))
        self.assertEqual(self.gh.writes, [])

    def test_a_write_that_fails_stops_there_and_what_was_done_is_printed(self):
        self.use(Gh(fail=lambda args: args[:2] == ("api", "graphql") and "i=I_22" in args))
        code, out, err = self.run_it("set", "2026-01-24", "30", "22", "21")
        self.assertEqual(code, 1)
        self.assertEqual(out, "#30: Batch 2026-01-24, Queued, row 1\n")
        self.assertEqual(err, "project: gh api graphql (the move of item I_22) failed: boom\n")
        self.assertEqual(len(self.gh.writes), 6)  # the first item's three, then two of the second and the one that failed


class DryRun(Board):
    def test_it_reads_as_usual_prints_each_command_that_would_write_and_runs_none(self):
        out = self.done("slice", "40", "20", "--dry-run")
        self.assertEqual(self.gh.writes, [])
        self.assertEqual(out.splitlines(), [
            "would run: gh project item-add 7 --owner acme --url https://github.com/acme/shop/issues/40 --format json",
            "would run: gh project item-edit --project-id P_1 --id '<new-item-id>' --field-id F_status --single-select-option-id O_queued",
            "would run: gh project item-edit --project-id P_1 --id '<new-item-id>' --field-id F_batch --text 2026-01-17",
            f"would run: gh api graphql -f 'query={project.MOVE}' -f p=P_1 -f 'i=<new-item-id>' -f a=I_20",
            "#40: Queued, Batch 2026-01-17, right after #20"])

    def test_start_and_set_take_it_too(self):
        self.assertIn("would run: gh project item-edit", self.done("start", "21", "--dry-run"))
        self.assertIn("would run: gh api graphql", self.done("set", "2026-01-24", "22", "--dry-run"))
        self.assertEqual(self.gh.writes, [])


class TheBatch(Board):
    def test_it_is_every_item_of_the_queued_items_batch_in_row_order_with_its_status(self):
        self.assertEqual(self.done("batch"), "Batch 2026-01-17: 4 items, in row order\n"
                                             "In review  #20  Title of 20\nQueued     #21  Title of 21\n"
                                             "Queued     PR #45  bump the actions group\nQueued     #22  Title of 22\n")

    def test_with_none_queued_it_is_the_batch_of_the_first_row_that_holds_one_and_with_no_batch_it_says_so(self):
        """`set` puts a batch in the first rows. A name does not say which batch is the
        latest: one given a day ahead sorts above the batch set after it (#382)."""
        self.use(Gh(items=[item("I_31", 31, "Inbox"), item("I_22", 22, "Done", "2026-01-17.5"), item("I_21", 21, "In review", "2026-01-17.5"),
                           item("I_10", 10, "Done", "2026-01-18")]))
        self.assertTrue(self.done("batch").startswith("Batch 2026-01-17.5: 2 items"))
        self.assertEqual(self.done("batch", "--name"), "2026-01-17.5\n")
        self.use(Gh(items=[item("I_31", 31, "Inbox")]))
        self.assertEqual(self.done("batch"), "No batch: no item holds a Batch.\n")

    def test_with_name_it_is_the_batch_alone_for_the_script_that_tags_its_end(self):
        self.assertEqual(self.done("batch", "--name"), "2026-01-17\n")
        self.use(Gh(items=[item("I_31", 31, "Inbox")]))
        self.assertEqual(self.done("batch", "--name"), "")

    def test_with_name_a_project_that_sets_no_project_has_no_batch_and_any_other_fault_is_refused(self):
        self.settings({})
        self.assertEqual(self.done("batch", "--name"), "")
        self.assertIn("no Project set", self.refused("batch"))
        self.settings({"plan-batch": {"owner": "acme", "number": 7, "colour": "red"}})
        self.assertIn("unknown plan-batch settings", self.refused("batch", "--name"))
        self.settings({"plan-batch": {"owner": "acme", "number": 7}})
        self.use(Gh(items="no project"))
        self.assertIn("has no Project 7", self.refused("batch", "--name"))

    def test_it_writes_nothing(self):
        self.done("batch")
        self.assertEqual(self.gh.writes, [])


class TheNext(Board):
    def test_an_issue_in_review_with_an_open_pr_on_its_branch_resumes(self):
        self.assertEqual(self.done("next"), "Resume: #20  Title of 20\nits PR #50, on feat/20-refund\n")
        self.assertIn(("pr", "list", "--state", "open", "--limit", "200", "--json", "number,headRefName"), self.gh.calls)

    def test_one_that_waits_on_the_owner_or_has_no_open_pr_does_not_and_the_queued_follow_in_row_order(self):
        for items in ([entry | {"labels": ["needs-owner"]} if entry["id"] == "I_20" else entry for entry in ITEMS],
                      [entry | {"content": entry["content"] | {"number": 23}} if entry["id"] == "I_20" else entry for entry in ITEMS]):
            self.use(Gh(items=items))
            self.assertEqual(self.done("next"), "Nothing to resume. Queued, in row order: the first that is ready is the next.\n"
                                                "#21  Title of 21\nPR #45  bump the actions group\n#22  Title of 22\n")

    def test_a_dependabot_pr_does_not_resume_and_an_empty_queue_says_so(self):
        items = [item("I_45", 45, "In review", "2026-01-17", kind="PullRequest")]
        self.use(Gh(items=items))
        self.assertEqual(self.done("next"), "Nothing to resume, and no Queued item.\n")


class TheBoard(Board):
    def test_it_shows_each_part_plan_batch_reads(self):
        out = self.done("board")
        self.assertIn("## The Project acme/7, by Status\nInbox: 1\n  #31  Title of 31\nReady: 1\n  #30  [feature, needs-owner]  Title of 30\n", out)
        self.assertIn("Queued: 3\n  #21  [bug, size:S]  Title of 21  (Batch 2026-01-17)\n", out)
        self.assertIn("\nDone: 1\n", out)
        self.assertNotIn("Title of 10", out)  # what is done is counted, not listed
        self.assertIn("## needs-owner\n#30  Title of 30\n", out)
        self.assertIn("## Open issues not on the Project\n#40  [feature]  A new idea\n", out)
        self.assertIn("## Open Dependabot PRs\nPR #45  bump the actions group  (1 success)\n", out)
        self.assertIn("## Other open PRs\nPR #50  feat/20-refund  feat: refund  (1 failure, 1 in_progress, 1 success)\n", out)
        self.assertIn("## The last two batches\nBatch 2026-01-17: 4 items, 7 points, 0 of them Done, 1 size:M, 1 size:S\nBatch 2026-01-10: 1 items, 1 points, 1 of them Done, 1 size:S\n", out)
        self.assertIn("## The last two batch audits\n#90  Batch 2026-01-10  (closed)\n", out)
        self.assertEqual(self.gh.writes, [])

    def test_a_batch_s_target_is_shown_beside_the_last_batches(self):
        self.assertNotIn("Target", self.done("board"))
        self.settings({"plan-batch": {"owner": "acme", "number": 7, "target": 25}})
        self.assertIn("## The last two batches\nTarget: 25 points (`plan-batch.target`)\nBatch 2026-01-17: 4 items, 7 points", self.done("board"))

    def test_a_part_github_did_not_give_is_unknown_never_none(self):
        self.use(Gh(fail=lambda args: args[:2] == ("pr", "list")))
        out = self.done("board")
        self.assertIn("## Open Dependabot PRs\nunknown: gh pr list --state failed: boom\n", out)
        self.assertIn("## Other open PRs\nunknown: gh pr list --state failed: boom\n", out)
        self.assertIn("## needs-owner\n#30  Title of 30\n", out)

    def test_a_project_github_refused_is_asked_once_and_each_of_its_parts_is_unknown(self):
        self.use(Gh(fail=lambda args: args[:2] == ("api", "graphql")))
        out = self.done("board")
        self.assertEqual(out.count("unknown: gh api graphql (the read of the Project) failed: boom"), 3)  # by Status, not on the Project, the batches
        self.assertEqual(len([call for call in self.gh.calls if call[:2] == ("api", "graphql")]), 1)
        self.assertIn("## needs-owner\n#30  Title of 30\n", out)

    def test_an_empty_part_says_none(self):
        self.use(Gh(items=[item("I_40", 40, "Inbox"), *ITEMS]))
        self.assertIn("## Open issues not on the Project\nnone\n", self.done("board"))


class WhatGhSays(unittest.TestCase):
    def test_a_failed_call_is_refused_with_the_first_line_gh_said(self):
        answer = unittest.mock.Mock(returncode=1, stdout="", stderr="GraphQL: no such project\nSecond line\n")
        with unittest.mock.patch.object(project.shutil, "which", return_value="/usr/bin/gh"), \
                unittest.mock.patch.object(project.subprocess, "run", return_value=answer) as run:
            with self.assertRaises(project.Refused) as refused:
                project.gh("project", "item-edit", "--id", "I_1")
        self.assertEqual(str(refused.exception), "gh project item-edit --id failed: GraphQL: no such project")
        self.assertEqual(run.call_args.args[0], ["gh", "project", "item-edit", "--id", "I_1"])

    def test_a_failed_query_is_named_by_what_it_does(self):
        answer = unittest.mock.Mock(returncode=1, stdout="", stderr="GraphQL: rate limit exceeded\n")
        with unittest.mock.patch.object(project.shutil, "which", return_value="/usr/bin/gh"), \
                unittest.mock.patch.object(project.subprocess, "run", return_value=answer):
            with self.assertRaises(project.Refused) as refused:
                project.gh("api", "graphql", "-f", f"query={project.BOARD}", "-f", "owner=acme", "-F", "number=7")
        self.assertEqual(str(refused.exception), "gh api graphql (the read of the Project) failed: GraphQL: rate limit exceeded")

    def test_without_gh_it_refuses(self):
        with unittest.mock.patch.object(project.shutil, "which", return_value=None):
            with self.assertRaises(project.Refused) as refused:
                project.gh("repo", "view")
        self.assertIn("gh) is not installed", str(refused.exception))


class Settings(Board):
    def test_without_the_project_s_owner_or_number_it_refuses_and_names_the_keys(self):
        for content in ({}, {"plan-batch": {"owner": "acme"}}, {"plan-batch": {"number": 7}}):
            self.settings(content)
            self.assertIn("no Project set: `plan-batch.owner` and `plan-batch.number`", self.refused("batch"))
        (self.top / ".claude/daneel.json").unlink()
        self.assertIn("no Project set", self.refused("batch"))
        self.assertEqual(self.gh.calls, [])

    def test_a_key_no_piece_reads_is_refused(self):
        self.settings({"plan-batch": {"owner": "acme", "number": 7, "board": "main"}})
        self.assertIn("unknown plan-batch settings in", self.refused("batch"))
        self.assertIn(": board\n", self.refused("batch"))

    def test_a_target_that_is_no_number_of_points_is_refused(self):
        for target in (0, -1, "25", 2.5, True):
            self.settings({"plan-batch": {"owner": "acme", "number": 7, "target": target}})
            self.assertIn("a whole number of points above 0", self.refused("board"))

    def test_the_points_are_those_of_the_backlog(self):
        spec = importlib.util.spec_from_file_location("backlog", ROOT / "plugins/flow/skills/backlog/scripts/backlog.py")
        backlog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(backlog)
        self.assertEqual((project.WEIGHTS, project.NO_SIZE), (backlog.SIZE_WEIGHTS, backlog.UNSIZED_WEIGHT))

    def test_a_file_that_is_no_json_is_refused(self):
        self.settings("{not json")
        self.assertIn("cannot be read", self.refused("batch"))

    def test_a_field_or_an_option_the_project_lacks_is_refused_before_anything_is_written(self):
        with unittest.mock.patch.dict(FIELDS, {"batch": None}):
            self.assertIn("the Project has no field Batch (`/flow:init` makes it)", self.refused("set", "2026-01-24", "22"))
            self.assertIn("the Project has no field Batch", self.refused("slice", "31", "20"))
        self.assertEqual(self.gh.writes, [])

    def test_a_missing_argument_is_a_usage_error(self):
        with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stderr(io.StringIO()):
            project.main(["set", "2026-01-24"])
        self.assertEqual(stopped.exception.code, 2)


class TheLink(unittest.TestCase):
    """`app` depends on `flow` and reaches the script through a link in its own folder."""

    def test_app_s_script_is_a_link_to_flow_s(self):
        link = ROOT / "plugins/app/scripts/project.py"
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), "../../flow/scripts/project.py")
        self.assertEqual(link.resolve(), SCRIPT)


if __name__ == "__main__":
    unittest.main()

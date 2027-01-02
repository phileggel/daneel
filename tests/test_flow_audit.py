"""Tests for the flow-audit skill's script — run with `python3 -m unittest discover -s tests`."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

SPEC = importlib.util.spec_from_file_location(
    "flow_audit", Path(__file__).resolve().parents[1] / "plugins/flow/skills/flow-audit/scripts/flow-audit.py"
)
flow_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(flow_audit)

SINCE = flow_audit.parse_moment("2026-10-03T22:00:00Z")
UNTIL = flow_audit.parse_moment("2026-10-05T00:00:00Z")


def pull_request(
    number, title, created, merged=None, closed=None, additions=10, branch=None
):
    return {
        "number": number,
        "title": title,
        "createdAt": created,
        "mergedAt": merged,
        "closedAt": closed or merged,
        "additions": additions,
        "headRefName": branch or f"branch-{number}",
    }


def run(workflow, branch, sha, conclusion, started, updated, event="pull_request"):
    return {
        "workflowName": workflow,
        "headBranch": branch,
        "headSha": sha,
        "conclusion": conclusion,
        "event": event,
        "createdAt": started,
        "startedAt": started,
        "updatedAt": updated,
    }


PULL_REQUESTS = [
    # Merged before the window: not counted.
    pull_request(
        90, "fix: before", "2026-10-03T20:00:00Z", merged="2026-10-03T21:00:00Z"
    ),
    pull_request(
        101, "feat: one", "2026-10-04T08:00:00Z", merged="2026-10-04T08:10:00Z"
    ),
    pull_request(
        102,
        "fix: two",
        "2026-10-04T09:00:00Z",
        merged="2026-10-04T09:30:00Z",
        additions=40,
    ),
    pull_request(
        103,
        "Docs without a type",
        "2026-10-04T10:00:00Z",
        merged="2026-10-04T11:20:00Z",
    ),
    # Closed in the window without merging.
    pull_request(
        104, "docs: redone", "2026-10-04T12:00:00Z", closed="2026-10-04T12:30:00Z"
    ),
    # Still open.
    pull_request(105, "feat: open", "2026-10-04T13:00:00Z", closed=None),
]

RUNS = [
    # Branch 101: one round, green.
    run(
        "Quality",
        "branch-101",
        "a1",
        "success",
        "2026-10-04T08:01:00Z",
        "2026-10-04T08:04:00Z",
    ),
    run(
        "E2E",
        "branch-101",
        "a1",
        "success",
        "2026-10-04T08:01:00Z",
        "2026-10-04T08:06:00Z",
    ),
    # Branch 102: two rounds, the first red on review.
    run(
        "Quality",
        "branch-102",
        "b1",
        "success",
        "2026-10-04T09:01:00Z",
        "2026-10-04T09:06:00Z",
    ),
    run(
        "Review",
        "branch-102",
        "b1",
        "failure",
        "2026-10-04T09:01:00Z",
        "2026-10-04T09:03:00Z",
    ),
    run(
        "Quality",
        "branch-102",
        "b2",
        "success",
        "2026-10-04T09:15:00Z",
        "2026-10-04T09:19:00Z",
    ),
    run(
        "Review",
        "branch-102",
        "b2",
        "success",
        "2026-10-04T09:15:00Z",
        "2026-10-04T09:17:00Z",
    ),
    # Not a pull request's run, and a branch outside the window: neither is counted.
    run(
        "Quality",
        "main",
        "m1",
        "failure",
        "2026-10-04T09:40:00Z",
        "2026-10-04T09:44:00Z",
        "push",
    ),
    run(
        "Quality",
        "branch-90",
        "z1",
        "failure",
        "2026-10-04T09:40:00Z",
        "2026-10-04T09:44:00Z",
    ),
]


class MeasurePullRequestsTest(unittest.TestCase):
    def setUp(self):
        self.figures = flow_audit.measure_pull_requests(PULL_REQUESTS, SINCE, UNTIL)

    def test_counts_what_merged_in_the_window(self):
        self.assertEqual(self.figures["merged"], 3)
        self.assertEqual((self.figures["first"], self.figures["last"]), (101, 103))
        self.assertEqual(self.figures["lines_added"], 60)

    def test_lists_what_was_closed_without_merging(self):
        self.assertEqual(self.figures["closed_without_merging"], [104])

    def test_times_each_pull_request_from_opening_to_merging(self):
        # 10, 30 and 80 minutes.
        self.assertEqual(self.figures["mean_minutes_to_merge"], 40.0)
        self.assertEqual(self.figures["median_minutes_to_merge"], 30.0)

    def test_groups_by_the_type_the_title_starts_with(self):
        self.assertEqual(self.figures["by_type"], {"feat": 1, "fix": 1, "other": 1})

    def test_the_pull_request_that_waited_longest_for_its_first_round_is_named_with_its_wait(self):
        """A pull request in conflict with its base gets no run until its branch is brought
        up to date: the wait is the only figure that shows it."""
        self.assertIsNone(self.figures["longest_wait_for_a_first_round"])  # no runs given: none to state
        figures = flow_audit.measure_pull_requests(PULL_REQUESTS, SINCE, UNTIL, RUNS)
        # 101 and 102 each waited a minute: of two that waited as long, the first.
        self.assertEqual(figures["longest_wait_for_a_first_round"], {"minutes": 1.0, "pull_request": 101})
        pulls = [*PULL_REQUESTS,
                 pull_request(106, "fix: in conflict", "2026-10-04T13:00:00Z", merged="2026-10-04T22:00:00Z"),
                 pull_request(107, "fix: no round at all", "2026-10-04T13:00:00Z", merged="2026-10-04T13:05:00Z"),
                 pull_request(108, "fix: a branch's name used again", "2026-10-04T23:00:00Z", merged="2026-10-04T23:30:00Z", branch="branch-106")]
        runs = [*RUNS,
                run("Review", "branch-106", "c0", "success", "2026-10-04T13:01:00Z", "2026-10-04T13:02:00Z"),   # not the round workflow
                run("Quality", "branch-106", "c0", "success", "2026-10-04T13:02:00Z", "2026-10-04T13:03:00Z", "push"),  # not the pull request's
                run("Quality", "branch-106", "c0", "success", "2026-10-04T12:00:00Z", "2026-10-04T12:03:00Z"),   # before it was opened
                run("Quality", "branch-106", "c1", "success", "2026-10-04T21:28:00Z", "2026-10-04T21:31:00Z"),
                run("Quality", "branch-106", "c2", "success", "2026-10-04T21:40:00Z", "2026-10-04T21:43:00Z"),
                run("Quality", "branch-106", "d1", "success", "2026-10-04T23:02:00Z", "2026-10-04T23:05:00Z")]   # 108's, after 106 ended
        figures = flow_audit.measure_pull_requests(pulls, SINCE, UNTIL, runs)
        self.assertEqual(figures["longest_wait_for_a_first_round"], {"minutes": 508.0, "pull_request": 106})
        self.assertEqual(flow_audit.measure(pulls, runs, SINCE, UNTIL)["pull_requests"]["longest_wait_for_a_first_round"],
                         {"minutes": 508.0, "pull_request": 106})

    def test_a_pull_request_opened_before_the_oldest_run_of_a_full_list_has_no_wait_to_state(self):
        """Its first round may be one GitHub's list cut: a later one would overstate the wait."""
        pulls = [pull_request(101, "feat: one", "2026-10-04T08:00:00Z", merged="2026-10-04T10:10:00Z"),
                 pull_request(102, "fix: two", "2026-10-04T09:00:00Z", merged="2026-10-04T09:30:00Z")]
        runs = [run("Quality", "branch-100", "z1", "success", "2026-10-04T08:30:00Z", "2026-10-04T08:34:00Z"),  # the oldest listed
                run("Quality", "branch-102", "b1", "success", "2026-10-04T09:01:00Z", "2026-10-04T09:06:00Z"),
                run("Quality", "branch-101", "a2", "success", "2026-10-04T10:00:00Z", "2026-10-04T10:04:00Z")]
        self.assertEqual(flow_audit.longest_wait(pulls, runs), {"minutes": 120.0, "pull_request": 101})
        with mock.patch.object(flow_audit, "RUN_LIMIT", 3):
            self.assertEqual(flow_audit.longest_wait(pulls, runs), {"minutes": 1.0, "pull_request": 102})

    def test_the_runs_are_asked_with_their_commit_and_their_link(self):
        """`failed_on_main` lists a run by both: without `url`, a run that failed twice is listed twice."""
        self.assertLessEqual({"url", "headSha", "headBranch", "event", "createdAt", "workflowName"}, set(flow_audit.RUN_FIELDS.split(",")))

    def test_an_empty_window_has_no_time_to_state(self):
        empty = flow_audit.measure_pull_requests([], SINCE, UNTIL)
        self.assertEqual(empty["merged"], 0)
        self.assertIsNone(empty["mean_minutes_to_merge"])
        self.assertIsNone(empty["first"])


def lane_comment(lane, at, body):
    return {"author": "github-actions[bot]", "at": at, "body": f"<!-- review:{lane} -->\n{body}"}


def grading(at, body):
    return {"author": "acme-owner", "at": at, "body": body}


class MeasureLanesTest(unittest.TestCase):
    REPORT = (
        "## reviewer-backend — 2 files reviewed\n\n"
        "🔴 1 critical, 🟡 2 warning(s) across 2 file(s).\n\n"
        "## src-tauri/src/auth/login.rs\n"
        "### 🔴 Critical (must fix)\n"
        "- Line 42: unwrap() on the session token → return a typed error (B1)\n"
        "### 🟡 Warning (should fix)\n"
        "- Line 50: a needless clone of the user → borrow it\n"
        "- Line 61: anyhow without context → add .context()\n"
        "### 🔵 Suggestion (consider)\n"
        "- Line 70: a one-arm match → if let\n"
    )

    def test_each_severe_finding_is_counted_by_its_grade(self):
        pr = {"number": 7, "cut": [], "comments": [
            lane_comment("backend", "2026-10-04T10:00:00Z", self.REPORT),
            grading("2026-10-04T11:00:00Z",
                    "- (a) Line 42: unwrap() on the session token → return a typed error — fixed in abc123\n"
                    "- (c) Line 50: a needless clone of the user → borrow it — the borrow outlives it, ADR-004"),
        ]}
        lanes = flow_audit.measure_lanes([pr])
        self.assertEqual(lanes["by_lane"]["backend"],
                         {"reports": 1, "findings": 3, "a": 1, "b": 0, "c": 1, "ungraded": 1})
        self.assertEqual(lanes["cut"], [])

    def test_two_findings_of_the_same_opening_words_are_counted_by_their_own_lines(self):
        """Two findings in one deep folder open with the same 40 characters: each takes a
        grade line of its own, so a rejected one is not counted as fixed."""
        pr = {"number": 9, "cut": [], "comments": [
            lane_comment("backend", "2026-10-04T10:00:00Z",
                         "### 🟡 Warning (should fix)\n"
                         "- `src-tauri/src/context/order/application/scope.rs:36` — inline tests\n"
                         "- `src-tauri/src/context/order/application/service.rs` — no service test\n"),
            grading("2026-10-04T11:00:00Z",
                    "- (a) `src-tauri/src/context/order/application/scope.rs:36` — moved to `scope_tests.rs`\n"
                    "- (c) `src-tauri/src/context/order/application/service.rs` — the use case holds none"),
        ]}
        self.assertEqual(flow_audit.measure_lanes([pr])["by_lane"]["backend"],
                         {"reports": 1, "findings": 2, "a": 1, "b": 0, "c": 1, "ungraded": 0})

    def test_one_line_is_not_counted_for_the_same_finding_of_two_lanes(self):
        finding = "### 🟡 Warning (should fix)\n- `src/order/service.rs:40` the total is computed twice\n"
        one = "- (a) `src/order/service.rs:40` the total is computed twice — computed once"
        pr = {"number": 10, "cut": [], "comments": [
            lane_comment("security", "2026-10-04T10:00:00Z", finding),
            lane_comment("backend", "2026-10-04T10:00:00Z", finding),
            grading("2026-10-04T11:00:00Z", one),
        ]}
        total = lambda: {key: sum(lane[key] for lane in flow_audit.measure_lanes([pr])["by_lane"].values())
                         for key in ("findings", "a", "c", "ungraded")}
        self.assertEqual(total(), {"findings": 2, "a": 1, "c": 0, "ungraded": 1})
        pr["comments"][2] = grading("2026-10-04T11:00:00Z",
                                    one + "\n- (c) `src/order/service.rs:40` the total is computed twice — not a layer's matter")
        self.assertEqual(total(), {"findings": 2, "a": 1, "c": 1, "ungraded": 0})

    def test_a_grade_older_than_the_report_and_an_older_report_do_not_count(self):
        pr = {"number": 8, "cut": ["comments"], "comments": [
            grading("2026-10-04T09:00:00Z", "- (b) Line 42: unwrap() on the session token — #12"),
            lane_comment("backend", "2026-10-04T09:30:00Z", "### 🔴 Critical\n- Line 1: old finding"),
            lane_comment("backend", "2026-10-04T10:00:00Z", self.REPORT),
        ]}
        lanes = flow_audit.measure_lanes([pr])
        self.assertEqual(lanes["by_lane"]["backend"],
                         {"reports": 1, "findings": 3, "a": 0, "b": 0, "c": 0, "ungraded": 3})
        self.assertEqual(lanes["cut"], [8])

    def test_the_local_code_review_s_findings_are_the_graded_lines_that_name_it(self):
        pr = {"number": 1, "cut": [], "body": "- (a) /code-review `src/a.rs:3` the total is read twice\n- (c) reviewer-backend `b.rs` x\n/code-review ran\n",
              "comments": [lane_comment("backend", "2026-10-04T10:00:00Z", "- (a) /code-review in a lane's report"),
                           {"login": "x", "at": "2026-10-04T11:00:00Z", "body": "- (b) /code-review `src/c.rs:3` filed as #12\n- (a) docs/code-review.md"}]}
        self.assertEqual(flow_audit.measure_lanes([pr])["code_review"], {"a": 1, "b": 1, "c": 0})

    def test_lanes_add_up_across_pull_requests_and_a_clean_report_counts_none(self):
        clean = "## reviewer-sql — 1 files reviewed\n\n✅ No issues found."
        prs = [
            {"number": 1, "cut": [], "comments": [lane_comment("sql", "2026-10-04T10:00:00Z", clean)]},
            {"number": 2, "cut": [], "comments": [
                lane_comment("sql", "2026-10-04T10:00:00Z", "### 🟡 Warning\n- Line 3: no index on the join"),
                grading("2026-10-04T12:00:00Z", "(b) Line 3: no index on the join — #40")]},
        ]
        self.assertEqual(flow_audit.measure_lanes(prs)["by_lane"],
                         {"sql": {"reports": 2, "findings": 1, "a": 0, "b": 1, "c": 0, "ungraded": 0}})

    def test_a_clean_review_is_a_label_and_counts_once(self):
        """Daneel ticket #460: a lane that finds nothing posts no comment. One that wrote no
        report first, then found nothing, has both and made one review."""
        none = {"reports": 1, "findings": 0, "a": 0, "b": 0, "c": 0, "ungraded": 0}
        pr = {"number": 1, "cut": [], "labels": ["reviewed:security", "reviewed:sql", "dependencies"], "comments": [
            lane_comment("security", "2026-10-04T10:00:00Z", "## reviewer-security — no report")]}
        self.assertEqual(flow_audit.measure_lanes([pr])["by_lane"], {"security": none, "sql": none})

    def test_a_project_without_lanes_has_none(self):
        pr = {"number": 3, "cut": [], "comments": [grading("2026-10-04T10:00:00Z", "LGTM (a)")]}
        self.assertEqual(flow_audit.measure_lanes([pr]), {"by_lane": {}, "code_review": {"a": 0, "b": 0, "c": 0}, "cut": []})


class MeasureCiTest(unittest.TestCase):
    def setUp(self):
        self.figures = flow_audit.measure_ci(RUNS, PULL_REQUESTS, SINCE, UNTIL)

    def test_a_round_is_one_pushed_commit_of_a_branch(self):
        self.assertEqual(self.figures["rounds"], 3)
        self.assertEqual(self.figures["branches"], 2)
        self.assertEqual(self.figures["rounds_beyond_the_first"], 1)

    def test_failures_are_counted_by_workflow_on_the_window_s_branches_only(self):
        self.assertEqual(self.figures["failures_by_workflow"], {"Review": 1})

    def test_a_run_that_timed_out_failed_and_a_cancelled_one_is_counted_apart(self):
        more = [
            run("E2E", "branch-101", "a1", "timed_out", "2026-10-04T08:01:00Z", "2026-10-04T08:31:00Z"),
            run("Quality", "branch-101", "a1", "startup_failure", "2026-10-04T08:01:00Z", "2026-10-04T08:01:00Z"),
            run("E2E", "branch-102", "b1", "cancelled", "2026-10-04T09:01:00Z", "2026-10-04T09:16:00Z"),
        ]
        figures = flow_audit.measure_ci([*RUNS, *more], PULL_REQUESTS, SINCE, UNTIL)
        self.assertEqual(figures["failures_by_workflow"], {"E2E": 1, "Quality": 1, "Review": 1})
        self.assertEqual(figures["cancelled_by_workflow"], {"E2E": 1})

    def test_a_run_that_failed_on_main_is_listed_apart_from_the_rounds(self):
        """A batch that turned `main` red read as clean (#390): the pull request's run had passed."""
        def on_main(workflow, sha, conclusion, started, event="push", branch="main"):
            return run(workflow, branch, sha, conclusion, started, started, event) | {"url": f"https://example.test/runs/{sha}"}
        more = [
            on_main("Quality", "m2", "timed_out", "2026-10-04T10:00:00Z"),
            on_main("Quality", "m7", "failure", "2026-10-04T09:00:00Z"),
            on_main("Quality", "m3", "success", "2026-10-04T11:00:00Z"),
            on_main("Dependency audit", "m4", "failure", "2026-10-04T11:00:00Z", event="schedule"),  # no push: no finding of a batch
            on_main("E2E", "m5", "failure", "2026-10-04T11:30:00Z"),                                 # any workflow a push started
            on_main("Quality", "m0", "failure", "2026-10-03T09:00:00Z"),                             # before the window
            on_main("Quality", "p1", "failure", "2026-10-04T09:00:00Z", event="pull_request", branch="elsewhere"),
        ]
        reruns = [{"workflowName": "Quality", "headBranch": "main", "headSha": "m6", "url": "https://example.test/runs/m6",
                   "event": "push", "createdAt": "2026-10-04T12:00:00Z", "attempts": ["failure"]},   # green once run again
                  {"workflowName": "Quality", "headBranch": "main", "headSha": "m7", "url": "https://example.test/runs/m7",
                   "event": "push", "createdAt": "2026-10-04T09:00:00Z", "attempts": ["failure"]}]   # the same run: one line
        figures = flow_audit.measure_ci([*RUNS, *more], PULL_REQUESTS, SINCE, UNTIL, reruns)
        fixture = {"workflow": "Quality", "commit": "m1", "url": None}  # RUNS holds one, at 09:40
        self.assertEqual(self.figures["failed_on_main"], [fixture])
        listed = [{"workflow": workflow, "commit": sha, "url": f"https://example.test/runs/{sha}"}
                  for workflow, sha in (("Quality", "m7"), ("Quality", "m2"), ("E2E", "m5"), ("Quality", "m6"))]
        self.assertEqual(figures["failed_on_main"], [listed[0], fixture, *listed[1:]])  # oldest first
        self.assertEqual(figures["failures_by_workflow"], {"Review": 1})  # the rounds' figure does not move

    def test_a_run_re_run_keeps_its_commit_and_its_link_with_its_earlier_attempts(self):
        listed = [{"id": 7, "run_attempt": 3, "name": "Quality", "head_branch": "main", "head_sha": "m6",
                   "html_url": "https://example.test/runs/7", "event": "push", "created_at": "2026-10-04T12:00:00Z"}]
        attempts = iter([{"conclusion": "failure"}, {"conclusion": "success"}])
        with mock.patch.object(flow_audit, "_gh_json_lines", return_value=listed) as asked, \
                mock.patch.object(flow_audit, "_gh_json", side_effect=lambda *args: next(attempts)) as read:
            found = flow_audit.collect_reruns(SINCE)
        self.assertIn("head_sha, html_url", asked.call_args.args[-1])
        self.assertEqual([call.args[1] for call in read.call_args_list],
                         ["repos/{owner}/{repo}/actions/runs/7/attempts/1", "repos/{owner}/{repo}/actions/runs/7/attempts/2"])
        self.assertEqual(found, [{"workflowName": "Quality", "headBranch": "main", "headSha": "m6", "url": "https://example.test/runs/7",
                                  "event": "push", "createdAt": "2026-10-04T12:00:00Z", "attempts": ["failure", "success"]}])

    def test_the_failed_attempts_of_a_run_re_run_are_counted_and_the_run_printed(self):
        reruns = [
            {"workflowName": "Review", "headBranch": "branch-101", "event": "pull_request",
             "createdAt": "2026-10-04T08:01:00Z", "attempts": ["failure"]},
            {"workflowName": "Quality", "headBranch": "elsewhere", "event": "pull_request",
             "createdAt": "2026-10-04T08:01:00Z", "attempts": ["failure", "timed_out"]},
        ]
        figures = flow_audit.measure_ci(RUNS, PULL_REQUESTS, SINCE, UNTIL, reruns)
        self.assertEqual(figures["failures_by_workflow"], {"Review": 2})
        self.assertEqual(figures["reruns"], [{"workflow": "Review", "branch": "branch-101", "failed_attempts": 1}])
        self.assertEqual(self.figures["reruns"], [])

    def test_a_workflow_s_duration_is_the_median_of_its_green_runs(self):
        # Quality: 3, 5 and 4 minutes; Review's red run is left out.
        self.assertEqual(
            self.figures["median_minutes_by_workflow"],
            {"E2E": 5.0, "Quality": 4.0, "Review": 2.0},
        )


class MeasureOpenTest(unittest.TestCase):
    """How many issues and Dependabot pull requests were open when the batch started and ended."""

    def item(self, created, closed=None):
        return {"createdAt": created, "closedAt": closed}

    def test_an_item_is_open_from_its_creation_until_it_is_closed(self):
        items = [
            self.item("2026-10-01T00:00:00Z"),  # open throughout
            self.item("2026-10-01T00:00:00Z", "2026-10-04T00:00:00Z"),  # closed during the batch
            self.item("2026-10-04T00:00:00Z"),  # opened during the batch
            self.item("2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z"),  # closed before it
            self.item("2026-10-06T00:00:00Z"),  # opened after it
        ]
        self.assertEqual(flow_audit.measure_open(items, SINCE, UNTIL), {"at_start": 2, "at_end": 2})

    def test_only_the_bot_s_pull_requests_are_dependabot_s(self):
        pulls = [
            {"author": {"login": "app/dependabot"}, "createdAt": "2026-10-01T00:00:00Z", "closedAt": None},
            {"author": {"login": "owner"}, "createdAt": "2026-10-01T00:00:00Z", "closedAt": None},
            {"author": None, "createdAt": "2026-10-01T00:00:00Z", "closedAt": None},
        ]
        self.assertEqual(len(flow_audit.dependabot_pull_requests(pulls)), 1)


class MeasureBacklogTest(unittest.TestCase):
    """The open backlog counted by size, against a ceiling only the owner raises."""

    def issue(self, created, closed=None, labels=(), subs=()):
        return {
            "createdAt": created,
            "closedAt": closed,
            "labels": list(labels),
            "subIssues": [{"createdAt": c, "closedAt": d} for c, d in subs],
        }

    def test_each_open_ticket_weighs_its_size_and_an_unsized_one_an_m(self):
        issues = [
            self.issue("2026-10-01T00:00:00Z", labels=["task", "size:S"]),
            self.issue("2026-10-01T00:00:00Z", labels=["bug", "size:M"]),
            self.issue("2026-10-01T00:00:00Z", labels=["feature", "size:L"]),
            self.issue("2026-10-01T00:00:00Z", labels=["task", "size:XL"]),
            self.issue("2026-10-01T00:00:00Z", labels=["flow"]),
            self.issue("2026-10-01T00:00:00Z", labels=["batch-audit"]),
            self.issue("2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z", labels=["size:L"]),
        ]
        backlog = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL)
        self.assertEqual((backlog["at_start"], backlog["at_end"]), (17, 17))

    def test_a_parent_weighs_nothing_its_slices_open_or_closed(self):
        """Daneel ticket #473: its last slice closed during the batch, it weighed 8."""
        parent = self.issue(
            "2026-10-01T00:00:00Z",
            labels=["size:XL"],
            subs=[("2026-10-01T00:00:00Z", "2026-10-04T00:00:00Z")],
        )
        backlog = flow_audit.backlog.measure_backlog([parent], SINCE, UNTIL)
        self.assertEqual((backlog["at_start"], backlog["at_end"]), (0, 0))

    def test_a_parent_the_owner_adds_raises_no_ceiling(self):
        """Daneel ticket #473: an XL filed with its slices gave the agent room for 8."""
        open_slice = [("2026-10-04T00:00:00Z", None)]
        for labels in (["size:XL", "owner-asked"], ["size:XL", "security"]):
            with self.subTest(labels=labels):
                backlog = flow_audit.backlog.measure_backlog(
                    [self.issue("2026-10-04T00:00:00Z", labels=labels, subs=open_slice),
                     self.issue("2026-10-04T00:00:00Z", labels=["size:S", "owner-asked"])], SINCE, UNTIL)
                self.assertEqual((backlog["at_end"], backlog["ceiling"], backlog["room"]), (1, 1, 0))

    def test_a_programme_sliced_during_the_batch_leaves_room_for_its_slices(self):
        """It was no parent at the batch's start: the agent that slices it stays under the ceiling."""
        cut = "2026-10-04T00:00:00Z"
        backlog = flow_audit.backlog.measure_backlog(
            [self.issue("2026-10-01T00:00:00Z", labels=["size:XL"], subs=[(cut, None)]),
             self.issue(cut, labels=["size:L", "agent-filed"])], SINCE, UNTIL)
        self.assertEqual((backlog["at_start"], backlog["at_end"], backlog["ceiling"]), (8, 4, 8))

    def test_a_programme_with_no_slice_yet_weighs_its_size(self):
        backlog = flow_audit.backlog.measure_backlog(
            [self.issue("2026-10-01T00:00:00Z", labels=["size:XL"])], SINCE, UNTIL)
        self.assertEqual(backlog["at_end"], 8)

    def test_only_the_owner_s_additions_raise_the_ceiling(self):
        issues = [
            self.issue("2026-10-01T00:00:00Z", labels=["size:M"]),
            self.issue("2026-10-04T00:00:00Z", labels=["size:L", "owner-asked"]),  # asked during the batch
            self.issue("2026-10-04T00:00:00Z", labels=["size:S", "agent-filed"]),  # the agent's filing
            self.issue("2026-10-01T00:00:00Z", labels=["size:XL", "owner-asked"]),  # asked before it
        ]
        backlog = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL)
        self.assertEqual(backlog["at_start"], 10)
        self.assertEqual(backlog["ceiling"], 14)
        self.assertEqual(backlog["at_end"], 15)
        self.assertFalse(backlog["within_ceiling"])

    def test_the_task_a_report_led_to_raises_the_ceiling_as_any_the_owner_asked_for(self):
        """Daneel ticket #319: created on the owner's yes, labelled `flow` and `owner-asked`."""
        issues = [
            self.issue("2026-10-01T00:00:00Z", labels=["size:M"]),
            self.issue("2026-10-04T00:00:00Z", labels=["task", "size:S", "flow", "agent-filed", "owner-asked"]),
        ]
        backlog = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL)
        self.assertEqual((backlog["at_start"], backlog["ceiling"], backlog["at_end"]), (2, 3, 3))
        self.assertTrue(backlog["within_ceiling"])

    def test_daneel_ticket_13_under_its_target_the_backlog_may_grow_to_it(self):
        issues = [
            self.issue("2026-10-01T00:00:00Z", labels=["size:M"]),
            self.issue("2026-10-04T00:00:00Z", labels=["size:L", "agent-filed"]),
        ]
        grown = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL, target=10)
        self.assertEqual((grown["ceiling"], grown["at_end"], grown["room"]), (10, 6, 4))
        over = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL, target=1)
        self.assertEqual(over["ceiling"], 2)
        self.assertFalse(over["within_ceiling"])

    def test_daneel_ticket_3_the_block_says_what_was_added_and_removed(self):
        issues = [
            dict(self.issue("2026-10-04T00:00:00Z", labels=["size:S", "agent-filed"]), number=1),
            dict(self.issue("2026-10-04T00:00:00Z", labels=["size:M"]), number=2),
            dict(self.issue("2026-10-04T00:00:00Z", labels=["size:L", "agent-filed", "security"]), number=3),
            dict(self.issue("2026-10-01T00:00:00Z", "2026-10-04T00:00:00Z", labels=["size:M"]),
                 number=4, stateReason="COMPLETED"),
            dict(self.issue("2026-10-01T00:00:00Z", "2026-10-04T00:00:00Z", labels=["size:S"]),
                 number=5, stateReason="DUPLICATE"),
        ]
        backlog = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL)
        self.assertEqual(
            {kind: [e["number"] for e in items] for kind, items in backlog["added"].items()},
            {"coder": [1], "owner": [2], "waived": [3]},
        )
        self.assertEqual(
            {kind: [e["number"] for e in items] for kind, items in backlog["removed"].items()},
            {"done": [4], "folded": [5], "closed": []},
        )
        self.assertEqual(backlog["ceiling"], 3 + 2 + 4)
        self.assertEqual(backlog["by_size"]["end"], {"L": 1, "M": 1, "S": 1})

    def test_a_flaky_test_s_ticket_is_waived_by_default(self):
        # A skipped flaky test's ticket is always filed: it raises the ceiling as a
        # security ticket does, even when the agent files it with the backlog full.
        issues = [
            self.issue("2026-10-01T00:00:00Z", labels=["size:M"]),
            dict(self.issue("2026-10-04T00:00:00Z", labels=["task", "size:S", "agent-filed", "flaky"]), number=7),
        ]
        backlog = flow_audit.backlog.measure_backlog(issues, SINCE, UNTIL)
        self.assertEqual([e["number"] for e in backlog["added"]["waived"]], [7])
        self.assertEqual(backlog["ceiling"], 2 + 1)
        self.assertTrue(backlog["within_ceiling"])


class QueueFiguresTest(unittest.TestCase):
    """How long the batch took."""

    def test_the_queue_runs_from_the_first_opening_to_the_last_merge(self):
        figures = flow_audit.measure_pull_requests(PULL_REQUESTS, SINCE, UNTIL)
        # 101 opened at 08:00, 103 merged at 11:20.
        self.assertEqual(figures["minutes_first_opened_to_last_merged"], 200.0)

    def test_an_empty_window_has_no_queue_time(self):
        self.assertIsNone(flow_audit.measure_pull_requests([], SINCE, UNTIL)["minutes_first_opened_to_last_merged"])

class LaterRoundsTest(unittest.TestCase):
    """Each round after a branch's first is sorted by what caused it."""

    RUNS = [
        # branch-a: a red first round, a fix after it, then a rebase.
        run("Quality", "branch-a", "a1", "failure", "2026-10-04T10:00:00Z", "2026-10-04T10:04:00Z"),
        run("Quality", "branch-a", "a2", "success", "2026-10-04T11:00:00Z", "2026-10-04T11:04:00Z"),
        run("Quality", "branch-a", "a3", "success", "2026-10-04T12:00:00Z", "2026-10-04T12:04:00Z"),
        # branch-b: a green first round, then a fix after a review.
        run("Quality", "branch-b", "b1", "success", "2026-10-04T10:00:00Z", "2026-10-04T10:04:00Z"),
        run("Review", "branch-b", "b1", "success", "2026-10-04T10:00:00Z", "2026-10-04T10:02:00Z"),
        run("Quality", "branch-b", "b2", "success", "2026-10-04T13:00:00Z", "2026-10-04T13:04:00Z"),
    ]
    # How GitHub relates each later round to the round before.
    RELATIONS = {("a1", "a2"): "ahead", ("a2", "a3"): "diverged", ("b1", "b2"): "ahead"}

    @classmethod
    def relation(cls, before, sha):
        return cls.RELATIONS.get((before, sha))

    def test_sorts_each_later_round_by_its_cause(self):
        sorted_rounds = flow_audit.sort_later_rounds(self.RUNS, self.relation)
        self.assertEqual(
            sorted_rounds,
            {"after_a_failed_check": 1, "rebase_after_a_failed_check": 0, "rebase": 1, "fix": 1, "unreadable": 0},
        )

    def test_a_comparison_github_cannot_give_is_counted_apart(self):
        sorted_rounds = flow_audit.sort_later_rounds(self.RUNS, lambda before, sha: None)
        self.assertEqual(
            sorted_rounds,
            {"after_a_failed_check": 1, "rebase_after_a_failed_check": 0, "rebase": 0, "fix": 0, "unreadable": 2},
        )

    def test_a_rebase_after_a_red_round_is_told_apart_and_counted_once(self):
        # A branch rebased 41 seconds after another merged, following a red E2E: both a
        # failed check and a rebase, counted once, under its own key.
        runs = [
            run("Quality", "branch-c", "c1", "failure", "2026-10-04T10:00:00Z", "2026-10-04T10:04:00Z"),
            run("Quality", "branch-c", "c2", "success", "2026-10-04T11:00:00Z", "2026-10-04T11:04:00Z"),
        ]
        sorted_rounds = flow_audit.sort_later_rounds(runs, lambda before, sha: "diverged")
        self.assertEqual(sorted_rounds["rebase_after_a_failed_check"], 1)
        self.assertEqual(sorted_rounds["after_a_failed_check"], 0)
        self.assertEqual(sum(sorted_rounds.values()), 1)

    def test_a_window_s_figures_carry_the_sort_when_commits_can_be_compared(self):
        prs = [
            pull_request(1, "feat: a", "2026-10-04T09:00:00Z", merged="2026-10-04T13:00:00Z", branch="branch-a"),
            pull_request(2, "fix: b", "2026-10-04T09:00:00Z", merged="2026-10-04T14:00:00Z", branch="branch-b"),
        ]
        figures = flow_audit.measure_ci(self.RUNS, prs, SINCE, UNTIL, relation=self.relation)
        self.assertEqual(figures["rounds_beyond_the_first"], 3)
        self.assertEqual(
            figures["later_rounds"],
            {"after_a_failed_check": 1, "rebase_after_a_failed_check": 0, "rebase": 1, "fix": 1, "unreadable": 0},
        )
        self.assertNotIn("later_rounds", flow_audit.measure_ci(self.RUNS, prs, SINCE, UNTIL))


class SettingsTest(unittest.TestCase):
    """A project's own part comes from its `.claude/daneel.json`, key by key."""

    def write(self, root, text):
        (root / ".claude").mkdir()
        (root / ".claude" / "daneel.json").write_text(text, encoding="utf-8")

    def test_a_project_without_the_file_takes_the_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(flow_audit.load_settings(Path(folder)), flow_audit.SETTINGS)

    def test_a_setting_the_project_gives_replaces_its_default_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write(Path(folder), '{"flow-audit": {"round_workflow": "CI"}}')
            settings = flow_audit.load_settings(Path(folder))
        self.assertEqual(settings["round_workflow"], "CI")
        self.assertEqual(settings["guides"], flow_audit.SETTINGS["guides"])

    def test_an_unknown_setting_stops_the_audit(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write(Path(folder), '{"flow-audit": {"round_workflow": "CI", "guide": []}}')
            with self.assertRaises(SystemExit):
                flow_audit.load_settings(Path(folder))


class KnownToolsTest(unittest.TestCase):
    """The tools the usage log can name are the project's, never the plugin's."""

    def test_only_scripts_that_log_themselves_and_logged_recipes_are_known(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "scripts").mkdir()
            (root / "scripts" / "check.py").write_text("usage_log.start()\n", encoding="utf-8")
            (root / "scripts" / "harness.sh").write_text(". scripts/usage-log.sh\n", encoding="utf-8")
            (root / "scripts" / "ci-only.py").write_text("print()\n", encoding="utf-8")
            (root / "scripts" / "usage_log.py").write_text("usage_log.start()\n", encoding="utf-8")
            (root / "justfile").write_text('format: (_used "format")\n', encoding="utf-8")
            self.assertEqual(flow_audit.known_tools(root), ["check.py", "format", "harness.sh"])

    def test_a_project_without_scripts_or_justfile_knows_no_tool(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(flow_audit.known_tools(Path(folder)), [])


class CommitTypeTest(unittest.TestCase):
    def test_reads_the_conventional_type(self):
        self.assertEqual(flow_audit.commit_type("refactor: a thing"), "refactor")
        self.assertEqual(flow_audit.commit_type("A title: with a colon"), "other")
        self.assertEqual(flow_audit.commit_type("note: not a type"), "other")
        self.assertEqual(flow_audit.commit_type("no type"), "other")


class MeasureTest(unittest.TestCase):
    def test_a_window_carries_its_bounds_and_both_sets_of_figures(self):
        report = flow_audit.measure(PULL_REQUESTS, RUNS, SINCE, UNTIL)
        self.assertEqual(report["since"], "2026-10-03T22:00:00+00:00")
        self.assertEqual(report["pull_requests"]["merged"], 3)
        self.assertEqual(report["ci"]["rounds"], 3)

    def test_the_window_before_counts_what_this_one_leaves_out(self):
        before = flow_audit.measure(
            PULL_REQUESTS, RUNS, flow_audit.parse_moment("2026-10-01T00:00:00Z"), SINCE
        )
        self.assertEqual(before["pull_requests"]["merged"], 1)
        self.assertEqual(before["pull_requests"]["first"], 90)


class WindowBoundsTest(unittest.TestCase):
    def test_the_window_opens_after_its_start_and_closes_on_its_end(self):
        at_start = pull_request(
            1, "fix: a", "2026-10-03T21:00:00Z", merged="2026-10-03T22:00:00Z"
        )
        at_end = pull_request(
            2, "fix: b", "2026-10-04T23:00:00Z", merged="2026-10-05T00:00:00Z"
        )
        figures = flow_audit.measure_pull_requests([at_start, at_end], SINCE, UNTIL)
        self.assertEqual((figures["merged"], figures["first"]), (1, 2))

    def test_a_run_outside_the_window_is_left_out_even_on_a_counted_branch(self):
        early = run(
            "Quality",
            "branch-101",
            "a0",
            "failure",
            "2026-10-03T21:00:00Z",
            "2026-10-03T21:05:00Z",
        )
        figures = flow_audit.measure_ci([*RUNS, early], PULL_REQUESTS, SINCE, UNTIL)
        self.assertEqual(figures["rounds"], 3)
        self.assertEqual(figures["failures_by_workflow"], {"Review": 1})


LOG = [
    "2026-10-03T21:00:00Z\tcheck.py\t3.0s\tok",  # before the window
    "2026-10-04T08:00:00Z\tcheck.py\t3.0s\tok",
    "2026-10-04T09:00:00Z\tcheck.py\t3.0s\texit 1",
    "2026-10-04T10:00:00Z\tformat\t-\tok",
    # A recipe that runs no script of its own logs that it started, never how it ended.
    "2026-10-04T10:30:00Z\ttest-scripts\t-\tstarted",
    "2026-10-04T10:40:00Z\ttest-scripts\t-\tstarted",
    "not a log line",
]


class MeasureUsageTest(unittest.TestCase):
    def setUp(self):
        self.figures = flow_audit.measure_usage(LOG, SINCE, UNTIL, ["check.py", "format", "release.py"])

    def test_runs_and_failures_are_counted_by_tool_within_the_window(self):
        self.assertEqual(self.figures["runs"], {"check.py": 2, "format": 1, "test-scripts": 2})
        self.assertEqual(self.figures["failed"], {"check.py": 1})

    def test_a_recipe_that_started_is_a_run_with_no_outcome_not_a_failure(self):
        self.assertNotIn("test-scripts", self.figures["failed"])
        self.assertEqual(self.figures["no_outcome"], {"test-scripts": 2})
        self.assertEqual(self.figures["runs"]["test-scripts"], 2)

    def test_a_tool_the_log_never_saw_is_named(self):
        self.assertEqual(self.figures["never_run"], ["release.py"])

    def test_the_first_line_says_how_much_of_the_window_the_log_covers(self):
        self.assertEqual(self.figures["first_line"], "2026-10-04T08:00:00Z")
        empty = flow_audit.measure_usage([], SINCE, UNTIL, ["check.py"])
        self.assertEqual((empty["first_line"], empty["never_run"]), (None, ["check.py"]))


class DanglingPathsTest(unittest.TestCase):
    def dangling(self, text, ignored=lambda path: False):
        return flow_audit.dangling_paths({"docs/a.md": text}, lambda path: path in ("docs/workflow.md", "scripts/"), ignored)

    def test_a_named_path_that_is_gone_is_reported_once(self):
        text = "See `docs/todo.md` and `docs/workflow.md`, then `docs/todo.md` again and `scripts/gone.py:12`."
        self.assertEqual(self.dangling(text)["dead"], {"docs/a.md": ["docs/todo.md", "scripts/gone.py"]})

    def test_a_pattern_a_placeholder_or_an_unrooted_name_is_not_a_path(self):
        text = "`docs/spec/*.md`, `docs/work/todo/TODO-NNN.md`, `src/{a,b}.ts`, `workflow.md`, `docs/<domain>-notes.md`"
        self.assertEqual(self.dangling(text), {"dead": {}, "ignored": {}})

    def test_a_document_with_nothing_gone_is_left_out(self):
        self.assertEqual(self.dangling("`docs/workflow.md` and `scripts/`"), {"dead": {}, "ignored": {}})

    def test_a_path_git_ignores_is_listed_apart_from_the_dead(self):
        text = "Build output in `scripts/target/app`, a stale `docs/todo.md`."
        found = self.dangling(text, lambda path: path.startswith("scripts/target/"))
        self.assertEqual(found["dead"], {"docs/a.md": ["docs/todo.md"]})
        self.assertEqual(found["ignored"], {"docs/a.md": ["scripts/target/app"]})


class GitIgnoresTest(unittest.TestCase):
    """`git_ignores` on a throwaway repository: a folder's pattern matches the absent
    folder only with its trailing slash, so a path named without one is tried both ways."""

    def test_an_absent_ignored_folder_is_found_with_or_without_its_slash(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            subprocess.run(["git", "init", "-q", folder], check=True, env=env)
            Path(folder, ".gitignore").write_text("__preview__/\n")
            with mock.patch.object(flow_audit, "ROOT", Path(folder)), mock.patch.dict(os.environ, env, clear=True):
                self.assertTrue(flow_audit.git_ignores("src/__preview__/"))
                self.assertTrue(flow_audit.git_ignores("src/__preview__"))
                self.assertFalse(flow_audit.git_ignores("src/kept.ts"))


class CompareLengthsTest(unittest.TestCase):
    def test_each_guide_is_stated_beside_the_release_before(self):
        now = {"CLAUDE.md": 70, ".claude/skills/new/SKILL.md": 40}
        before = {"CLAUDE.md": 62, ".claude/skills/old/SKILL.md": 90}
        self.assertEqual(
            flow_audit.compare_lengths(now, before),
            {
                ".claude/skills/new/SKILL.md": {"lines": 40, "was": None},
                ".claude/skills/old/SKILL.md": {"lines": None, "was": 90},
                "CLAUDE.md": {"lines": 70, "was": 62},
            },
        )


class BoardItemsTest(unittest.TestCase):
    """Daneel ticket #240: the audit reads the whole board, not its first 500 items."""

    def page(self, first, count, more):
        nodes = [{"id": f"I{n}", "status": {"name": "In progress" if n == 520 else "Done"}, "batch": None,
                  "content": {"__typename": "Issue", "number": n, "title": f"t{n}", "labels": {"nodes": [{"name": "size:S"}]}}}
                 for n in range(first, first + count)]
        return {"data": {"repositoryOwner": {"projectV2": {
            "id": "P", "status": {"id": "S", "options": []}, "batch": {"id": "B"},
            "items": {"pageInfo": {"hasNextPage": more, "endCursor": f"c{first + count - 1}"}, "nodes": nodes}}}}}

    def test_a_board_over_500_items_is_read_to_its_last_item(self):
        pages = [self.page(1 + 100 * n, 100, True) for n in range(5)] + [self.page(501, 20, False)]
        with mock.patch.object(flow_audit.project_py, "read", side_effect=pages) as read:
            items = flow_audit.board_items("acme", 7)
        self.assertEqual(len(items), 520)
        self.assertEqual(read.call_count, 6)
        self.assertIn("after=c500", read.call_args.args)
        self.assertEqual(items[-1], {**items[-1], "status": "In progress", "labels": ["size:S"],
                                     "content": {"type": "Issue", "number": 520, "title": "t520"}})
        found = flow_audit.leftovers([], lambda: {520}, lambda: [], lambda: [], lambda: items, None, "coder")
        self.assertEqual(found["project"]["in_flight"], [520])

    def test_a_board_that_cannot_be_read_stops_this_check_alone(self):
        refused = flow_audit.project_py.Refused("gh api graphql (the read of the Project) failed: HTTP 502")
        with mock.patch.object(flow_audit.project_py, "read", side_effect=refused):
            with self.assertRaises(SystemExit) as stopped:
                flow_audit.board_items("acme", 7)
        self.assertIn("the Project cannot be read", str(stopped.exception))
        found = flow_audit.leftovers([], lambda: set(), lambda: [], lambda: [],
                                     lambda: (_ for _ in ()).throw(stopped.exception), None, "coder")
        self.assertIn("HTTP 502", found["project"]["unknown"])


class TruncatedTest(unittest.TestCase):
    def test_a_full_list_that_starts_too_late_is_reported(self):
        late = [{"createdAt": "2026-10-04T00:00:00Z"}] * flow_audit.RUN_LIMIT
        self.assertEqual(flow_audit.truncated([], late, [], SINCE), ["workflow runs"])

    def test_a_full_list_of_issues_that_starts_too_late_is_reported_too(self):
        late = [{"createdAt": "2026-10-04T00:00:00Z"}] * flow_audit.ISSUE_LIMIT
        self.assertEqual(flow_audit.truncated([], [], late, SINCE), ["issues"])

    def test_a_list_that_reaches_back_far_enough_is_not(self):
        full = [{"createdAt": "2026-10-01T00:00:00Z"}] * flow_audit.RUN_LIMIT
        self.assertEqual(flow_audit.truncated([], full, [], SINCE), [])
        short = [{"createdAt": "2026-10-04T00:00:00Z"}]
        self.assertEqual(flow_audit.truncated([], short, [], SINCE), [])


class RangeEndTest(unittest.TestCase):
    def test_a_batch_tag_is_dated_by_the_tag_not_a_release(self):
        with mock.patch.object(
            flow_audit, "_git", return_value="tag 2026-10-20T18:00:00+02:00\n"
        ) as git, mock.patch.object(flow_audit, "_gh_json") as gh:
            moment = flow_audit.batch_end_moment("batch/2026-10-20")
        self.assertEqual(moment, flow_audit.parse_moment("2026-10-20T16:00:00Z"))
        git.assert_called_once_with(
            "for-each-ref", "refs/tags/batch/2026-10-20", "--format=%(objecttype) %(creatordate:iso-strict)"
        )
        gh.assert_not_called()

    def test_a_tag_that_is_not_annotated_stops_the_audit_a_batch_s_or_a_release_s(self):
        """git dates such a tag by its commit, a moment before GitHub dates the pull
        request that commit merges: the batch's last pull request would be left out."""
        for tag in ("batch/2026-10-20", "v0.24.7"):
            with self.subTest(tag=tag), mock.patch.object(
                flow_audit, "_git", return_value="commit 2026-10-20T18:00:00+02:00\n"
            ) as git:
                with self.assertRaisesRegex(SystemExit, f"the tag {tag} is not annotated.*Nothing is measured.*The owner replaces it.*GIT_COMMITTER_DATE.*The agent does not"):
                    flow_audit.batch_end_moment(tag)
                git.assert_called_once()  # not read as a commit either

    def test_two_ends_in_the_same_order_by_date_and_by_commit_pass_and_git_is_asked_for_each_pair(self):
        ends = [("batch/2026-10-18", flow_audit.parse_moment("2026-10-18T16:00:00Z")),
                ("batch/2026-10-19", flow_audit.parse_moment("2026-10-19T16:00:00Z")),
                ("batch/2026-10-20", flow_audit.parse_moment("2026-10-20T16:00:00Z"))]
        done = subprocess.CompletedProcess([], 0, "", "")
        with mock.patch.object(flow_audit.subprocess, "run", return_value=done) as run:
            flow_audit.ensure_ends_in_order(ends)
            flow_audit.ensure_ends_in_order(ends[:1])  # one end: nothing to compare
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            ["git", "merge-base", "--is-ancestor", "batch/2026-10-18^{commit}", "batch/2026-10-19^{commit}"],
            ["git", "merge-base", "--is-ancestor", "batch/2026-10-19^{commit}", "batch/2026-10-20^{commit}"]])

    def test_a_tag_made_again_with_a_later_date_stops_the_audit_whichever_order_the_ends_are_given_in(self):
        """`.5` was made again after `.6`: its commit comes first, its date last."""
        five = ("batch/2026-10-20.5", flow_audit.parse_moment("2026-10-20T21:50:00Z"))
        six = ("batch/2026-10-20.6", flow_audit.parse_moment("2026-10-20T20:48:00Z"))
        said = "Nothing is measured.*the owner replaces it.*GIT_COMMITTER_DATE.*The agent does not"
        with mock.patch.object(flow_audit.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            with self.assertRaisesRegex(SystemExit, "batch/2026-10-20.6 and batch/2026-10-20.5 are not in the same order by date as by commit.*"
                                                    "does not come before.*" + said):
                flow_audit.ensure_ends_in_order([six, five])  # by date
        with mock.patch.object(flow_audit.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            with self.assertRaisesRegex(SystemExit, "batch/2026-10-20.5 and batch/2026-10-20.6 are not in the same order.*"
                                                    "dated 2026-10-20T21:50:00\\+00:00 and batch/2026-10-20.6 2026-10-20T20:48:00\\+00:00.*comes before.*" + said):
                flow_audit.ensure_ends_in_order([five, six])  # by commit

    def test_the_audit_itself_stops_on_ends_out_of_order_before_it_reads_github(self):
        dates = {"batch/2026-10-20.5": "2026-10-20T21:50:00Z", "batch/2026-10-20.6": "2026-10-20T20:48:00Z", "batch/2026-10-20.7": "2026-10-20T22:30:00Z"}
        with mock.patch.object(flow_audit, "batch_end_moment", side_effect=lambda tag: flow_audit.parse_moment(dates[tag])), \
                mock.patch.object(flow_audit, "_comes_before", return_value=True) as compared, \
                mock.patch.object(flow_audit, "collect") as collect:
            with self.assertRaisesRegex(SystemExit, "batch/2026-10-20.5 and batch/2026-10-20.6 are not in the same order"):
                flow_audit.main(["batch/2026-10-20.6", "batch/2026-10-20.7", "--previous", "batch/2026-10-20.5"])
        compared.assert_called_once_with("batch/2026-10-20.5", "batch/2026-10-20.6")  # the end before, then the start
        collect.assert_not_called()

    def test_a_commit_git_cannot_compare_stops_the_audit_with_git_s_word(self):
        ends = [("v0.1.0", flow_audit.parse_moment("2026-10-18T16:00:00Z")), ("v0.2.0", flow_audit.parse_moment("2026-10-19T16:00:00Z"))]
        with mock.patch.object(flow_audit.subprocess, "run", return_value=subprocess.CompletedProcess([], 128, "", "fatal: Not a valid object name")):
            with self.assertRaisesRegex(SystemExit, "git merge-base v0.1.0 v0.2.0 failed: fatal: Not a valid object name"):
                flow_audit.ensure_ends_in_order(ends)

    def test_a_batch_tag_without_a_date_stops_the_audit(self):
        with mock.patch.object(flow_audit, "_git", return_value="\n"):
            with self.assertRaises(SystemExit):
                flow_audit.batch_end_moment("batch/2026-10-20")

    def test_the_first_batch_starts_at_a_commit_dated_by_its_commit_date(self):
        """Before the first batch end there is no tag: the window starts at the repository's
        first commit."""
        with mock.patch.object(
            flow_audit, "_git", side_effect=["\n", "2026-11-01T09:00:00+01:00\n"]
        ) as git:
            moment = flow_audit.batch_end_moment("a1b2c3d")
        self.assertEqual(moment, flow_audit.parse_moment("2026-11-01T08:00:00Z"))
        git.assert_called_with("log", "-1", "--format=%cI", "a1b2c3d^{commit}", "--")

    def test_a_name_that_is_neither_a_tag_nor_a_commit_stops_the_audit(self):
        with mock.patch.object(flow_audit, "_git", side_effect=["\n", SystemExit("git log failed")]):
            with self.assertRaisesRegex(SystemExit, "no tag or commit batch/2026-10-20"):
                flow_audit.batch_end_moment("batch/2026-10-20")

    def test_daneel_ticket_13_a_release_is_dated_by_its_tag_draft_or_not(self):
        with mock.patch.object(
            flow_audit, "_git", return_value="tag 2026-10-17T11:11:19+00:00\n"
        ), mock.patch.object(flow_audit, "_gh_json") as gh:
            moment = flow_audit.batch_end_moment("v0.24.7")
        self.assertEqual(moment, flow_audit.parse_moment("2026-10-17T11:11:19Z"))
        gh.assert_not_called()


class MatchKeysTest(unittest.TestCase):
    """`backlog.py match`: the open issues naming each key of a draft, before it is filed."""

    ISSUES = [
        {"number": 8, "title": "Refunds round twice", "body": "In `src/orders/refund.rs`.", "comments": []},
        {"number": 5, "title": "A test gap", "body": "", "comments": [{"body": "ORD-066A has no test."}]},
        {"number": 9, "title": "Another file", "body": "`src/orders/` holds two services.", "comments": []},
    ]

    def test_a_rule_id_in_a_comment_and_a_path_in_a_body_are_found(self):
        found = flow_audit.backlog.match_keys(["ORD-066A", "src/orders/refund.rs"], self.ISSUES)
        self.assertEqual(found["ORD-066A"], [(5, "A test gap", False)])
        # The path itself, then its folder, each said.
        self.assertEqual(found["src/orders/refund.rs"],
                         [(8, "Refunds round twice", False), (9, "Another file", True)])

    def test_a_key_is_matched_whole(self):
        issues = [{"number": 3, "title": "t", "body": "ORD-10 and `place_order`", "comments": []}]
        found = flow_audit.backlog.match_keys(["ORD-1", "order", "ORD-10", "place_order"], issues)
        self.assertEqual([k for k, hits in found.items() if hits], ["ORD-10", "place_order"])

    def test_a_key_nobody_names_has_no_hit(self):
        self.assertEqual(flow_audit.backlog.match_keys(["place_order"], self.ISSUES), {"place_order": []})

    def test_the_command_reads_the_issues_once_and_prints_each_key(self):
        out = io.StringIO()
        with mock.patch.object(flow_audit.backlog, "open_issues", return_value=self.ISSUES) as read, \
                contextlib.redirect_stdout(out):
            code = flow_audit.backlog.main(["match", "ORD-066A", "place_order"])
        self.assertEqual(code, 0)
        read.assert_called_once_with()
        self.assertEqual(out.getvalue().splitlines(), ["ORD-066A: #5 A test gap", "place_order: none"])

    def test_the_issues_are_read_in_one_gh_call_with_their_comments(self):
        with mock.patch.object(flow_audit.backlog, "_gh_json_lines", return_value=[]) as gh:
            flow_audit.backlog.open_issues()
        gh.assert_called_once_with("issue", "list", "--state", "open", "--limit", "1000",
                                   "--json", "number,title,body,comments", "--jq", ".[]")


class BacklogBeforeTheFirstBatchEndTest(unittest.TestCase):
    """Before any batch end, the backlog has nothing to shrink from: only the target holds."""

    backlog = flow_audit.backlog

    def run_check(self, size, target, issues):
        out = io.StringIO()
        with mock.patch.object(self.backlog, "project_root", return_value=Path("/nowhere")), \
                mock.patch.object(self.backlog, "load_settings",
                                  return_value={**self.backlog.SETTINGS, "target": target}), \
                mock.patch.object(self.backlog, "last_batch_end", return_value=None), \
                mock.patch.object(self.backlog, "collect_backlog", return_value=issues), \
                contextlib.redirect_stdout(out):
            code = self.backlog.main(["check", size])
        return code, out.getvalue()

    def test_the_check_has_no_flow_option(self):
        """Daneel ticket #319: `flow` is a label on a task, no kind with a check of its own."""
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            self.backlog.main(["check", "S", "--flow"])
        self.assertEqual(stop.exception.code, 2)

    def test_no_tag_means_no_batch_end_yet(self):
        done = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with mock.patch.object(self.backlog.subprocess, "run", return_value=done) as run:
            self.assertIsNone(self.backlog.last_batch_end())
        self.assertIn("refs/tags/v*", run.call_args.args[0])

    def test_a_release_after_a_batch_tag_is_not_the_last_batch_end(self):
        """In a real repository: releases alone end batches; from the first batch tag on, none does."""
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        with tempfile.TemporaryDirectory() as folder:
            def git(*args, day=None):
                dated = {**env, "GIT_COMMITTER_DATE": f"2026-03-{day:02d}T12:00:00+00:00"} if day else env
                subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, env=dated)
            git("init", "-q", "-b", "main")
            git("commit", "-q", "--allow-empty", "-m", "chore: release v1.0.0")
            git("tag", "-a", "v1.0.0", "-m", "release", day=1)
            here = os.getcwd()
            os.chdir(folder)
            try:
                with mock.patch.dict(os.environ, env):
                    self.assertEqual(self.backlog.last_batch_end().day, 1)
                    git("commit", "-q", "--allow-empty", "-m", "feat: a batch's work")
                    git("tag", "-a", "batch/2026-03-02", "-m", "batch", day=2)
                    self.assertEqual(self.backlog.last_batch_end().day, 2)
                    git("commit", "-q", "--allow-empty", "-m", "fix: a hotfix")
                    git("commit", "-q", "--allow-empty", "-m", "chore: release v1.0.1")
                    git("tag", "-a", "v1.0.1", "-m", "release", day=5)
                    self.assertEqual(self.backlog.last_batch_end().day, 2)
            finally:
                os.chdir(here)

    def test_a_parent_weighs_nothing_before_the_first_batch_end_either(self):
        parent = {"number": 1, "createdAt": "2026-01-01T00:00:00Z", "closedAt": None, "labels": ["size:XL"],
                  "subIssues": [{"createdAt": "2026-01-01T00:00:00Z", "closedAt": "2026-01-02T00:00:00Z"}]}
        code, out = self.run_check("S", 1, [parent])
        self.assertEqual(code, 0)
        self.assertIn("backlog 0, ceiling 1", out)

    def test_without_a_target_a_ticket_fits(self):
        code, out = self.run_check("L", None, [])
        self.assertEqual(code, 0)
        self.assertIn("fits", out)

    def test_a_target_bounds_the_backlog(self):
        code, out = self.run_check("XL", 1, [])
        self.assertIn("does not fit", out)
        self.assertIn("never fold it into another problem's issue", out)


class LeftoversTest(unittest.TestCase):
    """Daneel ticket #152: what GitHub and the Project hold that a clean batch end leaves none of."""

    OPEN = {5, 6, 8}

    def item(self, number, status, labels=()):
        return {"content": {"type": "Issue", "number": number}, "status": status, "labels": list(labels)}

    def test_an_open_issue_whose_slices_are_all_closed_is_left(self):
        """Its last slice closed, a parent stays open and nothing
        showed it (#383): it is closed, or what is left of it is written as a slice."""
        closed, still_open = {"closedAt": "2026-01-10T10:00:00Z"}, {"closedAt": None}
        issues = [{"number": 371, "closedAt": None, "subIssues": [closed, still_open]},
                  {"number": 370, "closedAt": None, "subIssues": [closed, closed]},
                  {"number": 372, "closedAt": None, "subIssues": []},                       # no slice: no parent
                  {"number": 373, "closedAt": "2026-01-12T10:00:00Z", "subIssues": [closed]}]  # closed with its slices
        self.assertEqual(flow_audit.parents_all_slices_closed(issues), [370])
        with mock.patch.object(flow_audit, "leftovers", return_value={"pull_requests": []}), \
                mock.patch.object(flow_audit, "project_settings", return_value=None):
            self.assertEqual(flow_audit.collect_leftovers([], None, issues),
                             {"parents_all_slices_closed": [370], "pull_requests": []})

    def run_leftovers(self, items=None, branches=None, releases=None):
        pull_requests = [{"number": 30, "state": "OPEN", "author": {"login": "acme-owner"}},
                         {"number": 31, "state": "OPEN", "author": {"login": "app/dependabot"}},
                         {"number": 32, "state": "MERGED", "author": {"login": "acme-owner"}}]
        return flow_audit.leftovers(
            pull_requests, lambda: self.OPEN,
            branches or (lambda: ["main", "dependabot/npm/vite-6", "design/5", "design/7", "feat/9-x"]),
            releases or (lambda: [{"tagName": "v1.2.0", "isDraft": True}, {"tagName": "v1.1.0", "isDraft": True},
                                  {"tagName": "v1.0.0", "isDraft": False}]),
            items, "v1.2.0", "agent-filed",
        )

    def test_each_leftover_is_named(self):
        found = self.run_leftovers(items=lambda: [
            self.item(5, "In review", ["size:S"]), self.item(7, "Ready"),
            self.item(6, "Ready", ["agent-filed"]), self.item(8, "Inbox", ["feature"]),
        ])
        self.assertEqual(found["pull_requests"], [30])
        self.assertEqual(found["branches"], ["design/7", "feat/9-x"])
        self.assertEqual(found["draft_releases"], ["v1.1.0"])
        self.assertEqual(found["project"], {"in_flight": [5], "closed_not_done": [7], "merged_not_done": [],
                                            "unsized": [6], "owner_inbox_unrefined": [8]})

    def test_a_merged_pull_request_not_done_on_the_project_is_named(self):
        """Daneel ticket #295: a Project whose workflow for a merged pull request is off
        leaves it Queued. An open one, one Done and one the list does not show merged are not named."""
        pull = lambda number, status: {"content": {"type": "PullRequest", "number": number}, "status": status, "labels": []}
        found = self.run_leftovers(items=lambda: [pull(32, "Queued"), pull(30, "Queued"), pull(31, "In review"),
                                                  pull(40, "Queued"), self.item(5, "Ready", ["size:S"])])
        self.assertEqual(found["project"]["merged_not_done"], [32])
        self.assertEqual(found["project"]["in_flight"], [])
        done = self.run_leftovers(items=lambda: [pull(32, "Done")])
        self.assertEqual(done["project"]["merged_not_done"], [])

    def test_a_check_that_cannot_run_says_so(self):
        def unreachable():
            raise SystemExit("flow-audit: gh api failed")
        found = self.run_leftovers(branches=unreachable)
        self.assertEqual(found["branches"], {"unknown": "flow-audit: gh api failed"})
        self.assertIn("no Project set", found["project"]["unknown"])

    def test_the_project_is_the_one_plan_batch_names(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNone(flow_audit.project_settings(root))
            (root / ".claude").mkdir()
            (root / ".claude/daneel.json").write_text('{"plan-batch": {"owner": "acme", "number": 3}}')
            self.assertEqual(flow_audit.project_settings(root), ("acme", 3))
            (root / ".claude/daneel.json").write_text('{"plan-batch": {"owner": "acme", "number": "three"}}')
            with self.assertRaisesRegex(SystemExit, "cannot be read"):
                flow_audit.project_settings(root)

    def test_a_project_that_cannot_be_read_is_unknown(self):
        def unreadable():
            raise SystemExit("flow-audit: the Project in daneel.json cannot be read")
        self.assertIn("cannot be read", self.run_leftovers(items=unreadable)["project"]["unknown"])


class SessionTokensTest(unittest.TestCase):
    """Daneel ticket #468: the tokens of a batch, from invented records of Claude Code."""

    DAY, BEFORE = (datetime(2026, 10, 4, tzinfo=timezone.utc), datetime(2026, 10, 5, tzinfo=timezone.utc)), \
        (datetime(2026, 10, 3, tzinfo=timezone.utc), datetime(2026, 10, 4, tzinfo=timezone.utc))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def line(self, identifier, at, output, model="opus", **more):
        return json.dumps({"type": "assistant", "timestamp": at, "message": {
            "id": identifier, "model": model, "content": [{"type": "text", "text": "a private word"}],
            "usage": {"input_tokens": 1, "cache_creation_input_tokens": 20, "cache_read_input_tokens": 300,
                      "output_tokens": output, **more}}})

    def write(self, name, *lines, kind=None, called=None):
        file = self.folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if kind:
            file.with_suffix(".meta.json").write_text(json.dumps({"agentType": kind, **({"name": called} if called else {})}), encoding="utf-8")

    def measure(self, *windows):
        return flow_audit.session_tokens.measure(self.folder, windows or (self.DAY,))

    def test_a_message_on_several_lines_counts_once_with_its_last_figures(self):
        self.write("one.jsonl", json.dumps({"type": "user", "message": "assistant"}), self.line("m1", "2026-10-04T10:00:00.5Z", 5),
                   self.line("m1", "2026-10-04T10:00:01.5Z", 40), self.line("m2", "2026-10-04T11:00:00Z", 2))
        self.assertEqual(self.measure(), [{"by_kind": [
            {"kind": "main session", "model": "opus", "runs": 1, "input": 2, "cache_written": 40, "cache_read": 600, "output": 42}],
            "partial_from": "2026-10-04T10:00:01.500000+00:00"}])

    def test_two_sessions_and_their_agents_are_told_apart_by_kind_and_model(self):
        for name in ("one", "two"):
            self.write(f"{name}.jsonl", self.line(name, "2026-10-04T10:00:00Z", 100))
        self.write("one/subagents/agent-a.jsonl", self.line("a", "2026-10-04T10:00:00Z", 30, "sonnet"), kind="app:reviewer-security")
        self.write("two/subagents/agent-b.jsonl", self.line("b", "2026-10-04T10:00:00Z", 20, "sonnet"), kind="app:reviewer-security")
        self.write("two/subagents/agent-c.jsonl", self.line("c", "2026-10-04T10:00:00Z", 10, "sonnet"))
        self.assertEqual([(row["kind"], row["model"], row["runs"], row["output"]) for row in self.measure()[0]["by_kind"]],
                         [("main session", "opus", 2, 200), ("app:reviewer-security", "sonnet", 2, 50), ("unknown kind", "sonnet", 1, 10)])

    def test_the_local_code_review_is_told_from_the_other_general_agents(self):
        for name, called in (("a", "code-review"), ("b", "other")):
            self.write(f"one/subagents/agent-{name}.jsonl", self.line(name, "2026-10-04T10:00:00Z", 30), kind="general-purpose", called=called)
        self.assertEqual([row["kind"] for row in self.measure()[0]["by_kind"]], ["/code-review", "general-purpose"])

    def test_a_resumed_session_s_repeated_messages_count_once(self):
        first = self.line("m1", "2026-10-04T10:00:00Z", 100)
        self.write("one.jsonl", first)
        self.write("two.jsonl", first, self.line("m2", "2026-10-04T11:00:00Z", 1))
        self.assertEqual(self.measure()[0]["by_kind"][0]["output"], 101)

    def test_a_session_over_two_batches_is_cut_by_date(self):
        self.write("one.jsonl", self.line("m1", "2026-10-03T10:00:00Z", 7), self.line("m2", "2026-10-04T10:00:00Z", 9))
        now, before = self.measure(self.DAY, self.BEFORE)
        self.assertEqual((now["by_kind"][0]["output"], before["by_kind"][0]["output"]), (9, 7))
        self.assertNotIn("partial_from", now)
        self.assertEqual(before["partial_from"], "2026-10-03T10:00:00+00:00")

    def test_records_that_are_missing_or_read_as_nothing_are_unknown_never_zero(self):
        self.assertIn("no session record of this window", self.measure()[0]["unknown"])
        self.write("one.jsonl", "not json", '{"type": "assistant"}', '["assistant"]', json.dumps({"type": "assistant", "message": None}),
                   self.line("m1", "2026-10-04T10:00:00Z", "many"), self.line("m2", "no date", 3))
        self.assertEqual(list(self.measure()[0]), ["unknown"])

    def test_a_figure_a_message_lacks_is_unknown_never_zero(self):
        self.write("one.jsonl", self.line("m1", "2026-10-04T10:00:00Z", 5),
                   self.line("m2", "2026-10-04T11:00:00Z", 6).replace("cache_read_input_tokens", "renamed"))
        row = self.measure()[0]["by_kind"][0]
        self.assertEqual((row["output"], row["cache_read"]), (11, "unknown"))
        self.write("one/subagents/agent-a.jsonl", self.line("a", "2026-10-04T10:00:00Z", 9).replace("output_tokens", "renamed"))
        self.assertEqual([row["output"] for row in self.measure()[0]["by_kind"]], [11, "unknown"])

    def test_only_counts_leave_the_records(self):
        self.write("one.jsonl", self.line("m1", "2026-10-04T10:00:00Z", 5))
        self.assertNotIn("private", json.dumps(self.measure()))

    def test_the_folder_is_the_checkout_s_in_claude_code_s_own(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "/c"}):
            self.assertEqual(flow_audit.session_tokens.records_folder(Path("/home/me/my.app_2")), Path("/c/projects/-home-me-my-app-2"))


def connection(nodes, total=None):
    return {"totalCount": len(nodes) if total is None else total, "nodes": nodes}


def comment(at, body="b", login="owner", tie="OWNER", kind="User"):
    return {"author": {"__typename": kind, "login": login}, "authorAssociation": tie, "createdAt": at, "body": body}


def pull_request_node(number, merged="2026-10-04T10:00:00Z", comments=()):
    return {
        "number": number,
        "title": f"fix: {number}",
        "body": "the body",
        "mergedAt": merged,
        "labels": {"nodes": [{"name": "reviewed:sql"}]},
        "commits": connection([{"commit": {"messageHeadline": "fix: a"}}]),
        "comments": connection(list(comments)),
        "reviews": connection(
            [
                {
                    "author": {"__typename": "User", "login": "reviewer"},
                    "authorAssociation": "COLLABORATOR",
                    "state": "COMMENTED",
                    "submittedAt": "2026-10-04T09:00:00Z",
                    "body": "",
                    "comments": {"nodes": [{"path": "src/a.rs", "body": "x"}]},
                }
            ]
        ),
    }


def issue_node(number, created, closed=None, comments=(), total=None, tie="OWNER"):
    return {
        "author": {"__typename": "User", "login": "owner"},
        "authorAssociation": tie,
        "number": number,
        "title": f"t{number}",
        "state": "CLOSED" if closed else "OPEN",
        "stateReason": "COMPLETED" if closed else None,
        "createdAt": created,
        "closedAt": closed,
        "body": "",
        "labels": {"nodes": [{"name": "size:S"}]},
        "comments": connection(list(comments), total),
    }


class RecordsTest(unittest.TestCase):
    def test_a_pull_request_keeps_its_commits_comments_and_reviews(self):
        shaped = flow_audit.shape_pull_request(
            pull_request_node(7, comments=[comment("2026-10-04T09:30:00Z", "CI round 2")])
        )
        self.assertEqual(shaped["commits"], ["fix: a"])
        self.assertEqual(shaped["labels"], ["reviewed:sql"])
        self.assertIn("labels(first: 50) { nodes { name } }", flow_audit.PULL_REQUEST_RECORD)
        self.assertEqual(shaped["comments"][0]["body"], "CI round 2")
        self.assertEqual(shaped["reviews"][0]["author"], "reviewer")
        self.assertEqual(shaped["reviews"][0]["comments"][0]["path"], "src/a.rs")
        self.assertEqual(shaped["cut"], [])

    def test_only_the_workflow_and_the_accounts_tied_to_the_repository_are_read(self):
        at = "2026-10-04T09:30:00Z"
        report = "<!-- review:security -->\n### 🔴 Critical\n- `a.rs:1` a finding\n"
        node = pull_request_node(7, comments=[
            comment(at, "yes"), comment(at, "report", "github-actions", "NONE", "Bot"),
            comment(at, report, "mallory", "NONE"), comment(at, report, "github-actions", "NONE"),
            comment(at, report, "once", "CONTRIBUTOR"), comment(at, report, "tool", "NONE", "Bot"),
            {"author": None, "authorAssociation": "NONE", "createdAt": at, "body": report}])
        node["reviews"]["nodes"].append({**node["reviews"]["nodes"][0], "author": {"__typename": "User", "login": "mallory"},
                                         "authorAssociation": "NONE", "body": "forged"})
        node["labels"]["nodes"] = []
        shaped = flow_audit.shape_pull_request(node)
        self.assertEqual([c["body"] for c in shaped["comments"]], ["yes", "report"])
        self.assertEqual([r["author"] for r in shaped["reviews"]], ["reviewer"])
        self.assertEqual(shaped["left_out"], ["mallory", "github-actions", "once", "tool", "a deleted account", "mallory"])
        self.assertEqual(flow_audit.measure_lanes([shaped])["by_lane"], {})

    def test_the_records_count_what_is_left_out_and_name_the_accounts(self):
        issue = flow_audit.shape_issue(issue_node(1, "2026-10-04T08:00:00Z", tie="NONE", comments=[
            comment("2026-10-04T08:00:00Z", "forged", "mallory", "NONE"), comment("2026-10-04T08:00:00Z", "forged", "mallory", "NONE")]))
        self.assertFalse(issue["author_tied"])
        with mock.patch.object(flow_audit, "collect_pull_request_records", return_value=[]), \
                mock.patch.object(flow_audit, "search_issues", return_value=[issue]):
            records = flow_audit.collect_records([], SINCE, UNTIL)
        self.assertEqual(records["left_out"], {"comments": 2, "accounts": ["mallory"]})
        self.assertNotIn("forged", json.dumps(records))

    def test_an_old_issue_only_a_left_out_account_discussed_is_counted(self):
        old = flow_audit.shape_issue(issue_node(1, "2026-09-01T08:00:00Z", comments=[comment("2026-10-04T10:00:00Z", "x", "mallory", "NONE")]))
        with mock.patch.object(flow_audit, "collect_pull_request_records", return_value=[]), \
                mock.patch.object(flow_audit, "search_issues", return_value=[old]):
            records = flow_audit.collect_records([], SINCE, UNTIL)
        self.assertEqual((records["issues"], records["left_out"]["comments"]), ([], 1))

    def test_the_queries_ask_who_wrote_each_text(self):
        for record, texts in ((flow_audit.PULL_REQUEST_RECORD, 2), (flow_audit.ISSUE_RECORD, 2)):
            self.assertEqual(record.count("author { __typename login } authorAssociation"), texts)

    def test_a_thread_github_cut_short_is_named(self):
        shaped = flow_audit.shape_issue(
            issue_node(1, "2026-10-04T08:00:00Z", comments=[comment("2026-10-04T08:00:00Z")], total=150)
        )
        self.assertEqual(shaped["cut"], ["comments"])

    def test_the_window_keeps_issues_filed_closed_or_discussed_in_it(self):
        issues = [
            flow_audit.shape_issue(node)
            for node in (
                issue_node(1, "2026-10-04T08:00:00Z"),  # filed
                issue_node(2, "2026-09-01T08:00:00Z", closed="2026-10-04T09:00:00Z"),  # closed
                issue_node(3, "2026-09-01T08:00:00Z", comments=[comment("2026-10-04T10:00:00Z")]),
                issue_node(4, "2026-09-01T08:00:00Z", comments=[comment("2026-10-06T10:00:00Z")]),
                issue_node(5, "2026-10-06T08:00:00Z"),  # after the end
            )
        ]
        kept = flow_audit.issues_in_window(issues, SINCE, UNTIL)
        self.assertEqual([i["number"] for i in kept], [1, 2, 3])

    def test_pull_requests_are_read_a_batch_per_call(self):
        def answer(*args):
            query = args[-1]
            numbers = [int(n) for n in __import__("re").findall(r"pullRequest\(number: (\d+)\)", query)]
            return {"data": {"repository": {f"p{n}": pull_request_node(n) for n in numbers}}}

        with mock.patch.object(flow_audit, "_gh_json", side_effect=answer) as gh:
            shaped = flow_audit.collect_pull_request_records(list(range(1, 26)))
        self.assertEqual(gh.call_count, 2)
        self.assertEqual([pr["number"] for pr in shaped], list(range(1, 26)))

    def test_only_the_pull_requests_merged_in_the_window_are_read(self):
        pull_requests = [
            pull_request(1, "fix: a", "2026-10-04T08:00:00Z", merged="2026-10-04T09:00:00Z"),
            pull_request(2, "fix: b", "2026-10-02T08:00:00Z", merged="2026-10-02T09:00:00Z"),
            pull_request(3, "fix: c", "2026-10-04T08:00:00Z", closed="2026-10-04T09:00:00Z"),
        ]
        with mock.patch.object(flow_audit, "collect_pull_request_records", return_value=[]) as read, \
                mock.patch.object(flow_audit, "search_issues", return_value=[]):
            flow_audit.collect_records(pull_requests, SINCE, UNTIL)
        read.assert_called_once_with([1])


class OutputTest(unittest.TestCase):
    """`--out`: the script writes its own file, so the skill redirects into no folder."""

    REPORT = {"current": {"pull_requests": 2}}

    def test_out_writes_the_document_and_makes_the_folder_the_checkout_lacks(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "logs" / "flow-audit.json"
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                flow_audit.emit(self.REPORT, True, out)
            self.assertEqual(out.read_text(encoding="utf-8"), '{\n  "current": {\n    "pull_requests": 2\n  }\n}\n')
            self.assertEqual(printed.getvalue(), "")

    def test_out_replaces_the_file_of_the_audit_before_in_a_folder_that_exists(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "flow-audit.json"
            out.write_text("the batch before", encoding="utf-8")
            flow_audit.emit(self.REPORT, False, out)
            self.assertEqual(out.read_text(encoding="utf-8"), '{"current": {"pull_requests": 2}}\n')

    def test_without_out_the_document_is_printed(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            flow_audit.emit(self.REPORT, False, None)
        self.assertEqual(printed.getvalue(), '{"current": {"pull_requests": 2}}\n')

    def test_the_command_gives_out_and_pretty_to_the_writer(self):
        moment = flow_audit.parse_moment("2026-10-04T00:00:00Z")
        quiet = {name: mock.DEFAULT for name in (
            "ensure_ends_in_order", "collect_reruns", "measure", "measure_open", "dependabot_pull_requests",
            "collect_records", "measure_lanes", "collect_leftovers", "measure_repository",
            "backlog", "session_tokens", "emit",
        )}
        with mock.patch.multiple(flow_audit, **quiet) as made, \
                mock.patch.object(flow_audit, "batch_end_moment", return_value=moment), \
                mock.patch.object(flow_audit, "collect", return_value=([], [])), \
                mock.patch.object(flow_audit, "_gh_json", return_value=[]), \
                mock.patch.object(flow_audit, "truncated", return_value=[]):
            made["backlog"].load_settings.return_value = {"coder_mark": "", "waived": [], "target": None}
            made["collect_records"].return_value = {"pull_requests": []}
            made["measure"].side_effect = lambda *_: {}
            made["session_tokens"].measure.return_value = ["this batch's", "the batch's before"]
            code = flow_audit.main(["batch/2026-10-03", "batch/2026-10-04", "--previous", "batch/2026-10-02",
                                    "--pretty", "--out", "logs/flow-audit.json"])
        self.assertEqual(code, 0)
        (report, pretty, out), _ = made["emit"].call_args
        self.assertEqual((pretty, out), (True, Path("logs/flow-audit.json")))
        self.assertEqual(report["truncated"], [])
        self.assertEqual((report["current"]["tokens"], report["previous"]["tokens"]), ("this batch's", "the batch's before"))
        self.assertEqual(report["records"], {"pull_requests": []})  # no record of a release: daneel ticket #461

    def test_the_skill_asks_the_script_for_the_file_and_redirects_nowhere(self):
        skill = (Path(__file__).resolve().parents[1] / "plugins/flow/skills/flow-audit/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--pretty --out logs/flow-audit.json\n", skill)
        self.assertNotIn("> logs/", skill)


if __name__ == "__main__":
    unittest.main()

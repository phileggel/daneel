"""app's proposal view: one page with a batch's mocks, or its spec changes, for the owner
to read before a gate asks for the yes. The script runs with a PATH that holds git and a
stand-in browser only: no test opens a real browser."""

import base64
import contextlib
import importlib.util
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/app/proposal-view/proposal-view.py"
MEASURE = Path(__file__).resolve().parents[1] / "plugins/flow/skills/flow-audit/scripts/flow-audit.py"
ASKED = ("the default browser was asked to open it, which is all that is known: if no page shows, the owner opens "
         "that path by hand; a browser that cannot read its folder needs `proposal-view.folder` in .claude/daneel.json")


def share(page) -> str:
    return (f"with the artifact tools, also give {page} as a private artifact, its next versions on the same one: its link goes before the "
            "question, and its comments are read before the answer is recorded; only the owner's are an answer")


SPEC = """# Invoices

An invoice is what a customer owes.

## Due date

- INV-010 An invoice is due 30 days after its issue date.
- INV-011 A due date on a weekend moves to the next Monday.

```text
# not a heading
kept: 1
```

## Reminders

- INV-020 A reminder is sent 7 days before the due date.
- INV-021 No reminder is sent for a paid invoice.

## Archive

- INV-030 A paid invoice is archived after 90 days.
"""


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def data(content: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(content).decode("ascii")


def text_of(page: str) -> str:
    """The page as its reader sees it: no tag, one line per block."""
    return re.sub(r"<[^>]+>", lambda tag: "\n" if tag[0].startswith(("<div", "<h", "<li", "<tr", "<p")) else "", page)


class View(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.bin = self.top / "bin"
        self.bin.mkdir()
        (self.bin / "git").symlink_to(shutil.which("git"))
        self.opened = self.top / "opened"
        self.browser = self.bin / "browser"
        self.browser.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >> "{self.opened}"\n')
        self.browser.chmod(0o755)
        # Whatever a test's settings leave webbrowser to find on PATH is this stand-in too.
        (self.bin / "xdg-open").symlink_to(self.browser)
        self.page = self.top / "scratchpad" / "page.html"
        self.work = self.top / "work"
        self.work.mkdir()

    def view(self, *args, display=True, browser=True, cwd=None):
        env = {"PATH": str(self.bin), "HOME": str(self.top), "GIT_CEILING_DIRECTORIES": str(self.top),
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        if display:
            env["DISPLAY"] = ":0"
        if display and browser:
            env["BROWSER"] = str(self.browser)
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.work, env=env,
                              capture_output=True, text=True)

    def written(self, *args, **options) -> str:
        result = self.view(*args, **options)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.page.read_text(encoding="utf-8")

    def checkout(self, name="draft", files=None):
        repo = self.top / name
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "user.email", "t@example.com")
        git(repo, "config", "user.name", "t")
        for path, text in (files or {"invoices.md": SPEC}).items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "start")
        return repo

    def edit(self, repo, old, new, path="invoices.md"):
        text = (repo / path).read_text(encoding="utf-8")
        self.assertIn(old, text)
        (repo / path).write_text(text.replace(old, new), encoding="utf-8")

    def keys(self, page: str) -> str:
        """The key points: what the page puts first."""
        return text_of(page.split('<section class="keys">')[1].split("</section>")[0])

    def proposal(self, name, files, notes=None):
        """A proposal's folder: each image holds its own name as bytes, so a test can tell which is where."""
        folder = self.top / name
        folder.mkdir(parents=True)
        for file in files:
            (folder / file).write_bytes(file.encode())
        for stem, note in (notes or {}).items():
            (folder / f"{stem}.md").write_text(note, encoding="utf-8")
        return folder

    def mocks(self, *folders, **options):
        return self.written("mocks", "--out", str(self.page), *map(str, folders), **options)


class TheMocksPage(View):
    def test_a_changed_state_shows_its_current_image_beside_the_proposed_one_in_both_themes(self):
        files = [f"orders-{theme}-rows{side}.png" for theme in ("light", "dark") for side in ("", "-current")]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "Adds: a Due column.\nOpen point: a narrow window."}))
        self.assertIn("rows — changed", text_of(page))
        rows = page.split('<section class="state">')[1].split("</section>")[0].split('<div class="sides">')[1:]
        self.assertEqual([re.findall(r'<span class="theme">([^<]*)</span>', row) + re.findall(r"<figcaption>([^<]*)</figcaption>", row) for row in rows],
                         [["light", "Current", "Proposed"], ["dark", "Current", "Proposed"]])
        for row, theme in zip(rows, ("light", "dark")):
            self.assertEqual(re.findall(r'src="([^"]+)"', row),
                             [data(f"orders-{theme}-rows-current.png".encode()), data(f"orders-{theme}-rows.png".encode())])

    def test_the_page_opens_on_the_proposal_then_its_states_with_no_key_points_and_no_note(self):
        files = ["orders-light-rows.png", "orders-dark-rows.png", "orders-light-rows-current.png",
                 "orders-dark-rows-current.png", "orders-light-empty.png", "orders-dark-empty.png"]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "Adds: a Due column.\nOpen point: a <b>narrow</b> window."}))
        self.assertNotIn("Key points", page)
        self.assertNotIn('class="keys"', page)
        self.assertNotIn("states:", text_of(page))
        self.assertEqual(text_of(page.split('<h2 id="p1">12</h2>')[1].split('<section class="state">')[0]).split(), ["orders", "empty", "—", "new"])
        for word in ("Open point", "Due column", "narrow", "No note"):
            self.assertNotIn(word, page)
        self.assertNotIn("<table", page)   # no column fixes two images side by side

    def test_what_the_capture_marked_is_drawn_over_the_images_which_stay_as_captured(self):
        files = [f"orders-{theme}-rows{side}.png" for theme in ("light", "dark") for side in ("", "-current")]
        folder = self.proposal("proposals/12", files, {"12": "n"})
        (folder / "orders.marks.json").write_text(json.dumps({
            "orders-light-rows.png": [[0.25, 0.5, 0.125, 0.1]],
            "orders-light-rows-current.png": [[0, 0, 1, 0.1], [0.5, 0.5, 0.1, 0.05]],
            "orders-dark-rows.png": [[0.25, 0.5, 0.125, 0.1]],
        }))
        page = self.mocks(folder)
        light, dark = page.split('<div class="sides">')[1:3]
        current, proposed = light.split("<figure>")[1:3]
        self.assertIn(f'<span class="marked"><img alt="orders-light-rows.png" src="{data(b"orders-light-rows.png")}">'
                      '<i class="mark added" style="left:25.00%;top:50.00%;width:12.50%;height:10.00%"></i></span>', proposed)
        self.assertIn('<figcaption>Proposed (outlined: added)</figcaption>', proposed)
        self.assertIn(f'<span class="marked"><img alt="orders-light-rows-current.png" src="{data(b"orders-light-rows-current.png")}">'
                      '<i class="mark removed" style="left:0.00%;top:0.00%;width:100.00%;height:10.00%"></i>'
                      '<i class="mark removed" style="left:50.00%;top:50.00%;width:10.00%;height:5.00%"></i></span>', current)
        self.assertIn('<figcaption>Current (crossed: removed)</figcaption>', current)
        current, proposed = dark.split("<figure>")[1:3]
        self.assertIn('<figcaption>Current</figcaption><img alt="orders-dark-rows-current.png"', current)
        self.assertNotIn("mark", current)
        self.assertIn('class="mark added"', proposed)

    def test_an_image_with_no_mark_is_shown_as_it_was_and_several_captures_marks_are_read(self):
        files = ["orders-light-rows.png", "orders-dark-rows.png", "settings-light-saved.png", "settings-dark-saved.png"]
        folder = self.proposal("proposals/12", files, {"12": "n"})
        self.assertNotIn('class="mark', self.mocks(folder))
        (folder / "orders.marks.json").write_text(json.dumps({"orders-light-rows.png": [[0, 0, 0.5, 0.5]], "orders-dark-rows.png": []}))
        (folder / "settings.marks.json").write_text(json.dumps({"settings-dark-saved.png": [[0.5, 0.5, 0.5, 0.5]]}))
        page = self.mocks(folder)
        self.assertEqual(page.count('class="mark added"'), 2)
        self.assertEqual(page.count('<span class="marked">'), 2)
        self.assertEqual(page.count("<img "), 4)

    def test_marks_that_are_not_the_capture_s_are_refused_and_no_page_written(self):
        folder = self.proposal("proposals/12", ["a-light-x.png", "a-dark-x.png"], {"12": "n"})
        for text, said in (("{", "is not JSON"), ("[]", "is not the capture's marks"), ('{"a-light-x.png": [[0, 0, 1]]}', "is not the capture's marks"),
                           ('{"a-light-x.png": [[0, 0, 1, "1"]]}', "is not the capture's marks"), ('{"a-light-x.png": {"x": 1}}', "is not the capture's marks")):
            with self.subTest(text):
                (folder / "a.marks.json").write_text(text)
                result = self.view("mocks", "--out", str(self.page), str(folder))
                self.assertEqual(result.returncode, 1)
                self.assertIn(said, result.stderr)
                self.assertFalse(self.page.exists())

    def test_a_new_state_has_no_current_column(self):
        page = self.mocks(self.proposal("proposals/12", ["orders-light-empty.png", "orders-dark-empty.png"], {"12": "n"}))
        self.assertIn("empty — new", text_of(page))
        self.assertNotIn("Current", page)
        self.assertEqual(len(re.findall(r"<img ", page)), 2)

    def state(self, page, name):
        """What the page holds from a state's heading to the end of its images."""
        return page.split(f"<h4>{name} — ")[1].split("</section>")[0]

    def test_a_state_with_a_theme_missing_says_so_above_its_images_and_no_other_state_does(self):
        files = ["orders-light-rows.png", "orders-light-rows-current.png", "orders-dark-rows-current.png",
                 "orders-light-empty.png", "orders-dark-empty.png"]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "n"}))
        rows = self.state(page, "rows")
        self.assertIn('<ul class="warn"><li>no dark mock</li></ul>', rows)
        self.assertLess(rows.index("no dark mock"), rows.index('<section class="state">'))
        self.assertIn('<span class="warn">missing</span>', rows)
        self.assertNotIn("warn", self.state(page, "empty"))

    def test_a_changed_state_with_no_current_image_in_a_theme_says_so_too(self):
        files = ["orders-light-rows.png", "orders-dark-rows.png", "orders-light-rows-current.png"]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "n"}))
        self.assertIn("<li>no dark image of the current state</li>", self.state(page, "rows"))

    def test_a_complete_proposal_has_no_warning(self):
        files = [f"orders-{theme}-rows{side}.png" for theme in ("light", "dark") for side in ("", "-current")]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "n"}))
        self.assertNotIn('class="warn"', page)

    def test_a_view_and_a_state_with_hyphens_in_their_names_pair_up(self):
        files = [f"order-list-{theme}-row-hover{side}.png" for theme in ("light", "dark") for side in ("", "-current")]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "n"}))
        shown = text_of(page)
        self.assertIn("order-list", shown)
        self.assertIn("row-hover — changed", shown)

    def test_several_proposals_share_one_page_each_under_its_heading(self):
        one = self.proposal("proposals/12", ["orders-light-rows.png", "orders-dark-rows.png"], {"12": "The note of twelve."})
        two = self.proposal("proposals/15", ["settings-light-saved.png", "settings-dark-saved.png"], {"15": "The note of fifteen."})
        page = self.mocks(one, two)
        self.assertIn("<title>Mocks 12, 15</title>", page)
        self.assertNotIn("Key points", page)
        first, second = page.split('<h2 id="p1">')[1].split('<h2 id="p2">')
        self.assertTrue(first.startswith("12</h2>"))
        self.assertIn(data(b"orders-light-rows.png"), first)
        self.assertTrue(second.startswith("15</h2>"))
        self.assertIn(data(b"settings-dark-saved.png"), second)
        self.assertNotIn("settings", first)

    def test_a_folder_several_proposals_share_is_one_proposal_per_note(self):
        files = ["12-light-rows.png", "12-dark-rows.png", "15-light-saved.png", "15-dark-saved.png"]
        page = self.mocks(self.proposal("screenshots/design", files, {"12": "The note of twelve.", "15": "The note of fifteen."}))
        self.assertIn("<title>Mocks 12, 15</title>", page)
        first, second = page.split('<h2 id="p1">')[1].split('<h2 id="p2">')
        self.assertTrue(first.startswith("12</h2>"))
        self.assertNotIn("15-light-saved.png", first)
        self.assertTrue(second.startswith("15</h2>"))
        self.assertIn(data(b"15-light-saved.png"), second)

    def test_a_folder_with_one_note_is_named_by_it(self):
        page = self.mocks(self.proposal("screenshots/design", ["12-light-rows.png", "12-dark-rows.png"], {"12": "n"}))
        self.assertIn("<title>Mocks 12</title>", page)

    def test_a_name_s_markup_is_shown_as_text(self):
        page = self.mocks(self.proposal("proposals/a&<b>", ["a-light-<i>.png", "a-dark-<i>.png"]))
        self.assertIn('<h2 id="p1">a&amp;&lt;b&gt;</h2>', page)
        self.assertIn("<h4>&lt;i&gt; — new</h4>", page)
        self.assertNotIn("<i>", page)

    def test_the_page_reads_no_file_beside_it_and_fetches_nothing(self):
        files = [f"orders-{theme}-rows{side}.png" for theme in ("light", "dark") for side in ("", "-current")]
        page = self.mocks(self.proposal("proposals/12", files, {"12": "See https://example.com/x for more."}))
        self.assertEqual([src for src in re.findall(r'src="([^"]*)"', page) if not src.startswith("data:")], [])
        self.assertEqual([href for href in re.findall(r'href="([^"]*)"', page) if not href.startswith("#")], [])
        for outside in ("<link", "<script", "<iframe", "url(", "@import"):
            self.assertNotIn(outside, page)

    def test_a_folder_with_no_mock_is_refused_and_no_page_written(self):
        result = self.view("mocks", "--out", str(self.page), str(self.proposal("proposals/12", ["notes.png"], {"12": "n"})))
        self.assertEqual(result.returncode, 1)
        self.assertIn("holds no mock", result.stderr)
        self.assertFalse(self.page.exists())
        self.assertFalse(self.opened.exists())

    def test_what_is_no_folder_is_refused(self):
        result = self.view("mocks", "--out", str(self.page), str(self.top / "nowhere"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a folder", result.stderr)


class ThePageTitle(View):
    """Whose page it is, on the browser's tab: the project, the version from the second on, the kind and its tickets."""

    def project(self, origin=None, name="work"):
        repo = self.top / name
        repo.mkdir(exist_ok=True)
        git(repo, "init", "-q", "-b", "main")
        if origin:
            git(repo, "remote", "add", "origin", origin)
        return repo

    def title(self, page: str) -> str:
        return page.split("<title>")[1].split("</title>")[0]

    def test_it_starts_with_the_project_named_by_its_origin(self):
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        for origin in ("git@github.com:acme/app.git", "https://github.com/acme/app.git", "https://github.com/acme/app/"):
            with self.subTest(origin):
                repo = self.project(origin, name=f"clone-{len(origin)}")
                page = self.mocks(folder, cwd=repo)
                self.assertEqual(self.title(page), "app · Mocks 12")
                self.assertIn("<h1>app · Mocks 12</h1>", page)

    def test_a_project_with_no_origin_is_named_by_its_folder_from_any_folder_of_it(self):
        repo = self.project()
        (repo / "src").mkdir()
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.assertEqual(self.title(self.mocks(folder, cwd=repo / "src")), "work · Mocks 12")

    def test_outside_a_checkout_it_names_no_project(self):
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.assertEqual(self.title(self.mocks(folder)), "Mocks 12")

    def test_a_page_that_shows_something_else_for_the_same_tickets_is_the_next_version(self):
        repo = self.project("git@github.com:acme/app.git")
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.assertEqual(self.title(self.mocks(folder, cwd=repo)), "app · Mocks 12")
        (folder / "invoice-light-idle.png").write_bytes(b"corrected")
        self.assertEqual(self.title(self.mocks(folder, cwd=repo)), "app · v2 · Mocks 12")
        (folder / "invoice-light-idle.png").write_bytes(b"corrected again")
        self.assertEqual(self.title(self.mocks(folder, cwd=repo)), "app · v3 · Mocks 12")

    def test_a_page_written_again_with_nothing_changed_keeps_its_version(self):
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.mocks(folder)
        (folder / "invoice-light-idle.png").write_bytes(b"corrected")
        self.assertEqual(self.title(self.mocks(folder)), "v2 · Mocks 12")
        self.assertEqual(self.title(self.mocks(folder)), "v2 · Mocks 12")

    def test_the_version_is_counted_over_the_folder_whatever_the_page_s_name(self):
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.mocks(folder)
        (folder / "invoice-light-idle.png").write_bytes(b"corrected")
        other = self.page.with_name("again.html")
        self.assertEqual(self.view("mocks", "--out", str(other), str(folder)).returncode, 0)
        self.assertEqual(self.title(other.read_text(encoding="utf-8")), "v2 · Mocks 12")

    def test_other_tickets_another_kind_or_another_project_start_at_the_first_version(self):
        repo = self.project("git@github.com:acme/app.git")
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.mocks(folder, cwd=repo)
        first = self.page.read_text(encoding="utf-8")
        self.page.with_name("kept.html").write_text(first, encoding="utf-8")
        self.assertEqual(self.title(self.mocks(self.proposal("15", ["order-light-idle.png", "order-dark-idle.png"]), cwd=repo)), "app · Mocks 15")
        self.assertEqual(self.title(self.mocks(self.proposal("other/12", ["invoice-light-new.png", "invoice-dark-new.png"]),
                                               cwd=self.project("git@github.com:acme/site.git", name="site"))), "site · Mocks 12")
        draft = self.checkout()
        self.edit(draft, "due 30 days", "due 45 days")
        page = self.written("diff", "--out", str(self.page), "--for", "12", str(draft), cwd=repo)
        self.assertEqual(self.title(page), "app · Spec 12")

    def test_a_spec_page_names_the_tickets_it_is_given(self):
        draft = self.checkout()
        self.edit(draft, "due 30 days", "due 45 days")
        page = self.written("diff", "--out", str(self.page), "--for", "870, 876,", str(draft))
        self.assertEqual(self.title(page), "Spec 870, 876")
        self.edit(draft, "due 45 days", "due 60 days")
        self.assertEqual(self.title(self.written("diff", "--out", str(self.page), "--for", "870,876", str(draft))), "v2 · Spec 870, 876")

    def test_a_page_that_is_no_proposal_page_or_cannot_be_read_counts_for_nothing(self):
        self.page.parent.mkdir()
        (self.page.parent / "other.html").write_text("<title>Mocks 12</title>", encoding="utf-8")
        (self.page.parent / "broken.html").symlink_to(self.top / "nowhere.html")
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.assertEqual(self.title(self.mocks(folder)), "Mocks 12")

    def test_a_title_s_markup_is_shown_as_text(self):
        repo = self.project(name="a&b")
        folder = self.proposal("12", ["invoice-light-idle.png", "invoice-dark-idle.png"])
        self.mocks(folder, cwd=repo)
        (folder / "invoice-light-idle.png").write_bytes(b"corrected")
        page = self.mocks(folder, cwd=repo)
        self.assertIn("<title>a&amp;b · v2 · Mocks 12</title>", page)


class TheDiffPage(View):
    def diff(self, *args, **options):
        return self.written("diff", "--out", str(self.page), *map(str, args), **options)

    def test_a_changed_line_sits_under_its_section_with_its_changed_words_marked(self):
        repo = self.checkout()
        self.edit(repo, "due 30 days", "due 45 days")
        page = self.diff(repo)
        self.assertIn("invoices.md, changed: Invoices › Due date +1 −1", self.keys(page))
        self.assertIn('<div class="del">- - INV-010 An invoice is due <del>30</del> days after its issue date.</div>', page)
        self.assertIn('<div class="add">+ - INV-010 An invoice is due <ins>45</ins> days after its issue date.</div>', page)
        self.assertIn("<title>Spec draft</title>", page)

    def test_a_key_point_links_to_its_section(self):
        repo = self.checkout()
        self.edit(repo, "due 30 days", "due 45 days")
        page = self.diff(repo)
        self.assertIn('<a href="#s1">Invoices › Due date</a>', page)
        self.assertIn('<h3 id="s1">Invoices › Due date', page)

    def test_a_line_rewritten_whole_has_no_word_marked(self):
        repo = self.checkout()
        self.edit(repo, "- INV-030 A paid invoice is archived after 90 days.", "- INV-031 Nothing is ever deleted.")
        page = self.diff(repo)
        self.assertIn('<div class="add">+ - INV-031 Nothing is ever deleted.</div>', page)
        self.assertNotIn("<ins>", page)

    def test_each_section_that_changes_is_named_and_one_that_does_not_is_left_out(self):
        repo = self.checkout()
        self.edit(repo, "- INV-021 No reminder is sent for a paid invoice.\n",
                  "- INV-021 No reminder is sent for a paid invoice.\n- INV-022 A second reminder follows the due date.\n")
        self.edit(repo, "- INV-030 A paid invoice is archived after 90 days.\n", "")
        keys = self.keys(self.diff(repo))
        self.assertIn("Invoices › Reminders +1 −0 · Invoices › Archive +0 −1", keys)
        self.assertNotIn("Due date", keys)

    def test_a_section_reached_by_context_lines_only_is_left_out(self):
        repo = self.checkout()
        self.edit(repo, "## Archive\n\n- INV-030 A paid", "## Archive\n\n- INV-030 An unpaid")
        page = self.diff(repo)
        self.assertEqual(re.findall(r'<h3 id="s\d+">([^<]*)<', page), ["Invoices › Archive "])
        self.assertNotIn("INV-021", page.split("</section>")[1], "the lines above the heading belong to Reminders")

    def test_two_changes_far_apart_in_one_section_are_one_section_with_a_gap(self):
        body = "".join(f"- LINE-{number:03} stays.\n" for number in range(40))
        repo = self.checkout(files={"rules.md": "# Rules\n\n" + body})
        self.edit(repo, "LINE-002 stays", "LINE-002 moves", "rules.md")
        self.edit(repo, "LINE-035 stays", "LINE-035 moves", "rules.md")
        page = self.diff(repo)
        self.assertIn("Rules +2 −2", self.keys(page))
        self.assertEqual(page.count('<div class="gap">'), 1)
        self.assertNotIn("LINE-020", page)

    def test_a_heading_inside_a_code_fence_is_no_section(self):
        repo = self.checkout()
        self.edit(repo, "kept: 1", "kept: 2")
        keys = self.keys(self.diff(repo))
        self.assertIn("Invoices › Due date +1 −1", keys)
        self.assertNotIn("not a heading", keys)

    def test_a_line_above_the_first_heading_has_its_own_place(self):
        repo = self.checkout(files={"rules.md": "A first line.\n\n# Rules\n\n- R-1 A rule.\n"})
        self.edit(repo, "A first line.", "Another first line.", "rules.md")
        self.assertIn("(before the first heading) +1 −1", self.keys(self.diff(repo)))

    def test_a_new_file_is_shown_whole_though_git_diff_leaves_it_out(self):
        repo = self.checkout()
        (repo / "credit-notes.md").write_text("# Credit notes\n\n- CRN-001 A credit note names its invoice.\n", encoding="utf-8")
        self.assertEqual(git(repo, "diff"), "")
        page = self.diff(repo)
        self.assertIn("credit-notes.md, added: Credit notes +3 −0", self.keys(page))
        self.assertIn('<div class="add">+ - CRN-001 A credit note names its invoice.</div>', page)

    def test_a_new_file_in_a_new_folder_is_shown_too(self):
        repo = self.checkout()
        (repo / "returns").mkdir()
        (repo / "returns/refunds.md").write_text("# Refunds\n\n- REF-001 A refund names its invoice.\n", encoding="utf-8")
        page = self.diff(repo)
        self.assertIn("returns/refunds.md, added: Refunds +3 −0", self.keys(page))

    def test_a_removed_file_is_shown_as_removed(self):
        repo = self.checkout(files={"invoices.md": SPEC, "old.md": "# Old\n\n- OLD-1 A rule that goes.\n"})
        (repo / "old.md").unlink()
        page = self.diff(repo)
        self.assertIn("old.md, removed: Old +0 −3", self.keys(page))
        self.assertIn('<div class="del">- - OLD-1 A rule that goes.</div>', page)

    def test_a_renamed_file_shows_only_what_changed_in_it(self):
        repo = self.checkout()
        git(repo, "mv", "invoices.md", "billing.md")
        self.edit(repo, "due 30 days", "due 45 days", "billing.md")
        page = self.diff(repo)
        self.assertIn("billing.md, changed: Invoices › Due date +1 −1", self.keys(page))
        self.assertNotIn("invoices.md", self.keys(page))

    def test_a_staged_change_is_shown_too(self):
        repo = self.checkout()
        self.edit(repo, "due 30 days", "due 45 days")
        git(repo, "add", "-A")
        self.assertIn("Invoices › Due date +1 −1", self.keys(self.diff(repo)))

    def test_a_binary_file_is_named_and_not_shown(self):
        repo = self.checkout()
        (repo / "logo.bin").write_bytes(b"\0\1\2")
        page = self.diff(repo)
        self.assertIn("logo.bin, added", self.keys(page))
        self.assertIn("A binary file: not shown.", page)

    def test_a_folder_inside_a_checkout_shows_that_folder_s_change_only(self):
        repo = self.checkout("project", {"docs/spec/invoices.md": SPEC, "src/notes.md": "# Notes\n\nA line.\n"})
        self.edit(repo, "due 30 days", "due 45 days", "docs/spec/invoices.md")
        self.edit(repo, "A line.", "Another line.", "src/notes.md")
        (repo / "src/new.md").write_text("# New\n", encoding="utf-8")
        page = self.diff("docs/spec", cwd=repo)
        self.assertIn("docs/spec/invoices.md, changed: Invoices › Due date +1 −1", self.keys(page))
        self.assertNotIn("notes.md", page)
        self.assertNotIn("new.md", page)
        self.assertIn("<title>project · Spec spec</title>", page)

    def test_several_checkouts_share_one_page_and_one_with_no_change_says_so(self):
        one, two = self.checkout("draft-12"), self.checkout("draft-15")
        self.edit(one, "due 30 days", "due 45 days")
        keys = self.keys(self.diff(one, two))
        self.assertIn("draft-12 1 file changed", keys)
        self.assertRegex(keys, r"draft-15 0 files changed\s+No change\.")

    def test_no_change_in_any_checkout_is_refused_and_no_page_written(self):
        result = self.view("diff", "--out", str(self.page), str(self.checkout()))
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing to show", result.stderr)
        self.assertFalse(self.page.exists())
        self.assertFalse(self.opened.exists())

    def test_a_folder_that_is_no_checkout_is_refused(self):
        result = self.view("diff", "--out", str(self.page), str(self.work))
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a folder under git", result.stderr)

    def test_a_rule_s_markup_is_shown_as_text(self):
        repo = self.checkout()
        self.edit(repo, "due 30 days", "due <b>45</b> days & more")
        page = self.diff(repo)
        self.assertIn("&lt;b&gt;", page)
        self.assertNotIn("<b>", page)

    def test_the_page_reads_no_file_beside_it_and_fetches_nothing(self):
        repo = self.checkout()
        self.edit(repo, "due 30 days", "due 45 days, see https://example.com/x")
        page = self.diff(repo)
        self.assertEqual(re.findall(r'src="([^"]*)"', page), [])
        self.assertEqual([href for href in re.findall(r'href="([^"]*)"', page) if not href.startswith("#")], [])
        for outside in ("<link", "<script", "<iframe", "<img", "url(", "@import"):
            self.assertNotIn(outside, page)


RULES = """# Orders

An order is what a customer asked for.

## Rules

**ORD-120 — Cancelling**: a customer cancels an order until it ships. A cancelled
order keeps its number, and its lines are released to stock the same day.

**ORD-121 — Refund**

A refund is paid within 14 days.

- by the *same* means as the payment;
- never in `cash` above 100.

**ORD-122 — Archive**

A shipped order is archived after 90 days.

## States

| ID | From | To | When |
| --- | --- | --- | --- |
| ORD-200 | draft | placed | the customer confirms |
| ORD-201 | placed | shipped | the parcel leaves |

## Notes

Orders are kept ten years.
"""


class TheRulePage(View):
    """A spec file that holds rules is read side by side, by rule."""

    def diff(self, *edits, name="draft"):
        repo = self.checkout(name, {"orders.md": RULES})
        for old, new in edits:
            self.edit(repo, old, new, path="orders.md")
        return self.written("diff", "--out", str(self.page), str(repo))

    def row(self, page: str, label: str) -> tuple[str, str]:
        """The row of that label: its before and its after, as HTML."""
        found = re.search(rf'<tr class="\w+" id="s\d+"><th>{re.escape(label)}<span>\w+</span></th><td class="before">(.*?)</td><td class="after">(.*?)</td></tr>\n', page, re.S)
        self.assertIsNotNone(found, label)
        return found[1], found[2]

    def labels(self, page: str) -> list[str]:
        return re.findall(r'<tr class="(\w+)" id="s\d+"><th>([^<]+)<span>', page)

    def test_a_changed_rule_is_one_row_before_on_the_left_after_on_the_right(self):
        page = self.diff(("within 14 days", "within 10 days"))
        self.assertEqual(self.labels(page), [("changed", "ORD-121")])
        before, after = self.row(page, "ORD-121")
        self.assertIn("A refund is paid within <del>14</del> days.", before)
        self.assertIn("A refund is paid within <ins>10</ins> days.", after)
        self.assertNotIn("<ins>", before)
        self.assertNotIn("<del>", after)
        self.assertIn("<thead><tr><th></th><th>Before</th><th>After</th></tr></thead>", page)
        self.assertNotIn('class="diff"', page)

    def test_a_rule_is_shown_whole_with_the_paragraphs_and_the_list_under_its_title(self):
        before, after = self.row(self.diff(("above 100", "above 150")), "ORD-121")
        for side in (before, after):
            self.assertIn('<div class="title"><strong>ORD-121 — Refund</strong></div>', side)
            self.assertIn("A refund is paid within 14 days.", side)
            self.assertIn("by the <em>same</em> means as the payment;", side)
        self.assertIn("never in <code>cash</code> above <ins>150</ins>.", after)

    def test_the_rule_s_section_heads_its_row_and_the_key_points_link_to_it(self):
        page = self.diff(("within 14 days", "within 10 days"))
        self.assertIn('<tr class="section"><th colspan="3">Orders › Rules</th></tr>\n<tr class="changed" id="s1">', page)
        self.assertIn('orders.md, changed: ORD-121 changed', self.keys(page))
        self.assertIn('<a href="#s1">ORD-121</a>', page)

    def test_a_new_rule_has_no_before_and_a_removed_one_no_after(self):
        page = self.diff(("**ORD-122 — Archive**\n\nA shipped order is archived after 90 days.\n\n", ""),
                         ("## States", "**ORD-123 — Returns**\n\nA parcel comes back within 30 days.\n\n## States"))
        self.assertEqual(self.labels(page), [("removed", "ORD-122"), ("new", "ORD-123")])
        before, after = self.row(page, "ORD-122")
        self.assertIn("A shipped order is archived after 90 days.", before)
        self.assertEqual(after, '<span class="none">—</span>')
        before, after = self.row(page, "ORD-123")
        self.assertEqual(before, '<span class="none">—</span>')
        self.assertIn("A parcel comes back within 30 days.", after)
        self.assertNotIn("<ins>", after)

    def test_hard_wrapped_lines_are_joined_and_a_title_stands_on_its_own_line(self):
        before, after = self.row(self.diff(("until it ships", "until it is packed")), "ORD-120")
        self.assertEqual(before, '<div class="title"><strong>ORD-120 — Cancelling</strong></div><div class="blank"></div>'
                                 '<div class="text">a customer cancels an order until it <del>ships</del>. A cancelled order keeps '
                                 'its number, and its lines are released to stock the same day.</div>')
        self.assertIn("until it <ins>is packed</ins>. A cancelled order keeps", after)

    def test_a_rule_wrapped_at_another_place_is_no_change(self):
        """Only the wrapping moved: no row for the rule, and the file falls back to its lines."""
        page = self.diff(("it ships. A cancelled\norder keeps", "it ships. A\ncancelled order keeps"))
        self.assertEqual(self.labels(page), [])
        self.assertIn('class="diff"', page)
        page = self.diff(("it ships. A cancelled\norder keeps", "it ships. A\ncancelled order keeps"), ("within 14 days", "within 10 days"), name="second")
        self.assertEqual(self.labels(page), [("changed", "ORD-121")])

    def test_a_long_line_is_shown_one_sentence_per_line(self):
        long = "A parcel comes back within 30 days. " * 3 + "It is checked; then it is put back in stock. A refund follows: The customer is told."
        page = self.diff(("## States", f"**ORD-123 — Returns**\n\n{long}\n\n- {long}\n\n## States"))
        _, after = self.row(page, "ORD-123")
        self.assertEqual(after.count('<div class="text">A parcel comes back within 30 days.</div>'), 3)
        self.assertIn('<div class="text">It is checked; then it is put back in stock.</div><div class="text">A refund follows:</div>'
                      '<div class="text">The customer is told.</div>', after)
        self.assertIn('<div class="item">• A parcel comes back within 30 days.</div><div class="more">A parcel comes back', after)

    def test_a_short_line_keeps_its_sentences_together(self):
        _, after = self.row(self.diff(("within 14 days.", "within 10 days. Never later.")), "ORD-121")
        self.assertIn('<div class="text">A refund is paid within <ins>10</ins> days<ins>. Never later</ins>.</div>', after)

    def test_a_changed_table_row_is_a_small_table_under_its_header_marked_in_its_cell(self):
        page = self.diff(("the parcel leaves", "the carrier takes the parcel"))
        self.assertEqual(self.labels(page), [("changed", "ORD-201")])
        before, after = self.row(page, "ORD-201")
        head = '<table class="cells"><tr><th>ID</th><th>From</th><th>To</th><th>When</th></tr>'
        self.assertEqual(before, head + '<tr><td class="id">ORD-201</td><td>placed</td><td>shipped</td><td>the parcel <del>leaves</del></td></tr></table>')
        self.assertEqual(after, head + '<tr><td class="id">ORD-201</td><td>placed</td><td>shipped</td><td>the <ins>carrier takes the</ins> parcel</td></tr></table>')
        self.assertNotIn("| ORD-201 |", page)
        self.assertIn('<th colspan="3">Orders › States</th>', page)

    def test_a_table_s_changed_header_is_a_row_of_its_own(self):
        page = self.diff(("| ID | From | To | When |", "| ID | From | To | Trigger |"))
        self.assertEqual(self.labels(page), [("changed", "table")])
        _, after = self.row(page, "table")
        self.assertIn("<th><ins>Trigger</ins></th>", after)

    def test_a_paragraph_outside_any_rule_is_paired_and_shown_under_its_section(self):
        page = self.diff(("kept ten years.", "kept ten years, then deleted."))
        self.assertEqual(self.labels(page), [("changed", "text")])
        self.assertIn('<th colspan="3">Orders › Notes</th>', page)
        self.assertIn("Orders are kept ten years<ins>, then deleted</ins>.", self.row(page, "text")[1])
        self.assertIn('<a href="#s1">Notes (text)</a>', page)

    def test_a_renamed_heading_is_shown_and_its_unchanged_rules_are_not(self):
        page = self.diff(("## States", "## Transitions"))
        self.assertEqual(self.labels(page), [("rewritten", "heading")])
        before, after = self.row(page, "heading")
        self.assertEqual((before, after), ('<div class="title">## States</div>', '<div class="title">## Transitions</div>'))

    def test_a_rule_rewritten_whole_has_no_word_marked(self):
        page = self.diff(("A shipped order is archived after 90 days.", "Nothing is ever deleted from the books."))
        self.assertEqual(self.labels(page), [("rewritten", "ORD-122")])
        self.assertNotRegex("".join(self.row(page, "ORD-122")), "<ins>|<del>")

    def test_a_marker_that_changed_marks_what_it_holds(self):
        _, after = self.row(self.diff(("within 14 days", "within **14** days")), "ORD-121")
        self.assertIn("within <strong><ins>14</ins></strong> days.", after)

    def test_a_rule_s_markup_is_shown_as_text_and_code_keeps_its_stars(self):
        _, after = self.row(self.diff(("above 100", "above <b>150</b> & `a*b*c` | more")), "ORD-121")
        self.assertIn("&lt;b&gt;", after)
        self.assertIn("&amp;", after)
        self.assertIn("<code><ins>a*b*c</ins></code>", after)
        self.assertNotIn("<b>", after)

    def test_a_code_fence_in_a_rule_is_left_as_it_is(self):
        page = self.diff(("## States", "**ORD-123 — Export**\n\nThe file reads:\n\n```text\n  id;   **total**\n\n  7;    12\n```\n\n## States"))
        _, after = self.row(page, "ORD-123")
        self.assertIn('<div class="code">```text</div><div class="code">  id;   **total**</div><div class="code"></div>'
                      '<div class="code">  7;    12</div><div class="code">```</div>', after)

    def test_a_nested_item_keeps_its_indent(self):
        _, after = self.row(self.diff(("- never in `cash` above 100.", "- never in `cash` above 100:\n  - but for a\n    return in a shop.")), "ORD-121")
        self.assertIn('<div class="item deep"><ins>• but for a return in a shop</ins>.</div>', after)

    def test_a_rule_that_moved_and_did_not_change_has_no_row(self):
        page = self.diff(("**ORD-122 — Archive**\n\nA shipped order is archived after 90 days.\n\n", ""),
                         ("## Notes", "**ORD-122 — Archive**\n\nA shipped order is archived after 90 days.\n\n## Notes"),
                         ("within 14 days", "within 10 days"))
        self.assertEqual(self.labels(page), [("changed", "ORD-121")])

    def test_a_new_file_of_rules_shows_every_rule_as_new(self):
        repo = self.checkout()
        (repo / "orders.md").write_text(RULES, encoding="utf-8")
        page = self.written("diff", "--out", str(self.page), str(repo))
        rules = [label for status, label in self.labels(page) if label.startswith("ORD-")]
        self.assertEqual(rules, ["ORD-120", "ORD-121", "ORD-122", "ORD-200", "ORD-201"])
        self.assertEqual({status for status, _ in self.labels(page)}, {"new"})

    def test_a_file_with_no_rule_and_a_file_that_is_no_markdown_keep_the_view_by_line(self):
        repo = self.checkout(files={"orders.md": RULES, "invoices.md": SPEC, "orders.txt": RULES})
        self.edit(repo, "within 14 days", "within 10 days", path="orders.md")
        self.edit(repo, "within 14 days", "within 10 days", path="orders.txt")
        self.edit(repo, "due 30 days", "due 45 days")
        page = self.written("diff", "--out", str(self.page), str(repo))
        self.assertEqual(self.labels(page), [("changed", "ORD-121")])
        self.assertEqual(page.count('<div class="diff">'), 2)
        self.assertIn("invoices.md, changed: Invoices › Due date +1 −1", self.keys(page))
        self.assertIn("orders.txt, changed: Orders › Rules +1 −1", self.keys(page))

    def test_the_page_reads_no_file_beside_it_and_fetches_nothing(self):
        page = self.diff(("within 14 days", "within 10 days, see https://example.com/x and ![a](https://example.com/a.png)"))
        self.assertEqual(re.findall(r'src="([^"]*)"', page), [])
        self.assertEqual([href for href in re.findall(r'href="([^"]*)"', page) if not href.startswith("#")], [])
        for outside in ("<link", "<script", "<iframe", "<img", "url(", "@import"):
            self.assertNotIn(outside, page)


EXAMPLES = RULES + """
## Examples

| ID | Situation | Result |
| --- | --- | --- |
| ORD-120-E1 | An order placed, not packed | Cancelled; its lines go back to stock |
| ORD-121-E1 | A refund of 80 paid by card | Paid back on the card within 14 days |
"""


BACKEND_RULES = """# Backend rules

## Layers

**B1** — A service never calls another context's repository.

**B2** — An amount is an integer of cents (ADR-001).

## Not a finding

- A `clone()` on a value of three fields.
"""
FRONTEND_RULES = """# Frontend rules

- **F1** A component holds no business rule.
- **F2** Every text goes through `t()`:
  the key is the component's name.
- A note that is no rule.

Not a finding for the frontend lane: a missing label on a decorative icon.
"""
ADR = "# ADR-001 Integer amounts\n\nCents, never floats.\n"
SETTINGS = {"review": {"rules": {"backend": ["docs/backend-rules.md"], "frontend": ["docs/frontend-rules.md", "docs/backend-rules.md"],
                                 "spec": ["docs/spec/README.md"], "adr": ["docs/decisions/README.md"]}}}


def entry(path, text):
    """The line of a "not a finding" line that waits: its key is the words and six characters of its own."""
    return f"  created not a finding {hashlib.sha1(text.encode('utf-8')).hexdigest()[:6]}, {path}: {text}"


class TheRulesGate(View):
    """`rules`: the project's rules documents and ADRs, by rule, and what of their change
    waits for the owner's yes."""

    WAITS = "Waits for the owner's yes (loop § 2):"
    NOTHING = "Nothing waits for the owner's yes: no rule and no ADR is created or removed."

    def project(self, settings=SETTINGS, **files):
        return self.checkout("acme", {
            ".claude/daneel.json": json.dumps(settings), "docs/backend-rules.md": BACKEND_RULES, "docs/frontend-rules.md": FRONTEND_RULES,
            "docs/spec/README.md": "# Spec\n\n**ORD-010 — Order**\n\nAn order has a line.\n",
            "docs/decisions/README.md": "# ADRs\n", "docs/decisions/001-integer-amounts.md": ADR, **files})

    def said(self, repo, *args):
        result = self.view("rules", *args, cwd=repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def labels(self, page: str) -> list[tuple[str, str]]:
        return re.findall(r'<tr class="(\w+)" id="s\d+"><th>([^<]+)<span>', page)

    def test_a_branch_that_leaves_the_rules_alone_has_nothing_that_waits(self):
        repo = self.project()
        self.assertEqual(self.said(repo), [self.NOTHING])
        self.assertEqual(self.said(repo, "--keys"), [])
        result = self.view("rules", "--out", str(self.page), cwd=repo)
        self.assertEqual((result.returncode, result.stderr.strip()),
                         (1, "proposal-view: no rules document and no ADR changed: there is nothing to show"))
        self.assertFalse(self.page.exists())

    def test_a_rule_created_or_removed_waits_by_its_id_and_a_changed_one_does_not(self):
        repo = self.project()
        self.edit(repo, "integer of cents (ADR-001).", "integer of cents, never a float (ADR-001).\n\n**B3** — A use case takes its services.",
                  path="docs/backend-rules.md")
        self.edit(repo, "- **F1** A component holds no business rule.\n", "", path="docs/frontend-rules.md")
        self.edit(repo, "the key is the component's name.", "the key is the feature's name.", path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, "  created B3, docs/backend-rules.md", "  removed F1, docs/frontend-rules.md"])
        self.assertEqual(self.said(repo, "--keys"), ["B3", "F1"])

    def test_a_rule_moved_to_another_rules_document_was_neither_created_nor_removed(self):
        repo = self.project()
        self.edit(repo, "- **F1** A component holds no business rule.\n", "", path="docs/frontend-rules.md")
        self.edit(repo, "## Not a finding", "- **F1** A component holds no business rule.\n\n## Not a finding", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.NOTHING])

    def test_a_line_added_to_what_is_not_a_finding_waits_under_its_heading_or_as_its_own_paragraph(self):
        repo = self.project()
        self.edit(repo, "- A `clone()` on a value of three fields.", "- A `clone()` on a value of\n  three fields.\n- An `unwrap()` in a test.",
                  path="docs/backend-rules.md")
        self.edit(repo, "a missing label on a decorative icon.", "a missing label on a decorative icon.\n\nNot a finding: a `div` that wraps one child.",
                  path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [
            self.WAITS, entry("docs/backend-rules.md", "An `unwrap()` in a test."),
            entry("docs/frontend-rules.md", "Not a finding: a `div` that wraps one child.")])
        keys = ["not a finding " + hashlib.sha1(line.encode("utf-8")).hexdigest()[:6]
                for line in ("An `unwrap()` in a test.", "Not a finding: a `div` that wraps one child.")]
        self.assertEqual(self.said(repo, "--keys"), keys)  # a key per line: one added after the owner's yes is not validated by it
        self.assertEqual(len(set(keys)), 2)

    def test_a_paragraph_that_says_what_is_not_a_finding_waits_even_right_after_a_rule(self):
        """A paragraph after a rule is read as the rule's: this one is not, or it would pass as a changed rule."""
        repo = self.project()
        self.edit(repo, "integer of cents (ADR-001).", "integer of cents (ADR-001).\n\nNot a finding: a float in a test's fixture.",
                  path="docs/backend-rules.md")
        self.edit(repo, "- A note that is no rule.\n", "", path="docs/frontend-rules.md")
        self.edit(repo, "  the key is the component's name.", "  the key is the component's name.\n\n*Not a finding*: a key shared by two components.",
                  path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [
            self.WAITS, entry("docs/backend-rules.md", "Not a finding: a float in a test's fixture."),
            entry("docs/frontend-rules.md", "*Not a finding*: a key shared by two components.")])

    def test_what_is_not_a_finding_is_read_at_any_depth_under_its_heading_whatever_its_words_and_in_a_table(self):
        document = ("# Rules\n\n## What is not a finding\n\n- A `clone()`.\n\n### SQL\n\n- A query built by `format!` in a test.\n\n"
                    "| Case | Why |\n| --- | --- |\n| A wide `SELECT` | read once |\n\n## Layers\n\nNothing here.\n")
        repo = self.project(**{"docs/backend-rules.md": document})
        self.edit(repo, "- A query built by `format!` in a test.", "- A query built by `format!` in a test.\n- A `LIMIT` with no order.", path="docs/backend-rules.md")
        self.edit(repo, "| A wide `SELECT` | read once |", "| A wide `SELECT` | read once |\n| A missing index | a table of ten rows |", path="docs/backend-rules.md")
        self.edit(repo, "Nothing here.", "Nothing here, nor there.", path="docs/backend-rules.md")  # another section: not read
        self.assertEqual(self.said(repo), [
            self.WAITS, entry("docs/backend-rules.md", "A `LIMIT` with no order."),
            entry("docs/backend-rules.md", "| A missing index | a table of ten rows |")])

    def test_a_list_that_a_not_a_finding_paragraph_introduces_is_read_with_it(self):
        document = "# Rules\n\n**B1** — A rule.\n\nNot a finding for the backend lane:\n\n- A `clone()`.\n\nAnother paragraph.\n\n- An item of another list.\n"
        repo = self.project(**{"docs/backend-rules.md": document})
        self.edit(repo, "- A `clone()`.", "- A `clone()`.\n- An `unwrap()` in a test.", path="docs/backend-rules.md")
        self.edit(repo, "- An item of another list.", "- An item of another list.\n- One more.", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, entry("docs/backend-rules.md", "An `unwrap()` in a test.")])

    def test_a_list_right_under_its_not_a_finding_paragraph_is_read_item_by_item(self):
        """No blank line between the two: one block. An item removed or added is one line, not the whole list again."""
        document = "# Rules\n\nNot a finding for the backend lane:\n- A `clone()`.\n- A `todo!()` in a draft.\n"
        repo = self.project(**{"docs/backend-rules.md": document})
        self.edit(repo, "- A `todo!()` in a draft.\n", "", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.NOTHING])  # an exemption narrowed waits for nothing
        self.edit(repo, "- A `clone()`.", "- A `clone()`.\n- An `unwrap()` in a test.", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, entry("docs/backend-rules.md", "An `unwrap()` in a test.")])

    def test_the_adr_folder_s_readme_is_a_rules_document_when_its_lane_names_it(self):
        repo = self.project()
        self.edit(repo, "# ADRs\n", "# ADRs\n\n**A1** — An ADR names what it replaces.\n\nNot a finding: an ADR with no date.\n", path="docs/decisions/README.md")
        self.assertEqual(self.said(repo), [self.WAITS, "  created A1, docs/decisions/README.md",
                                           entry("docs/decisions/README.md", "Not a finding: an ADR with no date.")])
        self.edit(repo, "Cents, never floats.", "**A2** — Cents, never floats.", path="docs/decisions/001-integer-amounts.md")  # an ADR is no rules document
        self.assertEqual(len(self.said(repo)), 3)

    def test_a_loose_list_that_a_not_a_finding_paragraph_introduces_is_read_to_its_last_item(self):
        document = "# Rules\n\nNot a finding:\n\n- A `clone()`.\n\n- A `todo!()` in a draft.\n\nAnother paragraph.\n\n- An item of another list.\n"
        repo = self.project(**{"docs/backend-rules.md": document})
        self.edit(repo, "- A `todo!()` in a draft.", "- A `todo!()` in a draft.\n\n- An `unwrap()` in a test.", path="docs/backend-rules.md")
        self.edit(repo, "- An item of another list.", "- An item of another list.\n\n- One more.", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, entry("docs/backend-rules.md", "An `unwrap()` in a test.")])

    def test_an_item_that_begins_with_not_a_finding_waits_in_any_list_and_in_a_rule_s(self):
        document = "# Rules\n\n**B1** — A use case owns its transaction:\n\n- It opens it.\n\nNotes.\n\n- A note.\n"
        repo = self.project(**{"docs/backend-rules.md": document})
        self.edit(repo, "- It opens it.", "- It opens it.\n- Not a finding: a read with no transaction.", path="docs/backend-rules.md")
        self.edit(repo, "- A note.", "- A note.\n- **Not a finding**: a `clone()`.", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [
            self.WAITS, entry("docs/backend-rules.md", "**Not a finding**: a `clone()`."),
            entry("docs/backend-rules.md", "Not a finding: a read with no transaction.")])

    def test_a_rule_that_is_an_item_inside_a_list_s_item_is_read_as_a_rule(self):
        document = "# Rules\n\n- Layers:\n  - **B1** — A use case owns its transaction.\n  - **B2** — An amount is an integer of cents.\n- A note.\n"
        repo = self.project(**{"docs/backend-rules.md": document})
        self.edit(repo, "  - **B2** — An amount is an integer of cents.", "  - **B3** — A use case takes its services.", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, "  created B3, docs/backend-rules.md", "  removed B2, docs/backend-rules.md"])

    def test_a_not_a_finding_line_copied_to_another_document_waits_and_one_moved_does_not(self):
        repo = self.project()
        line = "- A `clone()` on a value of three fields."
        self.edit(repo, "Not a finding for the frontend lane", f"## Not a finding\n\n{line}\n\nNot a finding for the frontend lane", path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, entry("docs/frontend-rules.md", "A `clone()` on a value of three fields.")])
        self.edit(repo, line, "- Nothing yet.", path="docs/backend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, entry("docs/backend-rules.md", "Nothing yet.")])  # the moved line waits for nothing

    def test_a_bold_term_that_is_no_rule_s_id_is_not_read_as_one(self):
        repo = self.project()
        self.edit(repo, "**B2** — An amount", "**E2E** tests live in `e2e/`.\n\n**B2** — An amount", path="docs/backend-rules.md")
        self.edit(repo, "- A note that is no rule.", "- A note that is no rule.\n- **E2E** is the last layer.", path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [self.NOTHING])

    def test_for_the_merge_an_adr_git_does_not_track_is_no_part_of_the_pull_request(self):
        repo = self.project()
        (repo / "docs/decisions/002-a-draft.md").write_text("# ADR-002\n", encoding="utf-8")
        self.assertEqual(self.said(repo, "--since", "main"), [self.WAITS, "  created 002-a-draft.md, docs/decisions/002-a-draft.md"])
        self.assertEqual(self.said(repo, "--since", "main", "--keys"), [])
        git(repo, "add", "docs/decisions/002-a-draft.md")
        self.assertEqual(self.said(repo, "--since", "main", "--keys"), ["002-a-draft.md"])

    def test_a_document_the_branch_stops_naming_loses_its_rules_and_one_it_renames_keeps_them(self):
        repo = self.project()
        renamed = json.loads(json.dumps(SETTINGS))
        renamed["review"]["rules"]["backend"] = ["docs/core-rules.md"]
        renamed["review"]["rules"]["frontend"] = ["docs/frontend-rules.md", "docs/core-rules.md"]
        git(repo, "mv", "docs/backend-rules.md", "docs/core-rules.md")
        (repo / ".claude/daneel.json").write_text(json.dumps(renamed), encoding="utf-8")
        self.assertEqual(self.said(repo), [self.NOTHING])
        dropped = json.loads(json.dumps(SETTINGS))
        dropped["review"]["rules"] = {"frontend": ["docs/frontend-rules.md"], "adr": ["docs/decisions/README.md"]}
        (repo / ".claude/daneel.json").write_text(json.dumps(dropped), encoding="utf-8")
        self.assertEqual(self.said(repo), [self.WAITS, "  removed B1, docs/backend-rules.md", "  removed B2, docs/backend-rules.md"])

    def test_a_document_the_branch_names_for_the_first_time_gains_all_its_rules_though_the_file_is_old(self):
        document = "# API rules\n\n**A1** — A handler returns a typed error.\n\nNot a finding: a handler that logs.\n"
        repo = self.project(**{"docs/api-rules.md": document})
        self.assertEqual(self.said(repo), [self.NOTHING])  # no lane names it: it is not read
        named = json.loads(json.dumps(SETTINGS))
        named["review"]["rules"]["backend"] = ["docs/backend-rules.md", "docs/api-rules.md"]
        (repo / ".claude/daneel.json").write_text(json.dumps(named), encoding="utf-8")
        self.assertEqual(self.said(repo), [
            self.WAITS, "  created A1, docs/api-rules.md", entry("docs/api-rules.md", "Not a finding: a handler that logs.")])

    def test_an_adr_file_added_waits_by_its_name_and_its_readme_or_a_changed_adr_does_not(self):
        repo = self.project()
        (repo / "docs/decisions/002-use-cases-take-services.md").write_text("# ADR-002\n\nA use case takes its services.\n", encoding="utf-8")
        self.edit(repo, "Cents, never floats.", "Cents, never a float.", path="docs/decisions/001-integer-amounts.md")
        self.edit(repo, "# ADRs\n", "# ADRs\n\nThe owner confirms before one is written.\n", path="docs/decisions/README.md")
        (repo / "docs/decisions/drafts").mkdir()
        (repo / "docs/decisions/drafts/003-a-draft.md").write_text("# A draft\n", encoding="utf-8")  # not a file of the folder itself
        self.assertEqual(self.said(repo), [self.WAITS, "  created 002-use-cases-take-services.md, docs/decisions/002-use-cases-take-services.md"])

    def test_an_adr_file_removed_waits_and_one_moved_with_its_folder_does_not(self):
        repo = self.project()
        git(repo, "rm", "-q", "docs/decisions/001-integer-amounts.md")
        self.assertEqual(self.said(repo), [self.WAITS, "  removed 001-integer-amounts.md, docs/decisions/001-integer-amounts.md"])
        self.assertEqual(self.said(repo, "--since", "main", "--keys"), ["001-integer-amounts.md"])
        git(repo, "reset", "-q", "--hard")
        moved = json.loads(json.dumps(SETTINGS))
        moved["review"]["rules"]["adr"] = ["docs/adr/README.md"]
        git(repo, "mv", "docs/decisions", "docs/adr")
        (repo / ".claude/daneel.json").write_text(json.dumps(moved), encoding="utf-8")
        self.assertEqual(self.said(repo), [self.NOTHING])

    def test_the_same_id_in_two_documents_is_two_rules(self):
        repo = self.project()
        self.edit(repo, "- A note that is no rule.", "- A note that is no rule.\n- **B2** A component reads no amount as a float.", path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, "  created B2, docs/frontend-rules.md"])
        git(repo, "commit", "-q", "-am", "the same ID twice")
        self.edit(repo, "- **B2** A component reads no amount as a float.\n", "", path="docs/frontend-rules.md")
        self.assertEqual(self.said(repo), [self.WAITS, "  removed B2, docs/frontend-rules.md"])

    def test_the_spec_has_its_own_gate_and_a_document_no_lane_names_is_not_read(self):
        repo = self.project(**{"docs/notes.md": "# Notes\n\n**N1** — A note.\n"})
        self.edit(repo, "An order has a line.", "An order has a line.\n\n**ORD-020 — Line**\n\nA line has a quantity.", path="docs/spec/README.md")
        self.edit(repo, "A note.", "A note.\n\n**N2** — Another.", path="docs/notes.md")
        self.assertEqual(self.said(repo), [self.NOTHING])

    def test_a_project_with_no_settings_has_its_adrs_under_docs_adr(self):
        repo = self.checkout("bare", {"docs/adr/001-integer-amounts.md": ADR})
        (repo / "docs/adr/002-another.md").write_text("# ADR-002\n", encoding="utf-8")
        self.assertEqual(self.said(repo), [self.WAITS, "  created 002-another.md, docs/adr/002-another.md"])

    def test_since_a_ref_what_the_branch_committed_counts_and_what_the_ref_gained_since_does_not(self):
        repo = self.project()
        git(repo, "switch", "-q", "-c", "feat/12-services")
        self.edit(repo, "integer of cents (ADR-001).", "integer of cents (ADR-001).\n\n**B3** — A use case takes its services.", path="docs/backend-rules.md")
        git(repo, "commit", "-q", "-am", "a rule")
        self.assertEqual(self.said(repo), [self.NOTHING])  # against HEAD: nothing is uncommitted
        git(repo, "switch", "-q", "main")
        self.edit(repo, "- **F2**", "- **F9** A rule another branch landed.\n- **F2**", path="docs/frontend-rules.md")
        git(repo, "commit", "-q", "-am", "main moves on")
        git(repo, "switch", "-q", "feat/12-services")
        self.assertEqual(self.said(repo, "--since", "main"), [self.WAITS, "  created B3, docs/backend-rules.md"])
        result = self.view("rules", "--since", "no-such-ref", cwd=repo)
        self.assertEqual((result.returncode, result.stderr.strip()), (1, "proposal-view: no-such-ref is no commit this branch shares: fetch it first"))

    def test_the_page_shows_each_rule_before_and_after_and_says_first_what_waits(self):
        repo = self.project()
        self.edit(repo, "integer of cents (ADR-001).", "integer of cents, never a float (ADR-001).\n\n**B3** — A use case takes its services.",
                  path="docs/backend-rules.md")
        self.edit(repo, "- **F1** A component holds no business rule.\n", "", path="docs/frontend-rules.md")
        self.edit(repo, "the key is the component's name.", "the key is the feature's name.", path="docs/frontend-rules.md")
        (repo / "docs/decisions/002-use-cases-take-services.md").write_text("# ADR-002\n\nA use case takes its services.\n", encoding="utf-8")
        result = self.view("rules", "--out", str(self.page), "--for", "12", cwd=repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        waits = [self.WAITS, "  created B3, docs/backend-rules.md",
                 "  created 002-use-cases-take-services.md, docs/decisions/002-use-cases-take-services.md",
                 "  removed F1, docs/frontend-rules.md"]  # by file
        self.assertEqual(result.stdout.splitlines(), [str(self.page), ASKED, share(self.page), *waits])
        page = self.page.read_text(encoding="utf-8")
        self.assertIn("<title>acme · Rules 12</title>", page)
        self.assertEqual(self.labels(page), [("changed", "B2"), ("new", "B3"), ("removed", "F1"), ("changed", "F2")])
        opening = text_of(page.split('<section class="keys">')[1].split("</section>")[0]).replace("&#x27;", "'")
        self.assertEqual(opening.split("\n")[1:], ["Waits for the owner's yes (loop § 2)", *(line.strip() for line in waits[1:])])
        self.assertIn("A use case takes its services.", page)  # the new ADR, whole
        self.assertIn('<div class="title"><strong>B3</strong></div><div class="blank"></div><div class="text">A use case takes its services.</div>', page)
        self.assertIn("the key is the <del>component</del>&#x27;s name.", page)
        self.assertIn("the key is the <ins>feature</ins>&#x27;s name.", page)

    def test_settings_that_are_not_lists_of_documents_per_lane_are_refused(self):
        repo = self.project(settings={"review": {"rules": {"backend": "docs/backend-rules.md"}}})
        result = self.view("rules", cwd=repo)
        self.assertEqual((result.returncode, result.stderr.strip()),
                         (1, "proposal-view: `review.rules` in .claude/daneel.json is not a list of documents per lane"))


class TheScenariosPage(View):
    """`--first`: the owner reviews the scenarios, by ticket, one block each; the rest ends the page, folded."""

    CHANGE = (("within 14 days.", "within 10 days."), ("on the card within 14 days", "on the card within 10 days"),
              ("| ORD-121-E1 |", "| ORD-120-E2 | An order already packed | Refused: \"it is being shipped\" |\n"
                               "| ORD-120-E3 | An order of another customer | Refused: \"not found\" |\n| ORD-121-E1 |"))
    SCENARIOS = RULES + ("\n## Scenarios\n\n| ID | Scenario | What the owner sees | Rules |\n| --- | --- | --- | --- |\n"
                         "| ORD-S1 | **A late cancel**<br><br>1. Ana cancels.<br>2. She waits. | `Too late.` | ORD-120 |\n")

    def draft(self, *edits, name="draft", text=EXAMPLES):
        repo = self.checkout(name, {"orders.md": text})
        for old, new in edits:
            self.edit(repo, old, new, path="orders.md")
        return repo

    def diff(self, *args, **options):
        return self.written("diff", "--out", str(self.page), *map(str, args), **options)

    def parts(self, page: str) -> tuple[str, str]:
        """What is to review, and what is folded at the page's end."""
        review, _, folded = page.split("<main>", 1)[1].partition('<h2 id="rest">')
        return review, folded

    def blocks(self, part: str) -> list[tuple[str, str]]:
        """Each scenario's ID and status."""
        return [(name, status) for status, name in
                re.findall(r'<section class="scenario (\w+)"(?: id="s\d+")?><h3><span class="id">([^<]+)</span>', part)]

    def folds(self, folded: str) -> list[str]:
        return [re.sub("<[^>]+>", "", line) for line in re.findall(r"<summary>(.*?)</summary>", folded)]

    def labels(self, part: str) -> list[str]:
        """The rows of a table by rule."""
        return re.findall(r'<tr class="\w+"><th>([^<]+)<span>', part)

    def test_a_scenario_is_a_block_its_title_its_steps_on_the_left_its_result_on_the_right(self):
        page = self.diff("--first", "Scenarios", self.draft(
            ("| ORD-S1 |", "| ORD-S2 | **A refund**<br><br>1. Ana pays by `card`.<br>2. She returns it. | Paid **back**. | ORD-121 |\n| ORD-S1 |"), text=self.SCENARIOS))
        review, folded = self.parts(page)
        self.assertIn('<section class="scenario new" id="s1"><h3><span class="id">ORD-S2</span> <span class="title">A refund</span> <span class="status">new</span></h3>'
                      '<div class="both"><div class="steps">1. Ana pays by <code>card</code>.<br>2. She returns it.</div>'
                      '<div class="result"><div>Paid <strong>back</strong>.</div></div></div></section>', review)
        self.assertNotIn("ORD-121", review)  # the rules are the reviewer's
        self.assertEqual(self.blocks(folded), [("ORD-S1", "unchanged")])
        self.assertIn(".scenario .both { display: grid;", page)

    def test_the_page_says_first_how_many_scenarios_there_are_to_review(self):
        review, _ = self.parts(self.diff("--first", "Examples", self.draft(*self.CHANGE)))
        self.assertIn('<p class="lead">3 scenarios to review: 2 new, 1 changed. On the left what happens, on the right what results.</p>', review)
        self.assertNotIn('class="keys"', review)
        self.assertNotIn("orders.md", review)

    def test_what_is_not_to_review_ends_the_page_folded_by_file(self):
        review, folded = self.parts(self.diff("--first", "Examples", self.draft(*self.CHANGE)))
        self.assertEqual(self.blocks(review), [("ORD-120-E2", "new"), ("ORD-120-E3", "new"), ("ORD-121-E1", "changed")])
        self.assertNotIn("<details", review)
        self.assertEqual(self.folds(folded), ["orders.md: 1 unchanged scenario", "orders.md: 1 rule changed"])
        self.assertEqual((self.blocks(folded), self.labels(folded)), ([("ORD-120-E1", "unchanged")], ["ORD-121"]))
        self.assertNotIn(' id="s', folded)
        self.assertTrue(folded.rstrip().endswith("</details>\n</main>\n</body>\n</html>"))

    def test_a_changed_part_shows_what_it_held_struck_above_what_it_holds(self):
        page = self.diff("--first", "Examples", self.draft(*self.CHANGE))
        self.assertIn('<div class="steps">A refund of 80 paid by card</div><div class="result"><div>'
                      '<div class="was">Paid back on the card within <del>14</del> days</div>'
                      "<div>Paid back on the card within <ins>10</ins> days</div></div></div>", page)
        self.assertIn(".scenario .was { text-decoration: line-through;", page)

    def test_a_changed_step_leaves_the_title_alone_and_a_changed_title_the_steps(self):
        head, steps = '<span class="id">ORD-S1</span> <span class="title">', '<div class="steps">1. Ana cancels.<br>2. She waits.</div>'
        page = self.diff("--first", "Scenarios", self.draft(("2. She waits.", "2. She calls."), text=self.SCENARIOS))
        self.assertIn(head + "A late cancel</span> <span", page)
        self.assertIn('<div class="was">1. Ana cancels.<br>2. She <del>waits</del>.</div><div>1. Ana cancels.<br>2. She <ins>calls</ins>.</div>', page)
        page = self.diff("--first", "Scenarios", self.draft(("**A late cancel**", "**A late refund**"), text=self.SCENARIOS, name="two"))
        self.assertIn(head + '<div class="was">A late <del>cancel</del></div><div>A late <ins>refund</ins></div>', page)
        self.assertIn(steps, page)

    def test_the_rules_of_a_scenario_show_only_where_they_changed(self):
        page = self.diff("--first", "Scenarios", self.draft(("| ORD-120 |", "| ORD-120, ORD-121 |"), text=self.SCENARIOS))
        self.assertEqual(self.blocks(self.parts(page)[0]), [("ORD-S1", "changed")])
        self.assertIn('<div class="refs">Rules: <div class="was">ORD-120</div><div>ORD-120<ins>, ORD-121</ins></div></div>', page)

    def test_a_removed_scenario_is_to_review_and_one_whose_id_changed_is_removed_and_new(self):
        page = self.diff("--first", "Examples", self.draft(("| ORD-120-E1 |", "| ORD-120-E4 |")))
        review, folded = self.parts(page)
        self.assertEqual(self.blocks(review), [("ORD-120-E1", "removed"), ("ORD-120-E4", "new")])
        self.assertEqual(self.blocks(folded), [("ORD-121-E1", "unchanged")])
        self.assertIn("An order placed, not packed", review.split("ORD-120-E4")[0])
        self.assertIn(".scenario.removed .both, .scenario.removed h3 .title { text-decoration: line-through;", page)

    def test_several_results_are_each_named_by_their_column(self):
        text = self.SCENARIOS.replace("| What the owner sees |", "| On screen | On paper |").replace("| `Too late.` |", "| `Too late.` | Nothing |").replace("| --- | --- | --- | --- |", "| --- | --- | --- | --- | --- |")
        page = self.diff("--first", "Scenarios", self.draft(("| Nothing |", "| A letter |"), text=text))
        self.assertIn('<div class="name">On screen</div><div><code>Too late.</code></div><div class="name">On paper</div>', page)

    def test_a_changed_header_is_no_scenario(self):
        review, folded = self.parts(self.diff("--first", "Examples", self.draft(
            ("| ID | Situation | Result |", "| ID | Use case | Result |"), ("within 14 days.", "within 10 days."))))
        self.assertEqual(self.blocks(review), [])
        self.assertIn('<p class="lead">0 scenarios to review.</p>', review)
        self.assertIn('<p class="none">No scenario to review.</p>', review)
        self.assertEqual(self.blocks(folded), [("ORD-120-E1", "unchanged"), ("ORD-121-E1", "unchanged")])

    def test_what_the_section_holds_beside_its_scenarios_is_folded_and_counted(self):
        review, folded = self.parts(self.diff("--first", "Examples", self.draft(("in euros", "in dollars"), text=EXAMPLES + "\nAmounts are in euros.\n")))
        self.assertEqual(self.blocks(review), [])
        self.assertEqual(self.folds(folded), ["orders.md: 1 text beside the scenarios", "orders.md: 2 unchanged scenarios"])
        self.assertIn("Amounts are in <ins>dollars</ins>.", folded)

    def test_a_break_in_a_cell_is_a_line_break_and_is_text_inside_code(self):
        row = "| ORD-120-E2 | 1. The customer opens the order.<br>2. The customer cancels `a<br>b`.<BR/>3. Done | Refused |\n| ORD-121-E1 |"
        page = self.diff("--first", "Examples", self.draft(("| ORD-121-E1 |", row)))
        self.assertIn("1. The customer opens the order.<br>2. The customer cancels <code>a&lt;br&gt;b</code>.<br>3. Done</div>", page)

    def test_a_scenario_s_text_is_text_and_never_markup(self):
        row = "| ORD-120-E2 | **<b>x</b>**<br><br><script>x</script> | <img src=x> |\n| ORD-121-E1 |"
        page = self.diff("--first", "Examples", self.draft(("| ORD-121-E1 |", row)))
        for markup in ("<b>x", "<script", "<img"):
            self.assertNotIn(markup, page)

    def test_without_the_option_the_page_is_the_one_by_rule(self):
        page = self.diff(self.draft(*self.CHANGE))
        self.assertNotIn("<details", page)
        self.assertNotIn('class="scenario', page)
        self.assertEqual(re.findall(r'<tr class="\w+" id="s\d+"><th>([^<]+)<span>', page), ["ORD-121", "ORD-120-E2", "ORD-120-E3", "ORD-121-E1"])
        self.assertIn('<td class="after"><table class="cells"><tr><th>ID</th><th>Situation</th><th>Result</th></tr>'
                      '<tr><td class="id">ORD-121-E1</td><td>A refund of 80 paid by card</td><td>Paid back on the card within <ins>10</ins> days</td></tr></table></td>', page)

    def test_a_file_with_no_scenarios_section_and_one_with_no_rule_are_folded_whole(self):
        repo = self.draft(("within 14 days", "within 10 days"), text=RULES)
        (repo / "README.md").write_text("# Spec\n\nA list.\n", encoding="utf-8")
        review, folded = self.parts(self.diff("--first", "Examples", repo))
        self.assertIn("No scenario to review.", review)
        self.assertEqual(self.folds(folded), ["README.md: 1 section changed", "orders.md: 1 rule changed"])
        self.assertIn("A list.", folded)

    def test_the_section_is_named_whatever_its_case_and_a_section_under_it_is_part_of_it(self):
        text = EXAMPLES.replace("## Examples\n", "## Cas d'usage\n\n### Refunds\n")
        review, folded = self.parts(self.diff("--first", "cas d'usage", self.draft(("on the card within 14 days", "on the card within 10 days"),
                                                                                  ("within 14 days.", "within 10 days."), text=text)))
        self.assertEqual(self.blocks(review), [("ORD-121-E1", "changed")])
        self.assertEqual(self.labels(folded), ["ORD-121"])

    def two(self):
        return (self.draft(*self.CHANGE, name="one"),
                self.draft(("| ORD-120-E1 | An order placed, not packed |", "| ORD-120-E1 | An order placed and paid, not packed |"), name="two"))

    def test_each_ticket_has_its_heading_and_a_link_to_it(self):
        review, folded = self.parts(self.diff("--first", "Examples", "--for", "12,13", *self.two()))
        self.assertEqual(re.findall(r'<h2 id="(t\d)">([^<]+)</h2>', review), [("t1", "Ticket #12"), ("t2", "Ticket #13")])
        self.assertIn('<a href="#t1">#12</a> · <a href="#t2">#13</a>.', review)
        self.assertEqual(re.findall(r'id="(s\d+)"', review), ["s1", "s2", "s3", "s4"])
        self.assertEqual(re.findall(r"<h3>(#\d+)</h3>", folded), ["#12", "#13"])

    def test_a_ticket_s_title_is_its_issue_s_when_github_gives_it(self):
        (self.bin / "gh").write_text('#!/bin/sh\n[ "$*" = "issue view 12 --json title --jq .title" ] && echo "Cancel <late>" && exit\nexit 1\n')
        (self.bin / "gh").chmod(0o755)
        review, _ = self.parts(self.diff("--first", "Examples", "--for", "12,13", *self.two()))
        self.assertIn('<h2 id="t1">Ticket #12: Cancel &lt;late&gt;</h2>', review)
        self.assertIn('<h2 id="t2">Ticket #13</h2>', review)

    def test_folders_and_tickets_that_do_not_pair_keep_the_folders_names(self):
        review, _ = self.parts(self.diff("--first", "Examples", "--for", "12,13,14", *self.two()))
        self.assertEqual(re.findall(r'<h2 id="t\d">([^<]+)</h2>', review), ["one", "two"])
        review, _ = self.parts(self.diff("--first", "Examples", "--for", "12,13", self.top / "one"))
        self.assertIn('<h2 id="t1">Tickets #12, #13</h2>', review)

    def image(self, path):
        file = self.top / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(path.encode())
        return file

    def test_an_image_stands_above_its_ticket_s_scenarios_with_the_state_it_shows(self):
        by_folder, by_name = self.image("proposals/13/orders-light-other-day.png"), self.image("design/12-dark-empty.png")
        review, _ = self.parts(self.diff("--first", "Examples", "--for", "12,13", "--images", by_folder, "--images", by_name, *self.two()))
        first, second = review.split('<h2 id="t2">')
        for part, caption, file in ((first, "empty (dark)", "design/12-dark-empty.png"), (second, "other day (light)", "proposals/13/orders-light-other-day.png")):
            self.assertEqual(part.count('<figure class="screen">'), 1)
            self.assertIn(f"<figcaption>{caption}</figcaption>", part)
            self.assertIn(data(file.encode()), part)
            self.assertLess(part.index("<figure"), part.index('<section class="scenario'))

    def test_an_image_of_no_ticket_or_that_is_no_mock_is_refused(self):
        one, two = self.two()
        stray, other = self.image("x/orders-light-empty.png"), self.image("12/photo.png")
        for args, said in ((("--first", "Examples", "--for", "12,13", "--images", stray, one, two), "no ticket of `--for`"),
                           (("--first", "Examples", "--for", "12,13", "--images", other, one, two), "is not a mock's image"),
                           (("--first", "Examples", "--for", "12,13", "--images", self.top / "12/orders-light-gone.png", one, two), "is not a mock's image"),
                           (("--first", "Examples", "--images", stray, one), "goes with `--first` and `--for`"),
                           (("--for", "12", "--images", stray, one), "goes with `--first` and `--for`")):
            result = self.view("diff", "--out", str(self.page), *map(str, args))
            self.assertEqual(result.returncode, 1, args)
            self.assertIn(said, result.stderr)
            self.assertFalse(self.page.exists())
        self.assertIn("empty (light)", self.diff("--first", "Examples", "--for", "12", "--images", stray, one))  # one ticket: its own

    def test_the_page_still_holds_no_script_and_fetches_nothing(self):
        page = self.diff("--first", "Examples", self.draft(*self.CHANGE))
        for outside in ("<link", "<script", "<iframe", "<img", "url(", "@import"):
            self.assertNotIn(outside, page)

    def test_the_page_follows_the_theme_of_the_viewer_that_shows_it(self):
        page = self.diff(self.draft(*self.CHANGE))
        for line in (":root[data-theme=light] { color-scheme: light; }", ":root[data-theme=dark] { color-scheme: dark; }"):
            self.assertIn(line, page)
        self.assertNotIn("prefers-color-scheme", page)


STATES = """stateDiagram-v2
    [*] --> Placed
    Placed --> Shipped: the parcel leaves
    Placed --> Cancelled: the customer cancels
"""
BUNDLE = SCRIPT.with_name("mermaid.min.js")


class TheDiagramsPage(View):
    """A diagram is a file of Mermaid text: the page holds it, and the browser draws it."""

    def draft(self, files=None):
        return self.checkout(files={"orders.md": EXAMPLES, "diagrams/order-states.mmd": STATES, **(files or {})})

    def diff(self, *args):
        return self.written("diff", "--out", str(self.page), *map(str, args))

    def shown(self, page: str) -> str:
        """The page without what draws it."""
        return page.split("<script>")[0]

    def test_a_changed_diagram_shows_its_text_before_beside_after_for_the_browser_to_draw(self):
        repo = self.draft()
        self.edit(repo, "the parcel leaves", "the carrier takes it", path="diagrams/order-states.mmd")
        page = self.diff(repo)
        self.assertIn('<h2><code>diagrams/order-states.mmd</code> <span class="count">changed</span></h2>\n'
                      '<table class="pair"><tr><th>Before</th><th>After</th></tr><tr>'
                      f'<td class="diagram"><pre>{STATES.replace(">", "&gt;")}</pre></td>'
                      f'<td class="diagram"><pre>{STATES.replace(">", "&gt;").replace("the parcel leaves", "the carrier takes it")}</pre></td></tr></table>', page)
        self.assertIn("diagrams/order-states.mmd, changed: a diagram", self.keys(page))

    def test_a_new_diagram_has_no_before_and_a_removed_one_no_after(self):
        repo = self.draft()
        (repo / "diagrams/import.mermaid").write_text("sequenceDiagram\n    User->>Screen: Chooses a file\n", encoding="utf-8")
        (repo / "diagrams/order-states.mmd").unlink()
        page = self.shown(self.diff(repo))
        self.assertIn('<h2><code>diagrams/import.mermaid</code> <span class="count">added</span></h2>\n<table class="pair"><tr><th>After</th></tr>'
                      '<tr><td class="diagram"><pre>sequenceDiagram\n    User-&gt;&gt;Screen: Chooses a file\n</pre></td></tr></table>', page)
        self.assertIn('<h2><code>diagrams/order-states.mmd</code> <span class="count">removed</span></h2>\n<table class="pair"><tr><th>Before</th></tr>'
                      '<tr><td class="diagram"><pre>stateDiagram-v2', page)
        self.assertEqual(page.count('<td class="diagram">'), 2)

    def test_the_diagrams_come_before_the_examples_and_the_rules(self):
        repo = self.draft()
        self.edit(repo, "the parcel leaves", "the carrier takes it", path="diagrams/order-states.mmd")
        self.edit(repo, "within 14 days.", "within 10 days.", path="orders.md")
        (repo / "a-first.md").write_text("# First\n\nBy its name, before the diagram.\n", encoding="utf-8")
        page = self.shown(self.diff("--first", "Examples", repo))
        self.assertLess(page.index("diagrams/order-states.mmd"), page.index("a-first.md"))
        self.assertLess(page.index('<td class="diagram">'), page.index('<h2 id="rest">'))

    def test_the_page_holds_mermaid_s_bundle_and_fetches_nothing(self):
        repo = self.draft()
        self.edit(repo, "the parcel leaves", "the carrier takes it", path="diagrams/order-states.mmd")
        page = self.diff(repo)
        self.assertEqual(page.count("<script>"), 2)
        self.assertNotRegex(page, r"<script\s")
        bundle, draw = re.findall(r"<script>(.*?)</script>", page, re.S)
        self.assertEqual(bundle, BUNDLE.read_text(encoding="utf-8"))
        self.assertIn('mermaid.run({ querySelector: ".diagram pre", suppressErrors: true })', draw)
        self.assertIn('securityLevel: "strict"', draw)
        shown = self.shown(page)
        self.assertEqual(re.findall(r'src="([^"]*)"', shown), [])
        self.assertEqual([href for href in re.findall(r'href="([^"]*)"', shown) if not href.startswith("#")], [])
        for outside in ("<link", "<iframe", "<img", "url(", "@import"):
            self.assertNotIn(outside, shown)

    def test_a_label_s_line_break_is_drawn_and_a_label_wraps_wide(self):
        """What the call asks of Mermaid; the drawing itself is the browser's (the README says what was seen)."""
        repo = self.draft()
        self.edit(repo, "the parcel leaves", "the carrier\\ntakes it", path="diagrams/order-states.mmd")
        page = self.diff(repo)
        draw = re.findall(r"<script>(.*?)</script>", page, re.S)[1]
        self.assertIn('text.textContent = text.textContent.replaceAll("\\\\n", "<br/>");', draw)  # what JavaScript reads as a backslash, then n
        self.assertIn("flowchart: { wrappingWidth: 440 }, state: { wrappingWidth: 440 }, sequence: { wrap: true },", draw)
        self.assertIn("if (!drawn) text.textContent = text.dataset.text;", draw)  # one not drawn shows its text as written
        self.assertIn("Placed --&gt; Shipped: the carrier\\ntakes it", page)  # the page holds the text as the file has it
        node = shutil.which("node")
        if node:
            checked = subprocess.run([node, "--check", "-"], input=draw, capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_a_diagram_s_markup_is_text_and_cannot_end_the_page_s_script(self):
        repo = self.draft()
        self.edit(repo, "the parcel leaves", "</pre></script><script>alert(1)</script>", path="diagrams/order-states.mmd")
        page = self.diff(repo)
        self.assertIn("&lt;/pre&gt;&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertEqual(page.count("<script>"), 2)

    def test_a_page_with_no_diagram_holds_no_script(self):
        repo = self.draft()
        self.edit(repo, "within 14 days.", "within 10 days.", path="orders.md")
        page = self.diff(repo)
        self.assertNotIn("<script", page)
        self.assertLess(len(page), 100_000)

    def test_without_the_bundle_beside_the_script_each_diagram_shows_as_its_text(self):
        copy = self.top / "copy"
        copy.mkdir()
        for name in ("proposal-view.py", "page.html"):
            shutil.copy(SCRIPT.with_name(name), copy / name)
        repo = self.draft()
        self.edit(repo, "the parcel leaves", "the carrier takes it", path="diagrams/order-states.mmd")
        env = {"PATH": str(self.bin), "HOME": str(self.top), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        result = subprocess.run([sys.executable, str(copy / "proposal-view.py"), "diff", "--out", str(self.page), str(repo)],
                                cwd=self.work, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.page.read_text(encoding="utf-8")
        self.assertNotIn("<script", page)
        self.assertIn('<p class="warn">mermaid.min.js is not beside the script: each diagram shows as its text.</p>', page)
        self.assertIn("Placed --&gt; Shipped: the carrier takes it", page)

    def test_the_bundle_can_sit_in_a_script_element(self):
        """The page puts the bundle in `<script>`: a `</script` in it would end the element,
        and a `<script` after its `<!--` would keep it open. It holds neither."""
        text = BUNDLE.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?i)</script")
        self.assertNotRegex(text, r"(?i)<script")
        self.assertTrue(text.startswith('"use strict";var __esbuild_esm_mermaid_nm;'))
        self.assertTrue(SCRIPT.with_name("mermaid.LICENSE").read_text(encoding="utf-8").startswith("The MIT License (MIT)"))

    def test_git_shows_no_diff_of_the_bundle(self):
        """A reviewer is given the pull request's diff: the bundle's 5.7 MB stay out of it."""
        root = SCRIPT.parents[3]
        self.assertIn("plugins/app/proposal-view/mermaid.min.js -diff", (root / ".gitattributes").read_text(encoding="utf-8"))


FIGURES = {
    "current": {
        "since": "2026-10-03T22:00:00+00:00", "until": "2026-10-10T09:00:00+00:00",
        "pull_requests": {"merged": 15, "first": 40, "last": 58, "closed_without_merging": [44], "lines_added": 4631,
                          "mean_minutes_to_merge": 100.4, "median_minutes_to_merge": 8.2,
                          "minutes_first_opened_to_last_merged": 900.0, "by_type": {"feat": 4, "fix": 11},
                          "longest_wait_for_a_first_round": {"minutes": 508.0, "pull_request": 50}},
        "ci": {"rounds": 28, "branches": 18, "rounds_beyond_the_first": 10, "failures_by_workflow": {"Quality": 3},
               "cancelled_by_workflow": {}, "reruns": [{"workflow": "Review", "branch": "fix/50-total", "failed_attempts": 2}],
               "failed_on_main": [{"workflow": "Quality", "commit": "1a2b3c4d5e6f", "url": "https://example.test/runs/7"}],
               "median_minutes_by_workflow": {"Quality": 3.0},
               "later_rounds": {"after_a_failed_check": 0, "rebase_after_a_failed_check": 2, "rebase": 3, "fix": 5, "unreadable": 0}},
        "open": {"issues": {"at_start": 17, "at_end": 30}, "dependabot_pull_requests": {"at_start": 0, "at_end": 1}},
        "backlog": {"at_start": 59, "at_end": 90, "ceiling": 107, "target": None, "within_ceiling": True, "room": 17,
                    "tickets": {"start": 17, "end": 30}, "by_size": {"start": {"L": 11}, "end": {"L": 17, "S": 4}},
                    "added": {"coder": [{"number": 61, "size": "S"}], "owner": [{"number": 60, "size": "L"}], "waived": []},
                    "removed": {"done": [{"number": 26, "size": "XL"}], "folded": [], "closed": []}},
    },
    "previous": {
        "since": "2026-09-26T22:00:00+00:00", "until": "2026-10-03T22:00:00+00:00",
        "pull_requests": {"merged": 7, "first": 30, "last": 39, "closed_without_merging": [], "lines_added": 3357,
                          "mean_minutes_to_merge": 17.1, "median_minutes_to_merge": 5.8,
                          "minutes_first_opened_to_last_merged": 578.3, "by_type": {"feat": 7}},
        "ci": {"rounds": 9, "branches": 7, "rounds_beyond_the_first": 3, "failures_by_workflow": {}, "cancelled_by_workflow": {},
               "reruns": [], "median_minutes_by_workflow": {"Quality": 5.2}},
    },
    "records": {
        "pull_requests": [{"number": 50, "title": "fix: an invoice's total counts its <discount>", "mergedAt": "2026-10-05T08:46:37Z"}],
        "issues": [
            {"number": 60, "title": "An invoice is paid in two parts", "createdAt": "2026-10-04T10:00:00Z", "closedAt": None,
             "stateReason": None, "labels": ["feature", "size:L"]},
            {"number": 26, "title": "A reminder is sent twice", "createdAt": "2026-09-01T10:00:00Z",
             "closedAt": "2026-10-06T10:00:00Z", "stateReason": "COMPLETED", "labels": ["bug", "size:S"]},
            {"number": 27, "title": "A report nobody reads", "createdAt": "2026-09-01T10:00:00Z",
             "closedAt": "2026-10-07T10:00:00Z", "stateReason": "NOT_PLANNED", "labels": ["task"]},
            {"number": 12, "title": "An older question still discussed", "createdAt": "2026-08-01T10:00:00Z", "closedAt": None,
             "stateReason": None, "labels": ["task"]},
            {"number": 62, "title": "Batch 2026-10-03 to 2026-10-10", "createdAt": "2026-10-10T08:00:00Z", "closedAt": None,
             "stateReason": None, "labels": ["batch-audit"]},
        ],
        "batch_audits": [], "open_flow": [],
    },
    "lanes": {"by_lane": {"frontend": {"reports": 5, "findings": 3, "a": 2, "b": 0, "c": 1, "ungraded": 0}}, "cut": []},
    "leftovers": {"pull_requests": [], "branches": [], "draft_releases": [], "parents_all_slices_closed": [],
                  "project": {"in_flight": [], "closed_not_done": [], "merged_not_done": [], "unsized": [], "owner_inbox_unrefined": []}},
    "repository": {"usage": {"first_line": "2026-10-04T08:00:00Z", "runs": {"harness": 12, "dev": 2}, "failed": {"harness": 3},
                             "no_outcome": {}, "never_run": ["generate-types"]},
                   "dangling_paths": {"dead": {}, "ignored": {}},
                   "guides": {"CLAUDE.md": {"lines": 24, "was": 23}, "docs/new-rules.md": {"lines": 12, "was": None}}},
    "truncated": [],
}
AUDIT = """## Measured

- Pull requests merged: 15, was 7.

Reading. The batch merged twice as many pull requests.

## Not in the records

Nothing.

## Open questions

- **#60**: is a part paid by `transfer` shown the day it is sent? <b>Not markup</b>.

## Filed elsewhere

- `acme/tools#12`: the review workflow reports a superseded run as failed.

## Proposed

One task: a check that names the test a pull request's body claims red, size S.
"""


class TheReportPage(View):
    """A batch's end for its reader: the report, then the open questions, then the tickets (Daneel ticket #328)."""

    def report(self, figures=FIGURES, audit=AUDIT, **options):
        file = self.top / "flow-audit.json"
        file.write_text(figures if isinstance(figures, str) else json.dumps(figures), encoding="utf-8")
        args = ["report", "--out", str(self.page)]
        if audit is not None:
            text = self.top / "flow-audit.md"
            text.write_text(audit, encoding="utf-8")
            args += ["--audit", str(text)]
        return self.written(*args, str(file), **options)

    def row(self, page: str, name: str) -> list[str]:
        """The cells of the table row that starts with `name`."""
        for row in re.findall(r"<tr>(.*?)</tr>", page, re.DOTALL):
            cells = [re.sub(r"<[^>]+>", "", cell) for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.DOTALL)]
            if cells and cells[0] == name:
                return cells[1:]
        self.fail(f"no row {name!r}")

    SUMMARY = """## What a user will notice

- **Orders**: one line each (PR #50). <b>Not markup</b>.

## To look at

- `main` was red for two hours.

## Repository

- stash: mocks of 12

## Possible tickets

- The total is shown twice
  on a phone.
- A date is shown as stored.

## Other questions

- **#60**: close it?
"""
    TOKENS = {"kind": "main session", "model": "m", "runs": 1, "input": 1_000_000, "cache_written": 4_000_000, "cache_read": 90_000_000, "output": 5_000_000}

    def summed(self, text=SUMMARY, current=None, previous=None, **figures):
        """The summary of the page, what follows it folded."""
        (self.top / "summary.md").write_text(text, encoding="utf-8")
        document = {**FIGURES, "current": {**FIGURES["current"], **(current or {})}, "previous": {**FIGURES["previous"], **(previous or {})}, **figures}
        (self.top / "flow-audit.json").write_text(json.dumps(document), encoding="utf-8")
        page = self.written("report", "--out", str(self.page), "--summary", str(self.top / "summary.md"), str(self.top / "flow-audit.json"))
        summary, _, folded = page.split("<main>", 1)[1].partition('<details class="full">')
        return summary, folded

    def cards(self, summary):
        return {name: (re.sub("<[^>]+>", "", value), re.sub("<[^>]+>", "", detail))
                for name, value, detail in re.findall(r"<div(?: class=ask)?>([^<]+)<b>(.*?)</b><span>(.*?)</span></div>", summary)}

    def test_a_summary_opens_the_page_and_the_report_is_whole_folded_after_it(self):
        summary, folded = self.summed()
        self.assertEqual(re.findall(r"<h2>([^<]+)</h2>", summary), ["What a user will notice", "In figures", "To look at", "To decide", "Repository"])
        self.assertIn("<strong>Orders</strong>: one line each (PR #50). &lt;b&gt;Not markup&lt;/b&gt;.", summary)
        self.assertIn("<h3>Other questions</h3>", summary)
        self.assertIn("stash: mocks of 12", summary.split("<h2>Repository</h2>")[1])
        self.assertNotIn("Clean", summary)
        self.assertIn("<p>✅ Clean: nothing is left.</p>", self.summed(self.SUMMARY.replace("- stash: mocks of 12\n", ""))[0])
        self.assertTrue(folded.startswith("<summary>Full report</summary>"))
        plain = self.report(audit=None).split("<main>", 1)[1]
        self.assertIn(plain[plain.index("<h2>1. Report</h2>"):plain.index("</main>")].strip(), folded)

    def test_the_five_figures_are_counted_from_the_measure_and_the_possible_tickets_apart(self):
        summary, _ = self.summed(current={"tokens": {"by_kind": [self.TOKENS, self.TOKENS]}}, previous={"tokens": {"by_kind": [self.TOKENS]}})
        self.assertEqual(self.cards(summary), {
            "Tickets closed": ("1", "1 done"), "Tickets opened": ("2", "1 asked by the owner, 1 by the agent"),
            "Tickets to decide": ("2", "not opened yet"), "Backlog": ("90 points", "was 59; ceiling 107"),
            "Tokens": ("200 M", "was 100 M; 90% read again from the cache; CI's not in them")})

    def since(self, *issues):
        """GitHub's answer on the issues that moved since the figures' end, 2026-10-10T09:00."""
        lines = "\n".join(json.dumps({"number": number, "title": title, "createdAt": created, "closedAt": closed, "labels": {"nodes": [{"name": label} for label in labels]},
                                      "subIssues": {"totalCount": slices}}) for number, title, created, closed, labels, slices in issues)
        (self.top / "since.jsonl").write_text(lines + "\n" if lines else "", encoding="utf-8")
        (self.bin / "gh").write_text(f"""#!/bin/sh
case "$*" in
"api graphql --paginate -f query="*"-F owner={{owner}} -F repo={{repo}} -f since=2026-10-10T09:00:00+00:00 --jq .data.repository.issues.nodes[]")
  while IFS= read -r line; do printf '%s\\n' "$line"; done < '{self.top / "since.jsonl"}'; exit ;;
esac
exit 1
""", encoding="utf-8")
        (self.bin / "gh").chmod(0o755)

    EMPTY = "## What a user will notice\n\nNothing.\n\n## Possible tickets\n\n## Repository\n"

    def test_what_moved_since_the_audit_is_read_from_github_and_is_in_the_totals(self):
        old, new = "2026-09-01T10:00:00Z", "2026-10-10T10:00:00Z"
        self.since((70, "A total is shown <twice>", new, None, ["bug", "size:XL"], 0), (71, "No size yet", new, None, ["task"], 0),
                   (60, "Paid in two parts", old, new, ["size:S"], 0), (12, "A parent", old, new, ["size:XL"], 3),
                   (26, "Closed in the batch, talked of since", old, "2026-10-06T10:00:00Z", ["size:L"], 0), (62, "Batch", new, None, ["batch-audit"], 0))
        left = {**FIGURES["leftovers"], "parents_all_slices_closed": [12, 13]}
        summary, _ = self.summed(self.EMPTY, {"backlog": {**FIGURES["current"]["backlog"], "ceiling": 63}}, leftovers=left)  # 59 + the owner's L
        cards = self.cards(summary)
        self.assertEqual(cards["Tickets closed"], ("2", "1 done, 1 since the audit"))
        self.assertEqual(cards["Tickets opened"], ("4", "1 asked by the owner, 1 by the agent, 2 since the audit"))
        self.assertEqual(cards["Tickets to decide"], ("0", ""))
        self.assertEqual(cards["Backlog"], ("99 points", "was 59; ceiling 73, over it"))  # 90 + 8 + 2 - 1; 63 + 8 + 2
        self.assertIn("<h3>Since the audit</h3><ul><li>opened #70: A total is shown &lt;twice&gt;</li><li>opened #71: No size yet</li>"
                      "<li>closed #60: Paid in two parts</li><li>closed #12: A parent</li></ul>", summary)
        self.assertIn('<p class="none">No ticket.</p>', summary)
        self.assertNotIn("class=ask", summary)
        self.assertIn("<li>Open issues whose slices are all closed: #13</li>", summary)

    def test_a_ceiling_the_project_s_target_sets_stays_until_what_was_asked_passes_it(self):
        self.since((70, "One more", "2026-10-10T10:00:00Z", None, ["size:L"], 0))
        self.assertEqual(self.cards(self.summed(self.EMPTY)[0])["Backlog"], ("94 points", "was 59; ceiling 107"))

    def test_when_github_does_not_answer_the_page_says_its_figures_stop_at_the_audit(self):
        self.assertIn("the figures stop at it", self.summed()[0])
        self.since()
        summary, _ = self.summed()
        self.assertNotIn("the figures stop at it", summary)
        self.assertNotIn("Since the audit", summary)

    def test_tokens_that_are_missing_or_partial_are_not_measured(self):
        for tokens in (None, {"unknown": "no record"}, {"by_kind": [self.TOKENS], "partial_from": "2026-10-05T00:00:00+00:00"},
                       {"by_kind": [{**self.TOKENS, "output": "unknown"}]}, {"by_kind": []}):
            self.assertEqual(self.cards(self.summed(current={"tokens": tokens} if tokens else {})[0])["Tokens"], ("not measured", ""))
        whole = {"tokens": {"by_kind": [self.TOKENS]}}
        self.assertEqual(self.cards(self.summed(current=whole)[0])["Tokens"], ("100 M", "90% read again from the cache; CI's not in them"))

    def test_a_red_main_shows_though_the_summary_says_nothing_went_wrong(self):
        text = self.SUMMARY.replace("## To look at\n\n- `main` was red for two hours.\n\n", "")
        self.assertIn("<h2>To look at</h2><p>Runs failed on <code>main</code>: Quality at 1a2b3c4.</p>", self.summed(text)[0])
        self.assertNotIn("To look at", self.summed(text, {"ci": {**FIGURES["current"]["ci"], "failed_on_main": []}})[0])

    def test_what_is_left_or_was_not_read_is_named(self):
        left = {**FIGURES["leftovers"], "branches": ["feat/12-cancel"], "project": {"unknown": "no Project set"}}
        summary, _ = self.summed(leftovers=left)
        self.assertIn("<li>Remote branches: feat/12-cancel</li>", summary)
        self.assertIn("<li>Open with no size: not read</li>", summary)
        self.assertNotIn("Clean", self.summed(self.SUMMARY.replace("- stash: mocks of 12\n", ""), leftovers=left)[0])

    def test_a_summary_the_page_would_drop_or_miscount_is_refused(self):
        for old, new, said in (("## Possible tickets", "## Tickets", '"Tickets" is no section of it'), ("## To look at", "## Possible tickets", '"Possible tickets" is no section of it, or is there twice'),
                               ("## Repository", "### Repository", 'has no section "Repository"'), ("## What a user", "What a user", '"What a user will notice" is no section'), ("- The total is shown twice\n  on a phone.\n- A date is shown as stored.", "+ The total is shown twice.", "holds text and no item"),
                               ("## Possible tickets", "## Other questions", "is there twice")):
            (self.top / "summary.md").write_text(self.SUMMARY.replace(old, new), encoding="utf-8")
            (self.top / "flow-audit.json").write_text(json.dumps(FIGURES), encoding="utf-8")
            result = self.view("report", "--out", str(self.page), "--summary", str(self.top / "summary.md"), str(self.top / "flow-audit.json"))
            self.assertEqual(result.returncode, 1, new)
            self.assertIn(said, result.stderr)
        (self.top / "summary.md").write_text("## Possible tickets\n", encoding="utf-8")
        result = self.view("report", "--out", str(self.page), "--summary", str(self.top / "summary.md"), str(self.top / "flow-audit.json"))
        self.assertIn('the summary has no section "What a user will notice"', result.stderr)

    def test_with_rules_the_rules_changed_are_a_part_of_their_own_before_the_report(self):
        repo = self.checkout("acme", {".claude/daneel.json": json.dumps(SETTINGS), "docs/backend-rules.md": BACKEND_RULES})
        (self.top / "summary.md").write_text(self.SUMMARY, encoding="utf-8")
        (self.top / "flow-audit.json").write_text(json.dumps(FIGURES), encoding="utf-8")
        page = self.written("report", "--out", str(self.page), "--rules", "--summary", str(self.top / "summary.md"), str(self.top / "flow-audit.json"), cwd=repo)
        self.assertEqual(re.findall(r'<details class="full"><summary>([^<]+)', page), ["Rules and ADRs changed in the batch", "Full report"])
        self.assertNotIn("4. Rules", page)

    def test_with_rules_the_page_ends_with_every_rule_and_adr_changed_since_the_batch_end_before(self):
        """The batch end before is found from the figures' `current.since`: no ref is given."""
        repo = self.checkout("acme", {".claude/daneel.json": json.dumps(SETTINGS), "docs/backend-rules.md": BACKEND_RULES,
                                      "docs/frontend-rules.md": FRONTEND_RULES, "docs/decisions/001-integer-amounts.md": ADR})
        ended = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=5)
        figures = self.top / "flow-audit.json"
        figures.write_text(json.dumps({**FIGURES, "current": {**FIGURES["current"], "since": ended.isoformat()}}), encoding="utf-8")
        ask = ("report", "--out", str(self.page), "--rules", str(figures))
        self.assertIn('<h2>4. Rules and ADRs changed in the batch</h2><p class="none">No rules document and no ADR changed.</p>',
                      self.written(*ask, cwd=repo))
        self.edit(repo, "integer of cents (ADR-001).", "integer of cents, never a float (ADR-001).", path="docs/backend-rules.md")
        (repo / "docs/decisions/002-use-cases-take-services.md").write_text("# ADR-002\n\nA use case takes its services.\n", encoding="utf-8")
        git(repo, "add", "-A")
        later = (ended + timedelta(hours=1)).isoformat()
        subprocess.run(["git", "commit", "-q", "-m", "the batch's work"], cwd=repo, check=True, capture_output=True,
                       env={**os.environ, "GIT_COMMITTER_DATE": later, "GIT_AUTHOR_DATE": later})
        report, last = self.written(*ask, cwd=repo).split("<h2>4. Rules and ADRs changed in the batch</h2>")
        self.assertIn("<h2>3. Tickets</h2>", report)
        self.assertEqual(re.findall(r'<tr class="(\w+)" id="s\d+"><th>([^<]+)<span>', last), [("changed", "B2")])
        self.assertIn("An amount is an integer of cents<ins>, never a float</ins> (ADR-001).", last)
        self.assertIn("<code>docs/decisions/002-use-cases-take-services.md</code>, added", last)
        self.assertNotIn("4. Rules and ADRs", self.report())  # not asked: the page ends as before

    def test_with_rules_a_batch_end_before_this_checkout_s_first_commit_is_said_and_the_page_is_written(self):
        repo = self.checkout("acme", {".claude/daneel.json": json.dumps(SETTINGS), "docs/backend-rules.md": BACKEND_RULES})
        figures = self.top / "flow-audit.json"
        figures.write_text(json.dumps({**FIGURES, "current": {**FIGURES["current"], "since": "2001-02-03T04:05:06+00:00"}}), encoding="utf-8")
        page = self.written("report", "--out", str(self.page), "--rules", str(figures), cwd=repo)
        self.assertIn("<h2>1. Report</h2>", page)
        self.assertIn('<h2>4. Rules and ADRs changed in the batch</h2><p class="none">This checkout holds no commit from before 2001-02-03, '
                      "the batch end before: the rules are not compared.</p>", page)
        figures.write_text(json.dumps({**FIGURES, "current": {**FIGURES["current"], "since": None}}), encoding="utf-8")
        self.assertIn("The figures give no moment for the batch end before: the rules are not compared.",
                      self.written("report", "--out", str(self.page), "--rules", str(figures), cwd=repo))

    def without(self, *keys):
        """The figures, one key deep in them taken away."""
        figures = json.loads(json.dumps(FIGURES))
        held = figures
        for key in keys[:-1]:
            held = held[key]
        del held[keys[-1]]
        return figures

    def test_its_three_parts_come_in_the_owner_s_order(self):
        page = text_of(self.report())
        order = [page.index(part) for part in ("1. Report", "2. Open questions", "3. Tickets", "The audit's other sections")]
        self.assertEqual(order, sorted(order))

    def test_each_figure_stands_beside_the_batch_before_s(self):
        page = self.report()
        self.assertEqual(self.row(page, "Pull requests merged"), ["15", "7"])
        self.assertEqual(self.row(page, "Lines added"), ["4,631", "3,357"])
        self.assertEqual(self.row(page, "Minutes from opened to merged, median"), ["8.2", "5.8"])
        # The batch before was measured by a `flow` that had no such figure.
        self.assertEqual(self.row(page, "Minutes from opened to a first CI round, longest"), ["508.0 (#50)", "not in the figures"])
        self.assertEqual(self.row(page, "By type"), ["feat 4, fix 11", "feat 7"])
        self.assertEqual(self.row(page, "Closed without merging"), ["#44", "none"])
        self.assertEqual(self.row(page, "Failed checks, by workflow"), ["Quality 3", "—"])
        self.assertEqual(self.row(page, "Checks run again after a failure"), ["Review on fix/50-total ×2", "—"])
        # The batch before was measured by a `flow` that had no such figure.
        self.assertEqual(self.row(page, "Runs failed on main"), ["Quality at 1a2b3c4", "not in the figures"])

    def test_the_causes_of_the_later_rounds_are_those_that_happened_and_the_batch_s_alone(self):
        self.assertEqual(self.row(self.report(), "What caused them"),
                         ["a rebase after a failed check 2, a rebase 3, a fix 5", "—"])

    def test_a_first_batch_has_no_batch_before(self):
        page = self.report(self.without("previous"))
        self.assertEqual(self.row(page, "Pull requests merged"), ["15", "—"])
        self.assertIn("there is no batch before to compare", page)

    def test_the_backlog_is_shown_against_its_ceiling(self):
        page = self.report()
        self.assertEqual(self.row(page, "Weight, start → end"), ["59 → 90"])
        self.assertEqual(self.row(page, "Ceiling"), ["107 ✅ within it"])
        self.assertEqual(self.row(page, "Healthy size the project sets"), ["none set"])
        self.assertEqual(self.row(page, "Added by the agent"), ["#61 S"])
        self.assertEqual(self.row(page, "Removed: done"), ["#26 XL"])
        over = json.loads(json.dumps(FIGURES))
        over["current"]["backlog"]["within_ceiling"] = False
        self.assertEqual(self.row(self.report(over), "Ceiling"), ["107 over it"])

    def test_the_issues_are_those_created_and_closed_in_the_batch_and_never_its_audit_s(self):
        page = text_of(self.report())
        created = page.split("Issues created")[1].split("Issues closed")[0]
        closed = page.split("Issues closed")[1].split("Pull requests merged")[0]
        self.assertIn("An invoice is paid in two parts", created)
        self.assertNotIn("A reminder is sent twice", created)
        self.assertNotIn("An older question", created + closed)
        self.assertNotIn("Batch 2026-10-03", created + closed)
        self.assertIn("A reminder is sent twice", closed)
        self.assertEqual(self.row(self.report(), "#27"), ["A report nobody reads", "task", "not planned"])

    def test_a_pull_request_s_title_is_shown_as_text(self):
        page = self.report()
        self.assertEqual(self.row(page, "#50"), ["fix: an invoice&#x27;s total counts its &lt;discount&gt;", "2026-10-05 08:46"])
        self.assertNotIn("<discount>", page)

    def test_a_lane_shows_its_reports_its_findings_and_how_each_was_graded(self):
        page = self.report()
        self.assertIn("<h3>Reviewers in CI</h3>", page)   # the reviews made before the push are not counted here
        self.assertEqual(self.row(page, "frontend"), ["5", "3", "2", "0", "1", "0"])
        cut = json.loads(json.dumps(FIGURES))
        cut["lanes"]["cut"] = [50]
        self.assertIn("GitHub gave the comments of #50 in part", text_of(self.report(cut)))

    def test_the_usage_log_s_tools_show_their_runs_and_their_failures(self):
        page = self.report()
        self.assertEqual(self.row(page, "harness"), ["12", "3", "0"])
        self.assertEqual(self.row(page, "dev"), ["2", "0", "0"])
        self.assertIn("Never seen: generate-types.", text_of(page))
        self.assertEqual(self.row(page, "docs/new-rules.md"), ["12", "new"])

    def test_a_clean_end_shows_none_left_and_what_is_left_or_not_read_is_named(self):
        self.assertEqual(self.row(self.report(), "Remote branches"), ["✅ none"])
        left = json.loads(json.dumps(FIGURES))
        self.assertEqual(self.row(self.report(), "Open issues whose slices are all closed"), ["✅ none"])
        left["leftovers"].update(branches=["fix/50-total"], pull_requests=[57], parents_all_slices_closed=[370],
                                 project={"unknown": "no Project set (`plan-batch.owner`, `.number`)"})
        left["repository"]["dangling_paths"]["dead"] = {"docs/rules.md": ["src/old.rs"]}
        page = self.report(left)
        self.assertEqual(self.row(page, "Remote branches"), ["fix/50-total"])
        self.assertEqual(self.row(page, "Open pull requests"), ["#57"])
        self.assertEqual(self.row(page, "Open issues whose slices are all closed"), ["#370"])
        self.assertEqual(self.row(page, "The Project"), ["not read: no Project set (`plan-batch.owner`, `.number`)"])
        self.assertEqual(self.row(page, "Paths a guide names that are gone"), ["docs/rules.md: src/old.rs"])

    def test_the_audit_s_questions_and_tickets_are_its_own_words_drawn(self):
        page = self.report()
        questions = page.split("2. Open questions")[1].split("3. Tickets")[0]
        self.assertIn("<strong>#60</strong>: is a part paid by <code>transfer</code>", questions)
        self.assertIn("&lt;b&gt;Not markup&lt;/b&gt;", questions)
        tickets = text_of(page.split("3. Tickets")[1].split("<details")[0])
        self.assertLess(tickets.index("acme/tools#12"), tickets.index("One task: a check"))
        folded = text_of(page.split("<details")[1])
        self.assertIn("The audit's other sections (2)", folded)
        self.assertIn("Reading. The batch merged twice as many pull requests.", folded)
        self.assertNotIn("is a part paid", folded)

    def test_a_section_the_audit_lacks_and_an_audit_not_given_are_said(self):
        page = text_of(self.report(audit="## Open questions\n\nNone.\n"))
        self.assertIn('The audit has no section "Filed elsewhere".', page)
        self.assertIn('The audit has no section "Proposed".', page)
        self.assertEqual(text_of(self.report(audit=None)).count("The audit's text was not given (--audit)."), 3)

    def test_a_figure_the_document_does_not_hold_says_so_and_the_page_is_written(self):
        page = self.report(self.without("current", "ci", "rounds"))
        self.assertEqual(self.row(page, "CI rounds"), ["not in the figures", "9"])
        bare = text_of(self.report({"current": {}}))
        self.assertIn("not in the figures", bare)
        self.assertIn("3. Tickets", bare)

    def test_the_incomplete_oldest_figures_are_said_first(self):
        cut = json.loads(json.dumps(FIGURES))
        cut["truncated"] = ["pull requests", "CI runs"]
        page = text_of(self.report(cut))
        self.assertLess(page.index("The list of pull requests and CI runs does not reach back"), page.index("1. Report"))

    def test_its_title_names_the_batch_by_its_dates(self):
        page = self.report()
        self.assertEqual(page.split("<title>")[1].split("</title>")[0], "Batch 2026-10-03 to 2026-10-10")

    def test_what_is_not_the_audit_s_figures_is_refused_and_no_page_written(self):
        file = self.top / "flow-audit.json"
        for text, reason in (("", "is not JSON"), ("[]", "holds no `current` window"), ('{"previous": {}}', "holds no `current` window")):
            file.write_text(text, encoding="utf-8")
            result = self.view("report", "--out", str(self.page), str(file))
            self.assertEqual(result.returncode, 1)
            self.assertIn(reason, result.stderr)
        result = self.view("report", "--out", str(self.page), str(self.top / "none.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot be read", result.stderr)
        file.write_text(json.dumps(FIGURES), encoding="utf-8")
        result = self.view("report", "--out", str(self.page), "--audit", str(self.top / "none.md"), str(file))
        self.assertEqual(result.returncode, 1)
        self.assertIn("none.md cannot be read", result.stderr)
        self.assertFalse(self.page.exists())

    def test_it_reads_every_figure_from_the_document_the_audit_s_measure_writes(self):
        """The page is `app`'s and the document `flow`'s: the measure's own `main`, its readers of git and GitHub
        answering nothing, writes one; the page then holds no figure it could not find."""
        spec = importlib.util.spec_from_file_location("flow_audit_measure", MEASURE)
        measure = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(measure)
        ends = {"batch/3": "2026-10-10T09:00:00+00:00", "batch/2": "2026-10-03T22:00:00+00:00", "batch/1": "2026-09-26T22:00:00+00:00"}
        nothing = {"collect": ([], []), "_gh_json": [], "_gh_json_lines": [], "collect_reruns": [], "search_issues": [],
                   "collect_pull_request_records": [], "guide_lengths": {}, "_git": "",
                   "project_settings": None, "_comes_before": True}
        out = io.StringIO()
        with contextlib.ExitStack() as stack:
            for name, answer in nothing.items():
                stack.enter_context(mock.patch.object(measure, name, return_value=answer))
            stack.enter_context(mock.patch.object(measure, "batch_end_moment", side_effect=lambda tag: measure.parse_moment(ends[tag])))
            stack.enter_context(mock.patch.object(measure.backlog, "collect_backlog", return_value=[]))
            stack.enter_context(contextlib.redirect_stdout(out))
            self.assertEqual(measure.main(["batch/2", "batch/3", "--previous", "batch/1"]), 0)
        page = self.report(out.getvalue())
        self.assertNotIn("not in the figures", page)
        self.assertEqual(self.row(page, "Pull requests merged"), ["0", "0"])
        self.assertEqual(self.row(page, "The Project"), ["not read: no Project set (`plan-batch.owner`, `.number`)"])


class TheDesignPage(View):
    def project(self):
        """`service.rs` is over its ceiling; `list/` is a folder no ticket touches."""
        return self.checkout("acme", {
            "src-tauri/src/orders/service.rs": "x\n" * 917, "src-tauri/src/orders/api.rs": "x\n" * 40,
            "src-tauri/src/orders/service_tests.rs": "x\n" * 300, "src-tauri/src/orders/list/rows.rs": "x\n" * 30,
            "src-tauri/src/orders/list/sort.rs": "x\n" * 12, "src-tauri/src/other.rs": "x\n"})

    def design(self, repo, *trees, **ticket):
        file = self.top / "design.json"
        file.write_text(json.dumps({"tickets": [{"id": 12, "says": "The import leaves the <service>.", "folders": ["src-tauri/src/orders"],
                                                 "trees": list(trees), **ticket}]}), encoding="utf-8")
        return self.view("design", "--out", str(self.page), str(file), cwd=repo)

    def trees(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.page.read_text(encoding="utf-8")
        return re.findall(r'<h3>(.*?)</h3><pre class="tree">(.*?)</pre>', page, re.DOTALL)

    SPLIT = {"changed": {"src-tauri/src/orders/service.rs": [580, "the import leaves"]},
             "added": {"src-tauri/src/orders/import/parse.rs": [340, "the import"]}}

    def test_the_folder_today_then_after_the_change_bold(self):
        today, after = self.trees(self.design(self.project(), self.SPLIT))
        self.assertEqual(today, ("Today", "\n".join((
            "src-tauri/src/orders/",
            "├── list/         2 files, 42 lines",
            "├── api.rs        40",
            "└── service.rs    917  frozen"))))
        self.assertEqual(after, ("After", "\n".join((
            "src-tauri/src/orders/",
            "<b>├── import/       new</b>",
            "<b>│   └── parse.rs  new, ~340  the import</b>",
            "├── list/         2 files, 42 lines",
            "├── api.rs        40",
            "<b>└── service.rs    917 → ~580  the import leaves</b>"))))
        page = self.page.read_text(encoding="utf-8")
        self.assertIn("<title>acme · Design 12</title>", page)
        self.assertIn("<p>The import leaves the &lt;service&gt;.</p>", page)

    def test_a_choice_shows_one_tree_an_answer_and_opens_the_same_folders_in_each(self):
        inside = {"name": "B: in the list", "changed": {"src-tauri/src/orders/list/rows.rs": [370, "takes the import"],
                                                       "src-tauri/src/orders/list/sort.rs": [0, "into rows"]}}
        trees = self.trees(self.design(self.project(), {"name": "A: its own folder", **self.SPLIT}, inside))
        self.assertEqual([name for name, _ in trees], ["Today", "A: its own folder", "B: in the list"])
        for _, text in trees:
            self.assertRegex(text, r"│   ├── rows\.rs +30")
        self.assertIn("12 → gone  into rows</b>", trees[2][1])
        self.assertIn("917  frozen", trees[2][1])

    def test_a_folder_that_holds_other_files_is_not_new_and_a_path_is_read_as_git_writes_it(self):
        repo = self.project()
        (repo / "src-tauri/src/orders/data").mkdir()
        (repo / "src-tauri/src/orders/data/rates.json").write_text("{}")
        _, (_, after) = self.trees(self.design(repo, {"added": {"src-tauri/src/orders/data/load.rs": [20, "reads the rates"]}},
                                               folders=["src-tauri/./src//orders/"]))
        self.assertRegex(after, r"├── data/\n<b>│   └── load\.rs +new, ~20  reads the rates</b>")

    def test_the_project_s_own_ceiling_says_what_is_frozen(self):
        repo = self.project()
        (repo / ".claude").mkdir()
        (repo / ".claude/daneel.json").write_text(json.dumps({"size-check": {"rust": 1000}}), encoding="utf-8")
        self.assertNotIn("frozen", str(self.trees(self.design(repo, self.SPLIT))))

    def test_what_the_checkout_does_not_hold_is_refused(self):
        repo, at = self.project(), "src-tauri/src/orders/"
        for tree, ticket, said in (
                ({"changed": {at + "gone.rs": [10, "x"]}}, {}, "is no production file of the folders shown"),
                ({"changed": {at + "service_tests.rs": [10, "x"]}}, {}, "is no production file"),
                ({"changed": {"src-tauri/src/other.rs": [10, "x"]}}, {}, "is no production file"),
                ({"added": {at + "api.rs": [10, "x"]}}, {}, "is added, and exists"),
                ({"added": {"src/new.ts": [10, "x"]}}, {}, "outside the folders shown"),
                ({"added": {at + "../new.rs": [10, "x"]}}, {}, "outside the folders shown"),
                ({"added": {at + "new_tests.rs": [10, "x"]}}, {}, "a test file"),
                ({"added": {at + "new.rs": 10}}, {}, "[lines, words]"), ({"added": {at + "new.rs": [0, "x"]}}, {}, "1 or more"),
                ({}, {}, "nothing is changed or added"), ({**self.SPLIT, "why": "x"}, {}, "unknown why"),
                (self.SPLIT, {"folders": ["src/none"]}, "is no folder of the checkout, given from its root; for a folder to create, give the one above it"),
                (self.SPLIT, {"folders": [at, at + "list"]}, "is shown twice"), (self.SPLIT, {"says": ""}, "has no sentence"),
                (self.SPLIT, {"trees": [self.SPLIT, self.SPLIT]}, "a name of its own")):
            result = self.design(repo, tree, **ticket)
            self.assertEqual(result.returncode, 1, said)
            self.assertIn(said, result.stderr)
            self.assertFalse(self.page.exists())

    def test_outside_a_checkout_and_without_a_document_it_is_refused(self):
        self.assertIn("not in a git checkout", self.design(self.work, self.SPLIT).stderr)
        result = self.view("design", "--out", str(self.page), str(self.top / "none.json"), cwd=self.project())
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a JSON document", result.stderr)


class ThePage(View):
    def changed(self):
        repo = self.checkout()
        self.edit(repo, "due 30 days", "due 45 days")
        return repo

    def test_its_path_is_printed_and_the_browser_asked_for_that_page(self):
        result = self.view("diff", "--out", str(self.page), str(self.changed()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(self.page), ASKED, share(self.page)])
        self.assertEqual(self.opened.read_text().splitlines(), [self.page.as_uri()])

    def test_with_no_display_no_browser_is_asked_and_the_page_is_written_all_the_same(self):
        result = self.view("diff", "--out", str(self.page), str(self.changed()), display=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         [str(self.page), "not opened: there is no display; the page is to be opened by hand", share(self.page)])
        self.assertTrue(self.page.is_file())
        self.assertFalse(self.opened.exists())

    def test_with_a_display_and_no_browser_found_it_says_so(self):
        (self.bin / "xdg-open").unlink()
        result = self.view("diff", "--out", str(self.page), str(self.changed()), browser=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         [str(self.page), "not opened: no browser was found; the page is to be opened by hand", share(self.page)])
        self.assertFalse(self.opened.exists())

    def test_a_page_inside_the_project_s_checkout_is_refused(self):
        repo = self.changed()
        result = self.view("diff", "--out", "docs/page.html", ".", cwd=repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("inside the project's checkout", result.stderr)
        self.assertFalse((repo / "docs").exists())
        self.assertFalse(self.opened.exists())

    def settings(self, repo, section):
        (repo / ".claude").mkdir()
        (repo / ".claude/daneel.json").write_text(json.dumps({"proposal-view": section, "review": {"owners": "x"}}), encoding="utf-8")

    def test_the_project_s_folder_takes_the_page_under_the_name_given(self):
        repo = self.changed()
        self.settings(repo, {"folder": "~/Pages/proposals"})   # HOME is the test's folder
        result = self.view("diff", "--out", str(self.page), ".", cwd=repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.top / "Pages/proposals/page.html"
        self.assertEqual(result.stdout.splitlines(), [str(page), ASKED, share(self.page)])
        self.assertIn("<ins>45</ins> days", page.read_text(encoding="utf-8"))
        self.assertEqual(self.page.read_bytes(), page.read_bytes())  # the copy a session can attach
        self.assertEqual(self.opened.read_text().splitlines(), [page.as_uri()])

    def test_a_folder_of_the_project_s_checkout_is_refused_as_a_page_there(self):
        repo = self.changed()
        self.settings(repo, {"folder": str(repo / "docs")})
        result = self.view("diff", "--out", str(self.page), ".", cwd=repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("inside the project's checkout", result.stderr)
        self.assertFalse((repo / "docs").exists())

    def test_a_folder_that_starts_nowhere_and_a_setting_no_piece_reads_are_refused(self):
        repo = self.changed()
        for section, said in (({"folder": "pages"}, "a folder from `~` or `/`"), ({"folder": 3}, "a folder from `~` or `/`"),
                              ({"folder": "~/p", "open": "firefox"}, "unknown proposal-view settings in .claude/daneel.json: open")):
            shutil.rmtree(repo / ".claude", ignore_errors=True)
            self.settings(repo, section)
            result = self.view("diff", "--out", str(self.page), ".", cwd=repo)
            self.assertEqual(result.returncode, 1, section)
            self.assertIn(said, result.stderr)
            self.assertFalse(self.page.exists())
            self.assertFalse(self.opened.exists())

    def test_a_page_is_written_into_a_folder_that_does_not_exist_yet(self):
        self.assertFalse(self.page.parent.exists())
        self.view("diff", "--out", str(self.page), str(self.changed()))
        self.assertTrue(self.page.is_file())

    def test_a_missing_argument_is_a_usage_error(self):
        for args in ([], ["mocks"], ["mocks", "--out", str(self.page)], ["diff", str(self.work)], ["other", "--out", str(self.page), "x"]):
            with self.subTest(args):
                result = self.view(*args)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(self.opened.exists())


if __name__ == "__main__":
    unittest.main()

"""Tests for app's visual-proof-capture.mjs, run with `python3 -m unittest discover -s tests`.
Each test runs the script in a temporary checkout whose Playwright and Vite are stand-ins:
Playwright writes a file for each screenshot, and Vite serves the checkout's files. No
browser runs, and the `git add` is asserted on the checkout's index."""

import json
import os
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/app/skills/visual-proof/scripts/visual-proof-capture.mjs"
NODE = shutil.which("node")

PLAYWRIGHT = """\
const fs = require("fs");
const stub = JSON.parse(fs.readFileSync("stub.json", "utf8"));
exports.chromium = {
  async launch() {
    return {
      async newContext() {
        return {
          async newPage() {
            const handlers = [];
            // The page's scroll: a box is given where it sits before any scroll.
            const view = { x: 0, y: 0 };
            const shown = (box) => box && { ...box, x: box.x - view.x, y: box.y - view.y };
            return {
              on(event, fn) { if (event === "console") handlers.push(fn); },
              async goto(url) {
                const page = await fetch(url);
                if (!page.ok) throw new Error(`goto ${url}: ${page.status}`);
                fs.appendFileSync("served.log", (await page.text()) + "\\n");
                for (const text of stub.console) {
                  for (const fn of handlers) fn({ type: () => "error", text: () => text });
                }
              },
              async waitForSelector() {},
              locator(selector) {
                const state = selector.replace(/^#state-/, "");
                const frame = (stub.frames ?? {})[state] ?? { x: 100, y: 50, width: 400, height: 200 };
                return {
                  async count() { return stub.states.includes(state) ? 1 : 0; },
                  async screenshot({ path }) { fs.writeFileSync(path, "png"); },
                  async boundingBox() { return shown(frame); },
                  locator(inner) {
                    const boxes = ((stub.boxes ?? {})[state] ?? {})[inner] ?? [];
                    const at = (stub.at ?? {})[state]?.[inner] ?? [];
                    return {
                      async count() { return boxes.length; },
                      nth(i) {
                        return {
                          async boundingBox() { return shown(boxes[i]); },
                          // The script's own function, run on a page that answers as a browser does:
                          // `at` says what is at the element's centre ("self" by default, "inside",
                          // "holder", "other", "nothing", and "inert" for an element under another
                          // that takes no pointer events); outside the viewport nothing is hit.
                          async evaluate(fn) {
                            const node = {
                              getBoundingClientRect: () => shown(boxes[i]) ?? { x: 0, y: 0, width: 0, height: 0 },
                              contains: (other) => other === node || other === inside,
                            };
                            const inside = { contains: () => false };
                            const holder = { contains: (other) => other === node };
                            const other = { contains: () => false };
                            const hit = { self: node, inside, holder, other, inert: other, nothing: null }[at[i] ?? "self"];
                            globalThis.window = {
                              innerWidth: 1600,
                              innerHeight: 900,
                              scrollBy({ left, top }) { view.x += left; view.y += top; },
                            };
                            globalThis.document = {
                              elementFromPoint: (x, y) => (x < 0 || y < 0 || x >= 1600 || y >= 900 ? null : hit),
                            };
                            globalThis.getComputedStyle = () => ({ pointerEvents: at[i] === "inert" ? "none" : "auto" });
                            return fn(node);
                          },
                        };
                      },
                    };
                  },
                };
              },
            };
          },
          async close() {},
        };
      },
      async close() {},
    };
  },
};
"""

VITE = """\
#!/usr/bin/env node
const fs = require("fs");
const http = require("http");
const args = process.argv.slice(2);
fs.writeFileSync("vite.json", JSON.stringify({ pid: process.pid, args }));
if (process.env.STUB_VITE_FAIL) {
  console.error("Port is already in use");
  process.exit(1);
}
setTimeout(() => {
  http.createServer((request, response) => {
    const path = request.url.split("?")[0].slice(1);
    if (fs.existsSync(path)) response.end(fs.readFileSync(path));
    else { response.statusCode = 404; response.end(); }
  }).listen(Number(args[args.indexOf("--port") + 1]), args[args.indexOf("--host") + 1]);
}, 500);
"""


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@unittest.skipUnless(NODE, "node is not installed")
class Capture(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(self.stop_vite)
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True)
        (self.dir / "package.json").write_text("{}")
        (self.dir / "node_modules/playwright").mkdir(parents=True)
        (self.dir / "node_modules/playwright/index.js").write_text(PLAYWRIGHT)
        vite = self.dir / "node_modules/.bin/vite"
        vite.parent.mkdir()
        vite.write_text(VITE)
        vite.chmod(vite.stat().st_mode | stat.S_IXUSR)
        (self.dir / "src/__preview__").mkdir(parents=True)
        (self.dir / "src/__preview__/main.tsx").write_text("// the states\n")
        self.port = free_port()
        self.stub(states=["idle", "error"])

    def stop_vite(self):
        """A test that fails leaves no stand-in Vite running."""
        record = self.dir / "vite.json"
        if record.exists():
            pid = json.loads(record.read_text())["pid"]
            if alive(pid):
                os.kill(pid, 9)

    def stub(self, states, console=(), boxes=None, frames=None, at=None):
        """What the stand-in Playwright finds: the states, and in each the boxes a selector
        matches; a state's own box is 400 by 200 at (100, 50) unless `frames` says so. `at`
        says, per state and selector, what is at each element's centre: itself unless named."""
        (self.dir / "stub.json").write_text(json.dumps(
            {"states": states, "console": list(console), "boxes": boxes or {}, "frames": frames or {}, "at": at or {}}))

    def run_capture(self, *args, env=None):
        command = [NODE, str(SCRIPT), "--port", str(self.port), "--host", "127.0.0.1", "--name", "LoginForm", *args]
        return subprocess.run(command, cwd=self.dir, capture_output=True, text=True, timeout=30,
                              env=os.environ | (env or {}))

    def staged(self):
        listed = subprocess.run(["git", "ls-files"], cwd=self.dir, capture_output=True, text=True, check=True)
        return sorted(listed.stdout.split())

    def assert_cleaned_up(self):
        self.assertFalse((self.dir / "preview.html").exists())
        self.assertFalse((self.dir / "src/__preview__").exists())
        pid = json.loads((self.dir / "vite.json").read_text())["pid"]
        deadline = time.time() + 3
        while alive(pid) and time.time() < deadline:
            time.sleep(0.05)
        self.assertFalse(alive(pid), "Vite still runs")

    def test_a_capture_serves_the_preview_stages_its_screenshots_and_cleans_up(self):
        done = self.run_capture("--states", "idle,error", "--stage")
        self.assertEqual(done.returncode, 0, done.stderr)
        shots = [f"screenshots/LoginForm-{scheme}-{state}.png" for scheme in ("light", "dark") for state in ("idle", "error")]
        self.assertEqual(self.staged(), sorted(shots))
        served = (self.dir / "served.log").read_text()
        self.assertIn("<title>LoginForm — Visual Preview</title>", served)
        self.assertIn('<script type="module" src="/src/__preview__/main.tsx"></script>', served)
        vite = json.loads((self.dir / "vite.json").read_text())["args"]
        self.assertEqual(vite, ["--port", str(self.port), "--host", "127.0.0.1", "--strictPort"])
        self.assertIn("Screenshots staged (4):\n- screenshots/LoginForm-light-idle.png", done.stdout)
        self.assertIn("No console errors detected during capture.", done.stdout)
        self.assert_cleaned_up()

    def test_console_errors_are_reported_and_their_file_is_never_staged(self):
        self.stub(states=["idle"], console=["boom"])
        done = self.run_capture("--stage")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.dir / "screenshots/.console-errors.json").exists())
        self.assertNotIn("screenshots/.console-errors.json", self.staged())
        self.assertIn("Console errors detected (2)", done.stdout)
        self.assertIn("  [dark] boom", done.stdout)
        self.assert_cleaned_up()

    def test_without_stage_nothing_is_staged(self):
        done = self.run_capture("--out", "mocks")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.staged(), [])
        self.assertTrue((self.dir / "mocks/LoginForm-dark-idle.png").exists())
        self.assertIn("Screenshots written (2):", done.stdout)
        self.assert_cleaned_up()

    def test_a_state_with_no_element_fails_stages_nothing_and_cleans_up(self):
        done = self.run_capture("--states", "idle,empty", "--stage")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no #state-{name} element for: empty", done.stderr)
        self.assertEqual(self.staged(), [])
        self.assert_cleaned_up()

    def test_a_vite_that_stops_before_answering_fails_and_cleans_up(self):
        done = self.run_capture("--stage", env={"STUB_VITE_FAIL": "1"})
        self.assertEqual(done.returncode, 1)
        self.assertIn("Vite stopped before answering", done.stderr)
        self.assertIn("Port is already in use", done.stderr)
        self.assert_cleaned_up()

    def test_a_capture_stopped_by_a_signal_stops_vite_and_cleans_up(self):
        command = [NODE, str(SCRIPT), "--port", str(self.port), "--host", "127.0.0.1", "--name", "LoginForm"]
        capture = subprocess.Popen(command, cwd=self.dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 10
        while not (self.dir / "vite.json").exists() and time.time() < deadline:
            time.sleep(0.05)
        capture.terminate()
        self.assertEqual(capture.wait(timeout=10), 1)
        self.assert_cleaned_up()

    def test_what_a_proposal_adds_and_removes_is_placed_in_each_screenshot_and_no_image_is_changed(self):
        self.stub(states=["row", "row-current"], boxes={
            "row": {".total": [{"x": 200, "y": 100, "width": 100, "height": 50}], ".gone": [{"x": 0, "y": 0, "width": 9, "height": 9}]},
            "row-current": {".gone": [{"x": 100, "y": 50, "width": 400, "height": 20}, {"x": 300, "y": 150, "width": 40, "height": 10}],
                            ".total": [{"x": 0, "y": 0, "width": 9, "height": 9}]}})
        done = self.run_capture("--states", "row,row-current", "--added", ".total", "--removed", ".gone", "--out", "mocks")
        self.assertEqual(done.returncode, 0, done.stderr)
        marks = json.loads((self.dir / "mocks/LoginForm.marks.json").read_text())
        self.assertEqual(marks, {
            "LoginForm-light-row.png": [[0.25, 0.25, 0.25, 0.25]],
            "LoginForm-light-row-current.png": [[0, 0, 1, 0.1], [0.5, 0.5, 0.1, 0.05]],
            "LoginForm-dark-row.png": [[0.25, 0.25, 0.25, 0.25]],
            "LoginForm-dark-row-current.png": [[0, 0, 1, 0.1], [0.5, 0.5, 0.1, 0.05]],
        })
        self.assertEqual((self.dir / "mocks/LoginForm-light-row.png").read_text(), "png")
        self.assertIn("Marks written for 4 of them: mocks/LoginForm.marks.json", done.stdout)
        self.assert_cleaned_up()

    def test_a_selector_that_finds_nothing_in_any_state_fails_and_writes_no_marks(self):
        self.stub(states=["row", "row-current"], boxes={"row": {".total": [{"x": 200, "y": 100, "width": 100, "height": 50}]}})
        done = self.run_capture("--states", "row,row-current", "--added", ".total,.typo", "--removed", ".gone", "--stage")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no element in any state for: .typo, .gone", done.stderr)
        self.assertFalse((self.dir / "screenshots/LoginForm.marks.json").exists())
        self.assertEqual(self.staged(), [])
        self.assert_cleaned_up()

    def test_an_element_that_is_not_drawn_has_no_place(self):
        self.stub(states=["row"], boxes={"row": {".total": [None]}})
        done = self.run_capture("--states", "row", "--added", ".total")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no element in any state for: .total", done.stderr)

    def test_an_element_that_another_one_covers_has_no_mark(self):
        """Daneel ticket #330: a list's row under a dialog was outlined over the dialog."""
        box = {"x": 200, "y": 100, "width": 100, "height": 50}
        self.stub(states=["dialog"], boxes={"dialog": {".row": [box, {**box, "y": 150}]}}, at={"dialog": {".row": ["other", "self"]}})
        done = self.run_capture("--states", "dialog", "--added", ".row")
        self.assertEqual(done.returncode, 0, done.stderr)
        marks = json.loads((self.dir / "screenshots/LoginForm.marks.json").read_text())
        self.assertEqual(marks["LoginForm-light-dialog.png"], [[0.25, 0.5, 0.25, 0.25]])

    def test_in_doubt_an_element_keeps_its_mark(self):
        """What is at its centre is an element it holds, one that holds it, or nothing; or it takes no pointer
        events, as a disabled button does, and hit testing gives what is under it."""
        box = {"x": 200, "y": 100, "width": 100, "height": 50}
        self.stub(states=["idle"], boxes={"idle": {".new": [box] * 4}}, at={"idle": {".new": ["inside", "holder", "nothing", "inert"]}})
        done = self.run_capture("--added", ".new")
        self.assertEqual(done.returncode, 0, done.stderr)
        marks = json.loads((self.dir / "screenshots/LoginForm.marks.json").read_text())
        self.assertEqual(marks["LoginForm-dark-idle.png"], [[0.25, 0.25, 0.25, 0.25]] * 4)

    def test_an_element_below_the_viewport_is_scrolled_to_and_placed_where_the_scroll_left_its_state(self):
        frames = {"long": {"x": 100, "y": 50, "width": 400, "height": 4000}}
        low = {"x": 200, "y": 2050, "width": 100, "height": 400}
        self.stub(states=["long"], frames=frames, boxes={"long": {".row": [low, {**low, "y": 3050}]}},
                  at={"long": {".row": ["self", "other"]}})
        done = self.run_capture("--states", "long", "--added", ".row")
        self.assertEqual(done.returncode, 0, done.stderr)
        marks = json.loads((self.dir / "screenshots/LoginForm.marks.json").read_text())
        self.assertEqual(marks["LoginForm-light-long.png"], [[0.25, 0.5, 0.25, 0.1]])

    def test_a_selector_whose_every_element_is_covered_fails_and_says_so(self):
        box = {"x": 200, "y": 100, "width": 100, "height": 50}
        self.stub(states=["dialog"], boxes={"dialog": {".row": [box]}}, at={"dialog": {".row": ["other"]}})
        done = self.run_capture("--states", "dialog", "--added", ".row")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no element in any state for: .row", done.stderr)
        self.assertIn("an element that another one covers at its centre is not counted", done.stderr)
        self.assertFalse((self.dir / "screenshots/LoginForm.marks.json").exists())

    def test_a_capture_given_nothing_to_mark_writes_no_marks_and_removes_an_earlier_run_s(self):
        (self.dir / "screenshots").mkdir()
        (self.dir / "screenshots/LoginForm.marks.json").write_text("{}")
        done = self.run_capture("--stage")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.dir / "screenshots/LoginForm.marks.json").exists())
        self.assertNotIn("Marks written", done.stdout)
        self.assertEqual(self.staged(), ["screenshots/LoginForm-dark-idle.png", "screenshots/LoginForm-light-idle.png"])

    def test_the_marks_are_never_staged(self):
        self.stub(states=["idle"], boxes={"idle": {".total": [{"x": 200, "y": 100, "width": 100, "height": 50}]}})
        done = self.run_capture("--added", ".total", "--stage")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.dir / "screenshots/LoginForm.marks.json").exists())
        self.assertEqual(self.staged(), ["screenshots/LoginForm-dark-idle.png", "screenshots/LoginForm-light-idle.png"])

    def test_no_preview_states_is_a_usage_error_that_writes_nothing(self):
        shutil.rmtree(self.dir / "src/__preview__")
        done = self.run_capture()
        self.assertEqual(done.returncode, 2)
        self.assertIn("no src/__preview__/main.tsx", done.stderr)
        self.assertFalse((self.dir / "preview.html").exists())
        self.assertFalse((self.dir / "vite.json").exists())

    def test_missing_dependencies_are_a_usage_error(self):
        shutil.rmtree(self.dir / "node_modules/playwright")
        done = self.run_capture()
        self.assertEqual(done.returncode, 2)
        self.assertIn("no node_modules/playwright", done.stderr)
        self.assertTrue((self.dir / "src/__preview__/main.tsx").exists())

    def test_an_unknown_flag_is_a_usage_error(self):
        done = self.run_capture("--state", "idle")
        self.assertEqual(done.returncode, 2)
        self.assertIn("unexpected argument --state", done.stderr)


if __name__ == "__main__":
    unittest.main()

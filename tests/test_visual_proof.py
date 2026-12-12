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
                return {
                  async count() { return stub.states.includes(state) ? 1 : 0; },
                  async screenshot({ path }) { fs.writeFileSync(path, "png"); },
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

    def stub(self, states, console=()):
        (self.dir / "stub.json").write_text(json.dumps({"states": states, "console": list(console)}))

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

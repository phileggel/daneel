#!/usr/bin/env node

/**
 * The visual proof's capture, for the /visual-proof and /design-proposal skills, run from
 * the project's checkout once the agent has written `src/__preview__/main.tsx`.
 *
 * It writes `preview.html`, starts the project's Vite (`node_modules/.bin/vite
 * --strictPort`) as its own child, waits until it answers, screenshots one element per
 * state in light and dark with the project's Playwright, records the console errors,
 * stops Vite, and removes `preview.html` and `src/__preview__/` whatever the capture did.
 *
 * Arguments (each also read from its environment variable, the argument first):
 *   --port / VP_PORT   Vite's port (required)
 *   --host / VP_HOST   Vite's host (required)
 *   --name / VP_NAME   the component's name, in the page title and the file names (required)
 *   --states / VP_STATES  comma-separated states, each a `#state-{name}` id (default: idle)
 *   --mask / VP_MASK   comma-separated CSS selectors masked in the screenshots
 *   --added            comma-separated selectors of what a proposal adds, looked for in each
 *                      state but a `-current` one
 *   --removed          comma-separated selectors of what it removes, looked for in each
 *                      `-current` state
 *   --out / VP_OUT_DIR the output folder (default `screenshots`, under the working directory)
 *   --stage            `git add` the screenshots this run wrote, never `.console-errors.json`
 *
 * Writes {out}/{name}-{light|dark}-{state}.png, and {out}/.console-errors.json when the
 * capture saw console errors. With `--added` or `--removed` it writes {out}/{name}.marks.json:
 * per screenshot, where each element found sits in it, as `[left, top, width, height]` in
 * parts of the screenshot's width and height. An element that another one covers at its
 * centre (a list's row under a dialog) is not found: it has no mark. The screenshots carry
 * no mark: the page that shows them draws the marks (`proposal-view.py`). Prints the report on stdout; progress
 * and errors go to stderr.
 *
 * Exit codes: 0 captured; 1 the capture failed (Vite never answered, a state with no
 * element, a selector of `--added` or `--removed` that found nothing, or covered elements
 * only, in any state,
 * Playwright or git failed), nothing staged; 2 usage error or dependencies missing,
 * nothing written.
 */

import { spawn, execFileSync } from "node:child_process";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";

const PREVIEW_DIR = "src/__preview__";
const ENTRY = `${PREVIEW_DIR}/main.tsx`;
const PAGE = "preview.html";
const WAIT_MS = 30000;

function usage(message) {
  console.error(`error: ${message}`);
  process.exit(2);
}

// `--port 1420` or `--port=1420`; a skill's allowed-tools can name the script with
// its arguments, where an environment-variable prefix would not match.
// A flag it does not know is a usage error: `--state` for `--states` would capture idle
// alone and pass.
const FLAGS = new Set(["port", "host", "name", "states", "mask", "out", "added", "removed"]);
const ARGS = {};
let STAGE = false;
for (let i = 2; i < process.argv.length; i++) {
  if (process.argv[i] === "--stage") {
    STAGE = true;
    continue;
  }
  const match = /^--([a-z]+)(?:=(.*))?$/.exec(process.argv[i]);
  if (!match || !FLAGS.has(match[1])) usage(`unexpected argument ${process.argv[i]}`);
  ARGS[match[1]] = match[2] ?? process.argv[++i];
  if (ARGS[match[1]] === undefined || ARGS[match[1]].startsWith("--")) {
    usage(`--${match[1]} takes a value`);
  }
}
const PORT = ARGS.port ?? process.env.VP_PORT;
const HOST = ARGS.host ?? process.env.VP_HOST;
const NAME = ARGS.name ?? process.env.VP_NAME;
const STATES = (ARGS.states ?? process.env.VP_STATES ?? "idle").split(",");
const MASK_SELECTORS = (ARGS.mask ?? process.env.VP_MASK ?? "").split(",").filter(Boolean);
const OUT_DIR = ARGS.out ?? process.env.VP_OUT_DIR ?? "screenshots";
const ADDED = (ARGS.added ?? "").split(",").filter(Boolean);
const REMOVED = (ARGS.removed ?? "").split(",").filter(Boolean);
const MARKS = `${OUT_DIR}/${NAME}.marks.json`;

if (!PORT || !HOST || !NAME) usage("--port, --host and --name (or VP_PORT, VP_HOST, VP_NAME) are required");

// Playwright and Vite are the project's dependencies, not the plugin's: resolve them from
// the project's checkout (the working directory), never from this script's folder.
let chromium;
try {
  ({ chromium } = createRequire(join(process.cwd(), "package.json"))("playwright"));
} catch {
  usage("no node_modules/playwright: install the project's dependencies");
}
const VITE = join(process.cwd(), "node_modules", ".bin", "vite");
if (!existsSync(VITE)) usage("no node_modules/.bin/vite: install the project's dependencies");
if (!existsSync(ENTRY)) usage(`no ${ENTRY}: write the preview's states first`);

let vite = null;

const running = () => vite?.pid !== undefined && vite.exitCode === null && vite.signalCode === null;

function signalVite(signal) {
  try {
    process.kill(-vite.pid, signal); // Vite and what it started
  } catch {
    vite.kill(signal);
  }
}

// Synchronous, so that a signal runs it whole: on a signal Vite gets SIGTERM only.
function cleanUp() {
  if (running()) signalVite("SIGTERM");
  rmSync(PAGE, { force: true });
  rmSync(PREVIEW_DIR, { recursive: true, force: true });
}

// Vite given 5s to stop, then killed.
async function stopped() {
  const deadline = Date.now() + 5000;
  while (running() && Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  if (running()) signalVite("SIGKILL");
}

for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) {
  process.on(signal, () => {
    cleanUp();
    process.exit(1);
  });
}

writeFileSync(
  PAGE,
  `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>${NAME} — Visual Preview</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/${ENTRY}"></script>
  </body>
</html>
`,
);

async function startVite() {
  let log = "";
  vite = spawn(VITE, ["--port", PORT, "--host", HOST, "--strictPort"], {
    detached: true,
    stdio: ["ignore", "ignore", "pipe"],
  });
  let failed = false;
  vite.on("error", (error) => {
    failed = true;
    log += error.message;
  });
  vite.stderr.on("data", (chunk) => (log += chunk));
  const url = `http://${HOST}:${PORT}/${PAGE}`;
  const deadline = Date.now() + WAIT_MS;
  while (Date.now() < deadline) {
    if (failed || vite.exitCode !== null || vite.signalCode !== null) {
      throw new Error(`Vite stopped before answering:\n${log.trim()}`);
    }
    try {
      if ((await fetch(url)).ok) return;
    } catch {
      // not listening yet
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Vite did not answer at ${url} within ${WAIT_MS / 1000}s`);
}

// Run in the page: whether another element covers this one at its centre. The page is
// scrolled to that centre first, since hit testing reads the viewport only; no scroll
// container inside the page moves, so the state is captured as it was. In doubt the
// element is kept, the images staying the proof: nothing at its centre, itself, an element
// it holds or one that holds it, and an element that takes no pointer events (a disabled
// button, a badge), which hit testing never returns.
function covered(node) {
  const centre = () => {
    const box = node.getBoundingClientRect();
    return [box.x + box.width / 2, box.y + box.height / 2];
  };
  let [x, y] = centre();
  window.scrollBy({ left: x - window.innerWidth / 2, top: y - window.innerHeight / 2, behavior: "instant" });
  [x, y] = centre();
  const top = document.elementFromPoint(x, y);
  if (!top || getComputedStyle(node).pointerEvents === "none") return false;
  return !node.contains(top) && !top.contains(node);
}

// Where each element the selectors find sits in the state's screenshot, in parts of its
// width and height. An element that is not drawn, or that another one covers, has no place.
async function places(state, selectors, found) {
  const rects = [];
  for (const selector of selectors) {
    const matches = state.locator(selector);
    const count = await matches.count();
    for (let i = 0; i < count; i++) {
      if (await matches.nth(i).evaluate(covered)) continue;
      // Both boxes are read after the scroll, which moved them together.
      const frame = await state.boundingBox();
      const box = await matches.nth(i).boundingBox();
      if (!box || !frame || frame.width === 0 || frame.height === 0) continue;
      found.add(selector);
      rects.push(
        [(box.x - frame.x) / frame.width, (box.y - frame.y) / frame.height, box.width / frame.width, box.height / frame.height].map(
          (part) => Math.round(part * 10000) / 10000,
        ),
      );
    }
  }
  return rects;
}

async function capture() {
  const written = [];
  const marks = {};
  const found = new Set();
  const consoleErrors = [];
  const missing = new Set();
  mkdirSync(OUT_DIR, { recursive: true });
  // The file exists after a run only if that run saw console errors.
  rmSync(`${OUT_DIR}/.console-errors.json`, { force: true });
  // And the marks' file only if this run was given something to mark.
  rmSync(MARKS, { force: true });

  const browser = await chromium.launch({ args: ["--no-sandbox"] });
  try {
    for (const scheme of ["light", "dark"]) {
      const context = await browser.newContext({
        colorScheme: scheme,
        viewport: { width: 1600, height: 900 },
      });
      try {
        const page = await context.newPage();
        page.on("console", (msg) => {
          if (msg.type() === "error") consoleErrors.push({ scheme, text: msg.text() });
        });
        const url = `http://${HOST}:${PORT}/${PAGE}${scheme === "dark" ? "?theme=dark" : ""}`;
        await page.goto(url, { waitUntil: "domcontentloaded" });
        await page.waitForSelector(`#state-${STATES[0]}`, { timeout: 10000 });
        const masks = MASK_SELECTORS.map((sel) => page.locator(sel));
        for (const state of STATES) {
          const el = page.locator(`#state-${state}`);
          if ((await el.count()) === 0) {
            missing.add(state);
            continue;
          }
          const path = `${OUT_DIR}/${NAME}-${scheme}-${state}.png`;
          const rects = await places(el, state.endsWith("-current") ? REMOVED : ADDED, found);
          if (rects.length > 0) marks[`${NAME}-${scheme}-${state}.png`] = rects;
          await el.screenshot({ path, mask: masks });
          written.push(path);
          console.error(`  → ${path}`);
        }
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
  if (consoleErrors.length > 0) {
    writeFileSync(`${OUT_DIR}/.console-errors.json`, JSON.stringify(consoleErrors, null, 2));
  }
  // A state asked for and not rendered is a capture that failed, never a silent gap.
  if (missing.size > 0) {
    throw new Error(`no #state-{name} element for: ${[...missing].join(", ")}`);
  }
  // So is a selector that marks nothing: the page would show a change with no mark on it.
  const unmarked = [...ADDED, ...REMOVED].filter((selector) => !found.has(selector));
  if (unmarked.length > 0) {
    throw new Error(`no element in any state for: ${unmarked.join(", ")} (--added is looked for in the states but -current, --removed in the -current ones; an element that another one covers at its centre is not counted)`);
  }
  if (ADDED.length + REMOVED.length > 0) writeFileSync(MARKS, JSON.stringify(marks, null, 2));
  return { written, consoleErrors, marked: Object.keys(marks).length };
}

function report({ written, consoleErrors, marked }) {
  const lines = [`## visual-proof — ${NAME}`, ""];
  lines.push(`Screenshots ${STAGE ? "staged" : "written"} (${written.length}):`);
  for (const path of written) lines.push(`- ${path}`);
  lines.push("");
  if (marked > 0) lines.push(`Marks written for ${marked} of them: ${MARKS}`, "");
  if (consoleErrors.length === 0) {
    lines.push("No console errors detected during capture.");
  } else {
    lines.push(`⚠️  Console errors detected (${consoleErrors.length}) — investigate before merging:`);
    for (const err of consoleErrors) lines.push(`  [${err.scheme}] ${err.text}`);
  }
  console.log(lines.join("\n"));
}

let result;
try {
  await startVite();
  result = await capture();
} catch (error) {
  console.error(`error: ${error.message}`);
  process.exitCode = 1;
} finally {
  cleanUp();
  await stopped();
}

if (result) {
  try {
    if (STAGE && result.written.length > 0) {
      execFileSync("git", ["add", "--", ...result.written], { stdio: ["ignore", "ignore", "inherit"] });
    }
    report(result);
  } catch (error) {
    console.error(`error: git add failed: ${error.message}`);
    process.exitCode = 1;
  }
}

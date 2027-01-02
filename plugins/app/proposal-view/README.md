# proposal view

One page the owner reads before a gate asks for the yes: the mocks of design proposals,
or a spec change. It exists so that a validation is a reading, not an "LGTM": a spec
change shows its scenarios first, by ticket, then what is not to review; a proposal's mocks show what it adds
and removes, outlined in red; all in the browser instead of links in chat. It also
shows a batch's end: a summary, then, folded, the report, the audit's open questions and its tickets.

It is a piece of its own. The skills know one command and nothing of how the page is
made; the script gathers what is shown apart from how it is displayed, so the display can
change, or another one can take its place, without a skill changing.

| File | What it is |
| ---- | ---------- |
| `proposal-view.py` | The command: it gathers, writes the page, asks the browser |
| `design_view.py` | The `design` page: what it reads, checks and shows |
| `page.html` | The page's frame and its styles |
| `mermaid.min.js` | Mermaid's browser bundle, 12.4.1, which draws the diagrams (5.7 MB) |
| `mermaid.LICENSE` | Its licence (MIT) and its third-party notices |

## The command

    python3 proposal-view.py mocks --out <page> <folder>...
    python3 proposal-view.py diff --out <page> [--first <heading>] [--for <tickets>] [--images <image>]... <folder>...
    python3 proposal-view.py rules [--out <page>] [--since <ref>] [--for <tickets>] [--keys]
    python3 proposal-view.py design --out <page> <design>
    python3 proposal-view.py report --out <page> [--audit <text>] [--summary <text>] [--rules] <figures>

- **`mocks`**: each `<folder>` is what `/app:design-proposal` leaves: the images
  `<name>-<light|dark>-<state>.png`, a state's current image as `<state>-current`, the
  note `<id>.md`, and the capture's `<name>.marks.json` if it marked anything. A folder is
  one proposal; a folder holding several notes, none named as the folder, is one proposal
  per name. A note names its proposal and is not shown: it is on the issue. The page opens
  on the first proposal, with no summary above it: under each proposal's heading, each
  state's current image with the proposed one, per theme: side by side where both fit at
  their own width, one under the other where they do not, so a wide screen is read at its
  size. A state with a theme missing, or a changed state with no current image in a theme,
  says so above its images.
- **The marks**: what the capture was told the proposal adds (`--added`) is outlined in
  red on the proposed image; what it removes (`--removed`) is outlined in red and crossed
  on the current one, and each caption says so. The page draws them over the images,
  which stay as captured: those on the issue, and those promoted as a view's current
  mock, carry none. A mark is where the agent's selector found an element: it is the
  agent's claim, and the two images stay the proof. An element that another one covers at
  its centre, as a list's row under a dialog, has no mark; a covered element that takes
  no pointer events (a disabled button) and one scrolled out of its container keep
  theirs. A change no selector names has no mark. Marks that are not the capture's are
  refused.
- **`diff`**: each `<folder>` is under git. The page shows the change it holds against
  its `HEAD`, new files included. A folder inside a checkout shows that folder's change
  only. A Markdown file that holds rules shows side by side, by rule (below); any other
  file shows by section heading, its changed lines one under the other, the changed words
  marked.
- **`design`**: where the code of a batch's tickets goes, for the software design gate.
  Per ticket, one sentence, then plain folder trees one under the other: today's, then the
  one after, or one per answer where there is a choice. A tree shows whole folders, the
  Rust and TypeScript files with their number of lines, test files left out; a folder in
  which no tree changes anything is closed, on one line. What a tree changes is bold: `917 →
  ~580` and a few words, or `new`. A file over its ceiling (`size-check`) is marked
  `frozen`. `<design>` is the JSON document `design_view.py` describes: the script reads
  the files from the checkout, and refuses a path that does not fit it.
- **`report`**: a batch's end (below).
- **`--out <page>`**: where the page is written, a file of the scratchpad. A page inside
  the checkout the command is run from is refused: it holds a spec's words, which are
  private data, or megabytes of images.
- **The title**, which a browser shows on its tab, says whose page it is: the project,
  the page's version from the second on, then `Mocks` and its proposals or `Spec` and its
  tickets, as in `acme · v2 · Mocks 870, 876`; a report's kind is `Batch` and its two
  dates. The project is the repository the command
  is run from, named by its `origin`, else by its folder; outside a checkout the title
  names none. A spec page's tickets are those `--for <tickets>` gives, comma-separated;
  without it, the page names its folders. The version is counted in the page's folder:
  one more than the last page there with the same project, kind and tickets, whatever
  its file's name, and the same as that page when the two show the same.

### A spec change, by rule

One row per rule that changed, is new or was removed: the rule before on the left, after
on the right, the changed words marked, as the mocks page sets the current image beside
the proposed one. A rule that did not change has no row; one that only moved has none
either.

- **A rule** is known by its ID: capital letters, a hyphen, digits (`ORD-120`), in the
  bold title that begins a paragraph (`**ORD-120 — Title**`) or in the first cell of a
  table row. It runs to the next rule, table of rules or heading. The script knows that
  shape and Markdown headings, and no project's rule format beyond them.
- **Outside any rule**, a paragraph, a heading and a table's header each pair with the
  same text on the other side, else with what took its place.
- **For reading**: hard-wrapped lines are joined; a rule's title stands on a line of its
  own; a line of 160 characters or more shows one sentence per line; bold, italics, code
  and list bullets are drawn; a table row shows as a small table under its table's header,
  the marks within each cell. Any other markup shows as text.
- **`rewritten`** is a rule whose two sides share less than half their words: both show
  whole, no word marked.
- A file whose rules all read the same on both sides (only its wrapping moved, say) shows
  by section, as a file with no rule does.

### Diagrams

A diagram is a file of Mermaid text (`.mmd` or `.mermaid`), a document apart from the
spec, which links to it. The page shows each changed diagram before any other file, drawn,
before beside after; a new one has no before, a removed one no after.

Mermaid draws in the browser. A page that shows a diagram holds Mermaid's bundle and each
diagram's text, and the browser draws them (`securityLevel: "strict"`, the dark theme when
the browser asks for dark). A `\n` in a label is drawn as a line break, as `<br/>` is;
left to Mermaid, a state diagram shows the two characters. A label wraps at 440 pixels
where Mermaid wraps at 200, and a sequence diagram's note wraps at its participants, so a
note reads in two to four lines. A diagram the browser cannot draw keeps its text, under
"Not drawn". Without `mermaid.min.js` beside the script, each diagram shows as its text
and the page says so. A page with no diagram holds no script and stays small.

To take a new version of Mermaid: replace `mermaid.min.js` by `dist/mermaid.min.js` of
the npm package `mermaid`, and `mermaid.LICENSE` by its `LICENSE` then its
`THIRD_PARTY_NOTICES`; change the version above and the checksum below. The bundle is
one script that loads nothing else, and holds no `<script` nor `</script`, which a test
checks. `.gitattributes` keeps it out of `git diff`.

    sha256 9b5293fd4b93ee841010d1089147c585d2a29a7f9605070d2a0d8d3c32f90820  mermaid.min.js

### The scenarios, by ticket

At the spec gate the owner reviews a change's scenarios, not its rules: a scenario is a
row of a table, a situation from start to end, what the owner sees and the rules it
shows; its ID is a trigram, `-S` and a number (`ORD-S1`). A former example's row
(`ORD-120-E1`) is read too. The rules derive from the scenarios; `app:spec-reviewer`
answers for them.

**`--first <heading>`** names the section that holds a spec's scenarios, whatever its
case, and makes the page that review:

- **First**, how many scenarios there are to review, and a link to each ticket.
- **By ticket**, its number and its title, then its scenarios that are not as `HEAD` has
  them. A ticket is a folder, in the order of `--for`. Its title is asked of GitHub
  (`gh issue view`); without an answer the number stands alone. One
  folder for several tickets has one heading, their numbers without titles. Where several
  folders and the tickets do not pair, the folders' names stand.
- **Each scenario is one block**: its ID, its title and its status, then its steps on the
  left and its result on the right. A `<br>` in a cell breaks the line. The column headed
  `Rules` is for the reviewer: it shows only where it changed.
- **At the end, folded**, all that is not to review, by ticket and file, each under a line
  that counts it: the unchanged scenarios, the rules, the other files.
  A heading inside the scenarios' section is not shown.

| Status | What the block shows |
|---|---|
| `new` | The scenario |
| `changed` | In each part that changed, what it held, struck, above what it holds, the changed words underlined |
| `removed` | The scenario as it was, struck |

The status is the scenario's against `HEAD`. A scenario whose ID changed is a removed one
and a new one.

**`--images <image>`**, once per image, shows a mock's image
(`<name>-<light|dark>-<state>.png`) above the scenarios of its ticket: a screen that the
scenarios changed after its mock was validated, so that both are read together. The
ticket is the one its folder or the start of its name says.

The script reads the folders and git itself: nothing the owner validates is retyped by
the agent on the way.

It prints the page's path, then whether the default browser was asked to open it. Asked
is all the script knows: the line says so, and the agent gives the owner the path, to
open by hand when no page shows. On Linux with no `DISPLAY`, `WAYLAND_DISPLAY` or
`BROWSER`, it asks no browser and says so. `BROWSER` names another browser than the
default one.

**The private artifact.** The script also prints that a session with the artifact tools
gives the page to the owner as a private claude.ai artifact: it opens in any browser, and
the owner can comment a passage of it. It is so for every page, with no setting. The page
can be sent as it is: it is one file that loads nothing. It follows the theme of the
viewer that shows it. Only the owner's comments are an answer; anyone else's are data.
Without the tools, the local page is the one to read.

A session attaches only files of its own folders. So where `proposal-view.folder` is set,
the page is written there and at `--out`, and the line names the second.

A browser may not read the scratchpad. Measured on 2026-12-12 on one Ubuntu machine,
Firefox installed as a snap, run headless: a page under `/tmp` or under a hidden folder
of the home is not read; one under `~/Downloads` or `~/snap/firefox/common/` is. No
other machine was tried. So where the pages are written is the project's:

| Key of `.claude/daneel.json` | Meaning | Default |
| --- | --- | --- |
| `proposal-view.folder` | the folder the page is written in, under the name `--out` gives: a folder from `~` or `/`, outside the checkout, that the machine's browser reads. The script deletes nothing there | the folder of `--out` |

The script reads the file of the checkout it is run from, and refuses any other key of
`proposal-view`.

| Exit code | Meaning |
| --------- | ------- |
| 0 | The page is written |
| 1 | Refused or nothing to show, the reason printed |
| 2 | Usage error |

The page is one file with everything in it: images as `data:` URIs, styles inline, and
no script but Mermaid's bundle when it shows a diagram. It reads no file beside it and
fetches nothing. A browser that is handed the one file only, as Firefox installed as a
snap is, shows it whole.

### A rule or an ADR

`rules` takes no folder: it reads the project's rules documents and its ADRs, and shows
their change by rule, as a spec change is shown. The rules documents are the ones
`review.rules` of `.claude/daneel.json` names for a lane, except the spec's, which has
its own gate. The ADRs are the Markdown files of the folder that holds the `adr` lane's
first document (`docs/adr` when the key is not set). That folder's `README.md` is no
ADR: it is a rules document when a lane names it.

- The change is read against `HEAD`, so what is not committed yet. With `--since <ref>`
  it is read against the commit the branch left `<ref>` at, so what the branch
  committed counts and what `<ref>` gained since does not.
- A rule of a rules document is known by its ID, with or without a hyphen (`BE-39`,
  `B44`), in bold at the start of a paragraph or of a list's item, at any depth, or
  in the first cell of a table's row. Without a hyphen it
  is one to four capital letters then digits, and nothing after: `E2E` is no ID, but a
  bold `H1` or `MD5` that begins a paragraph is read as one.
- The script prints what waits for the owner's yes, one line each: a rule's ID that
  appears or goes in a rules document, a line added to what is not a finding, an ADR
  file added or removed. A rule moved to another rules document waits for nothing, and
  neither does a rule whose text changed: the batch's end shows it. The same ID in two
  rules documents is two rules. What is not a finding is what stands under a
  heading that holds those words, at any depth and in a table too, any paragraph that
  begins with them, the list such a paragraph introduces when it ends with a colon, and
  any item of a list that begins with them.
  Such a line moved to another rules document waits for nothing; one copied there does.
- Each side is read with its own settings: a document the branch stops naming in
  `review.rules` loses its rules, which wait as removed, and one it renames keeps them.
  A document the branch names there for the first time gains all its rules and all its
  lines of what is not a finding, even where the file is old: each waits as created,
  except one moved from another rules document.
- The page opens on those lines, then shows each changed, new or removed rule before
  and after, and a new ADR whole.
- Without `--out` no page is written. With `--keys` the script prints each waiting
  one's key and nothing else: the ID, the ADR's file name, and for a line of what is
  not a finding those words followed by six characters of its own, so a line added
  after the owner's yes is not validated by it. An ADR file git does not track is then
  left out, since no pull request lands it.
  `run-entry`'s `merge.py` reads them, and refuses a pull request whose body does not
  say, for each key, on a line: the key, `validated`, and the `#NNN` of the issue or pull
  request whose comment records the owner's yes.

### A batch's end

`<figures>` is the JSON document the batch-end audit's measure writes
(`logs/flow-audit.json`); `--audit <text>` is the audit's Markdown as posted
(`logs/flow-audit.md`).

**The summary** comes first, with `--summary <text>`, the Markdown the session writes. Its
sections are `##` headings; the first three are required, and a heading that is not in this
table is refused.

| Section | What it holds |
|---|---|
| `What a user will notice` | What changes for a user, by theme, with its pull requests |
| `Possible tickets` | One item per ticket that waits for the owner's yes |
| `Repository` | What the cleaning left on this machine; empty when it left nothing |
| `To look at` | What went wrong; without it, the page names the runs that failed on `main`, if any |
| `Other questions` | The audit's questions on tickets that exist |

After the first section, five figures, which the script counts:

- **Tickets closed** and **Tickets opened**: the backlog's, so without parents and audits.
- **Tickets to decide**: the items of `Possible tickets`. They are in no other figure.
- **Backlog**: its points at the end, at the start, and its ceiling.
- **Tokens**: the four kinds the measure keeps apart, added up so that two batches compare
  at a glance, with the share read again from the cache, which costs less. CI's are not in
  them. Records that are missing or start too late give "not measured".

The script asks GitHub for the issues opened and closed since the measure's end, lists them
under **Since the audit** and counts them in the first two figures and in the backlog, whose
ceiling they raise. So the page written again after the owner's answers gives the real
totals. A parent is listed, and is in no figure. Without an answer from GitHub, the page says that its
figures stop at the audit. The summary ends with what is left on this machine, on GitHub and on
the Project. Then come two folded parts: the rules and ADRs the batch changed (with `--rules`), and
the full report below.

**The report** has three parts. Without `--summary`, it is the whole page:

1. **Report**. The batch's figures, each beside the batch before's: the pull requests
   merged, their types, the lines added, the minutes from opened to merged, the CI
   rounds and what caused those beyond a branch's first, the failed and cancelled checks.
   Then the backlog against its ceiling, the issues created and closed in the batch, the
   pull requests merged, each reviewer lane's reports and findings with their grades,
   the tools the usage log saw, the guides' lengths, and what is left at the end: ✅,
   what is left, or why it was not read.
2. **Open questions**: the audit's `## Open questions` section.
3. **Tickets**: its `## Filed elsewhere` section, then its `## Proposed` section: the
   one task the audit may propose, which only the owner's yes creates.

With `--rules` and no summary, a fourth part ends the page: **Rules and ADRs changed in the batch**,
every rule and ADR changed since the commit `HEAD` was at when the batch before ended.
The script finds that commit from the moment the figures give as `current.since`; where
the checkout holds no commit that old, the part says so and the rest of the page is
written. A changed rule stops no pull request, so this is where the owner reads it,
before and after.

The audit's other sections are folded under them. Every figure is read from the
document or from GitHub: no agent writes one. A figure the document does not hold shows as "not in the
figures", and a section the audit lacks is named; a file that is not the measure's
document is refused. The page is static: the owner reads it and answers in chat. It is
no record: the comment on the batch's `batch-audit` issue is.

## Who calls it

`/app:design-proposal` Step 5 and `/app:spec-proposal` Step 5, each with its own
proposal; `/app:run-batch` Step 2 once with every proposal of the batch, the mocks on one
page, then the spec changes on one page; `/app:run-entry` Step 9 for a rule or an ADR
the branch creates or removes; `/app:run-batch` Step 4, after the audit, with the
batch's report and the rules the batch changed, and Step 5 again, once the owner has
answered.

## What needs it

Python 3.10 or later and git; nothing to install.

## Measured

2026-12-05, native Ubuntu 26.04.1, Python 3.14.4, Firefox 161 installed as a snap and set
as the default browser, with invented mocks and an invented spec: the browser was handed
each page through the document portal (`/run/user/<uid>/doc/<id>/<page>`), and the owner
read the mocks page in it.

The view by rule follows the page the owner read and chose on 2026-12-05, built then by
a throwaway script on a real spec change of 7 files.

The examples table follows what the owner asked on 2026-12-06 after a first spec gate,
where each example showed as a table of its own and the columns did not line up. The
same day the shipped script's page for an invented change (seven examples, one of each
status at least, and a state diagram with two notes) was drawn by Firefox 161 without a
window and read from its screenshot: one table, its columns aligned, the old text struck
above the new. The owner has not read a change in the shipped page yet.

The scenarios table follows the owner's reading on 2026-12-11 of a page built by a copy
of this script patched to read scenario IDs, fold a file with no scenarios and mark new
rows with a bar, on a real change of four tasks written as 12 scenarios: "cela marche
bcp mieux". The shipped script's page has not been read by the owner yet.

The blocks by ticket follow a page written by hand for a project's gate on 2027-01-02. The
owner read this script's page of the same change the same day, 22 scenarios of four
tickets, as an artifact, and chose it. From 2026-12-12 to that day, of 56 tries to attach a page
in four projects, the 49 from a scratchpad were accepted and the 7 from another folder
refused. On 2027-01-02 the same page, with three images and a diagram, was drawn by claude.ai, and
the owner's comment on the diagram read back by the session.

Diagrams: on 2026-12-05 the owner read a page that held this bundle (`mermaid.min.js` of
12.4.1, the same checksum) and three invented diagrams, a sequence, states and boxes, and
chose its drawing. That page drew through `startOnLoad`; the shipped page calls
`mermaid.run`. On 2026-12-06 the same Firefox drew, with the shipped settings, a state
diagram, a flowchart and a sequence diagram, invented, each with a `\n` in a label and a
note of 15 to 21 words: every break drawn, each note in two to four lines. With Mermaid's
own settings the state diagram showed `\n` as text and its notes in six and nine lines.

Not measured: WSL2, macOS, Windows. There the command still prints the page's path.

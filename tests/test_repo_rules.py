"""The rules of `CLAUDE.md` a machine can check, on what a pull request changes and on every
doc. Against BASE_SHA in CI, else against origin/main; with neither, the change rules skip."""

import fnmatch
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INLINE_CODE = re.compile(r"`([^`\n]+)`")
COMMAND = re.compile(r"(git|gh|python3|bash|just|npx|npm|claude) ")
CHAINED = re.compile(r" (&&|\|\|) |; |\$\(")
SKILLS = sorted(path.relative_to(ROOT).as_posix() for path in ROOT.glob("plugins/*/skills/*/SKILL.md"))
OWNER_RUNS = "the owner runs"


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def base_commit() -> str | None:
    if os.environ.get("BASE_SHA"):
        return os.environ["BASE_SHA"]
    found = git("merge-base", "origin/main", "HEAD")
    return found.stdout.strip() if found.returncode == 0 else None


def version(ref: str, plugin: str) -> str | None:
    shown = git("show", f"{ref}:plugins/{plugin}/.claude-plugin/plugin.json")
    return json.loads(shown.stdout)["version"] if shown.returncode == 0 else None


def changed_plugins(changed: list[str]) -> set[str]:
    return {path.split("/")[1] for path in changed if path.startswith("plugins/")}


def key(number: str) -> tuple[int, ...]:
    return tuple(int(part) for part in number.split("."))


UNRELEASED = "## Unreleased"


def release_fault(plugin: str, before: str | None, now: str, changed: list[str], changelog: str) -> str | None:
    """What a change to a plugin gets wrong about its changelog and its version; None when
    nothing. A version is a coherent set of changes or a batch, released when the owner
    says so: a change adds its line under `## Unreleased`, the changelog's first section,
    and leaves `version` alone; the PR that releases raises `version` (`before` to `now`)
    and names that section `## <plugin> <version> — <date>`. A plugin `before` did not have
    owes its changelog only."""
    if f"plugins/{plugin}/CHANGELOG.md" not in changed:
        return f"plugins/{plugin}/CHANGELOG.md: add the change's line, saying what a project must do"
    if before is None:
        return None
    sections = re.findall(r"^## .*$", changelog, re.MULTILINE)
    first = sections[0] if sections else ""
    if key(now) < key(before):
        return f"plugins/{plugin}: its version went down, {before} to {now}"
    if now == before:
        if first != UNRELEASED:
            return f"plugins/{plugin}/CHANGELOG.md: the line goes under `{UNRELEASED}`, its first section; `version` moves at a release only"
        return None
    if UNRELEASED in sections:
        return f"plugins/{plugin}: `version` moved to {now} and `{UNRELEASED}` is still there: a release names the section"
    if not re.fullmatch(rf"## {re.escape(plugin)} {re.escape(now)} — \d{{4}}-\d{{2}}-\d{{2}}", first):
        return f"plugins/{plugin}/CHANGELOG.md: its first section is not `## {plugin} {now} — <date>`"
    return None


def agent_docs() -> list[Path]:
    return [
        path
        for path in (ROOT / "plugins").rglob("*.md")
        if path.name not in ("README.md", "CHANGELOG.md") and not path.is_symlink()
        and "evals" not in path.relative_to(ROOT).parts
    ]


def commands(text: str) -> list[tuple[int, str]]:
    """(line, code) for what a doc gives as a command: inline code or a fenced line starting with
    an executable. A rule that names `&&` or `$(...)` is not one."""
    found, fenced = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        for code in [line.strip()] if fenced else INLINE_CODE.findall(line):
            if COMMAND.match(code):
                found.append((number, code))
    return found


class EveryPluginChange(unittest.TestCase):
    def setUp(self):
        self.base = base_commit()
        if self.base is None:
            self.skipTest("no base to compare with")
        listed = git("diff", "--name-only", f"{self.base}...HEAD")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.changed = listed.stdout.split()

    def test_it_adds_its_line_and_leaves_the_version_to_a_release(self):
        for plugin in changed_plugins(self.changed):
            changelog = (ROOT / "plugins" / plugin / "CHANGELOG.md").read_text(encoding="utf-8")
            with self.subTest(plugin):
                self.assertIsNone(release_fault(
                    plugin, version(self.base, plugin), version("HEAD", plugin), self.changed, changelog))


class TheReleaseRule(unittest.TestCase):
    """`release_fault`: a version is a set of changes the owner releases, never one PR."""

    CHANGED = ["plugins/app/loop.md", "plugins/app/CHANGELOG.md"]
    WAITING = "# Changelog — app\n\n## Unreleased\n\n- A new line.\n\n## app 0.14.0 — 2026-11-22\n\n- An old one.\n"
    RELEASED = "# Changelog — app\n\n## app 0.15.0 — 2026-11-30\n\n- A new line.\n\n## app 0.14.0 — 2026-11-22\n\n- An old one.\n"

    def fault(self, before, now, changelog, changed=None):
        return release_fault("app", before, now, self.CHANGED if changed is None else changed, changelog)

    def test_a_change_under_unreleased_with_the_version_left_alone_is_right(self):
        self.assertIsNone(self.fault("0.14.0", "0.14.0", self.WAITING))

    def test_a_release_names_its_section_and_raises_the_version(self):
        self.assertIsNone(self.fault("0.14.0", "0.15.0", self.RELEASED))

    def test_a_change_with_no_changelog_line_is_refused(self):
        self.assertIn("CHANGELOG.md", self.fault("0.14.0", "0.14.0", self.WAITING, ["plugins/app/loop.md"]))

    def test_a_change_whose_line_is_not_under_unreleased_is_refused(self):
        tagged = self.RELEASED.replace("0.15.0 — 2026-11-30", "0.14.1 — 2026-11-30")
        self.assertIn("## Unreleased", self.fault("0.14.0", "0.14.0", tagged))
        # `## Unreleased` under a version already named is not the section being prepared.
        below = self.RELEASED + "\n## Unreleased\n\n- A stray line.\n"
        self.assertIn("## Unreleased", self.fault("0.15.0", "0.15.0", below))

    def test_a_version_that_moves_while_unreleased_stays_is_refused(self):
        self.assertIn("names the section", self.fault("0.14.0", "0.15.0", self.WAITING))

    def test_a_release_whose_section_is_missing_or_undated_is_refused(self):
        self.assertIn("## app 0.15.0", self.fault("0.14.0", "0.15.0", self.RELEASED.replace("0.15.0 — 2026-11-30", "0.15.0")))
        self.assertIn("## app 0.16.0", self.fault("0.14.0", "0.16.0", self.RELEASED))

    def test_a_version_never_goes_down(self):
        self.assertIn("went down", self.fault("0.14.0", "0.13.9", self.WAITING))

    def test_a_new_plugin_owes_only_its_changelog(self):
        self.assertIsNone(self.fault(None, "0.1.0", "# Changelog — app\n\n## app 0.1.0 — 2026-11-30\n\n- The first.\n"))
        self.assertIn("CHANGELOG.md", self.fault(None, "0.1.0", "", ["plugins/app/loop.md"]))


class EveryDoc(unittest.TestCase):
    def test_no_command_chains_another(self):
        chained = [
            f"{doc.relative_to(ROOT)}:{number}: {code}"
            for doc in agent_docs()
            for number, code in commands(doc.read_text(encoding="utf-8"))
            if CHAINED.search(code)
        ]
        self.assertEqual(chained, [], "one command per shell call")

    def test_it_sees_a_chained_command_in_code_and_not_in_prose(self):
        doc = "Run `git pull && git push`, never `$(...)` alone.\n```bash\ngh pr view; gh pr merge\n```\n"
        found = [code for _, code in commands(doc) if CHAINED.search(code)]
        self.assertEqual(found, ["git pull && git push", "gh pr view; gh pr merge"])


def the_owner_s(text: str) -> set[str]:
    """The commands a doc gives the owner to run: those its sentence introduces by "the
    owner runs". The agent does not run them, so no `allowed-tools` covers them."""
    found = set()
    for code in INLINE_CODE.finditer(text):
        before = INLINE_CODE.sub(lambda span: " " * len(span.group(0)), text[: code.start()])
        sentence = re.split(r"[.!?]\s|\n\s*\n", before)[-1]
        if OWNER_RUNS in " ".join(sentence.split()):
            found.add(code.group(1))
    return found


def allowed(skill: str) -> list[str] | None:
    """The patterns of a skill's `allowed-tools`, None when it allows every Bash command."""
    front = skill.split("---")[1]
    if re.search(r"^allowed-tools:.*\bBash\b(?!\()", front, re.MULTILINE):
        return None
    return re.findall(r"Bash\((.*)\)", front)


def covered(code: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(code, p) or fnmatch.fnmatchcase(f"{code} ", p) for p in patterns)


class EverySkillWithItsAllowedTools(unittest.TestCase):
    def test_its_allowed_tools_cover_what_it_tells_the_agent_to_run(self):
        missing = []
        for name in SKILLS:
            skill = (ROOT / name).read_text(encoding="utf-8")
            patterns = allowed(skill)
            if patterns is None:
                continue
            owner_s = the_owner_s(skill)
            for number, code in commands(skill):
                if code in owner_s:
                    continue
                if code.startswith("just "):
                    if "allow list" not in skill:
                        missing.append(f"{name}:{number}: {code}: say the project's allow list covers it")
                elif not covered(code, patterns):
                    missing.append(f"{name}:{number}: {code}")
        self.assertEqual(missing, [], "a command its allowed-tools lacks asks for permission")

    def test_the_skills_that_launch_a_reviewer_allow_the_scripts_its_doc_names(self):
        """A reviewer runs in the session of the skill that launched it: `run-entry` for
        every lane, `spec-proposal` for `app:spec-reviewer` at the gate. `review-path.sh`
        is the CI report's, where `review-tools.sh` grants it."""
        launched = {"plugins/app/skills/run-entry/SKILL.md": sorted((ROOT / "plugins/app/agents").glob("*.md")),
                    "plugins/app/skills/spec-proposal/SKILL.md": [ROOT / "plugins/app/agents/spec-reviewer.md"]}
        missing = []
        for name, docs in launched.items():
            patterns = allowed((ROOT / name).read_text(encoding="utf-8"))
            self.assertTrue(docs)
            for doc in docs:
                for number, code in commands(doc.read_text(encoding="utf-8")):
                    if "${CLAUDE_PLUGIN_ROOT}/scripts/" in code and "review-path.sh" not in code and not covered(code, patterns):
                        missing.append(f"{name}: {doc.name}:{number}: {code}")
        self.assertEqual(missing, [], "a script a reviewer runs and the launching skill's allowed-tools lacks")

    def test_it_reads_an_issue_by_the_script_alone(self):
        """`gh issue view` gives every comment, whoever wrote it; `issue.py` gives those of
        the accounts tied to the repository."""
        reads = [name for name in SKILLS if "/scripts/issue.py" in (ROOT / name).read_text(encoding="utf-8")]
        self.assertEqual([name.split("/")[3] for name in reads],
                         ["design-proposal", "run-entry", "software-design", "spec-proposal", "flow-audit", "plan-batch"])
        for doc in agent_docs():
            with self.subTest(doc.name):
                self.assertNotIn("gh issue view", doc.read_text(encoding="utf-8"))

    def test_the_skills_that_run_or_judge_a_batch_check_the_version_first(self):
        """`flow`'s skills see the `flow` the session loaded, `app`'s the `app`."""
        for name in ("flow/skills/plan-batch", "flow/skills/flow-audit", "app/skills/run-batch", "app/skills/run-entry"):
            with self.subTest(name):
                text = (ROOT / "plugins" / name / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2]
                first = next(code for _, code in commands(text) if "/scripts/" in code)
                self.assertEqual(first, "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pin-check.py")

    def test_every_skill_the_plugins_ship_is_held(self):
        self.assertGreaterEqual(len(SKILLS), 11)
        for plugin in ("app", "flow"):
            self.assertTrue([name for name in SKILLS if name.startswith(f"plugins/{plugin}/")], plugin)

    def test_a_command_the_owner_runs_is_told_from_one_the_agent_runs(self):
        doc = ("Run `gh pr list`. The file is written; the owner runs\n`gh api x --method POST` (none yet) or\n"
               "`gh api x --method PUT`. Then `gh pr view`.\n\nNext, `gh pr create`.\n")
        self.assertEqual(the_owner_s(doc), {"gh api x --method POST", "gh api x --method PUT"})

    def test_a_pattern_covers_what_it_should_and_no_more(self):
        patterns = ["gh issue edit *", "git push -u origin HEAD"]
        self.assertTrue(covered("gh issue edit", patterns))
        self.assertTrue(covered("gh issue edit 3 --add-label x", patterns))
        self.assertTrue(covered("git push -u origin HEAD", patterns))
        self.assertFalse(covered("git push -u origin main", patterns))
        self.assertFalse(covered("gh issue close 3", patterns))

    def test_it_reads_both_forms_of_allowed_tools(self):
        self.assertIsNone(allowed("---\nallowed-tools: Read, Bash\n---\n"))
        self.assertEqual(allowed("---\nallowed-tools:\n  - Bash(git status)\n---\n"), ["git status"])
        self.assertEqual(allowed("---\nname: x\n---\n"), [])


class InitAndTheProjectsWorkflows(unittest.TestCase):
    """`/flow:init` reads a Project's built-in workflows with a query it ships."""

    SKILL = ROOT / "plugins/flow/skills/init/SKILL.md"
    QUERY = ROOT / "plugins/flow/skills/init/workflows.graphql"

    def test_its_command_passes_each_variable_the_query_declares(self):
        skill = self.SKILL.read_text(encoding="utf-8")
        command = next(code for _, code in commands(skill) if code.startswith("gh api graphql"))
        self.assertIn("-F query=@${CLAUDE_SKILL_DIR}/workflows.graphql", command)
        declared = re.findall(r"\$(\w+):", self.QUERY.read_text(encoding="utf-8"))
        self.assertEqual(declared, ["owner", "number"])
        for name in declared:
            self.assertIn(f"-F {name}=<{name}>", command)

    def test_the_query_reads_what_the_report_gives(self):
        """Each workflow's name and whether it is on, and the Project's link, for a user's
        Project as for an organization's."""
        query = " ".join(self.QUERY.read_text(encoding="utf-8").split())
        self.assertIn("repositoryOwner(login: $owner) { ... on ProjectV2Owner { projectV2(number: $number) {", query)
        self.assertIn("url workflows(first: 20) { nodes { name enabled } }", query)
        self.assertIn("`<url>/workflows`", self.SKILL.read_text(encoding="utf-8"))


class EveryFile(unittest.TestCase):
    def test_a_project_s_doc_is_named_only_as_a_default(self):
        """A plugin piece reads a project's rules from the docs the project names; a path
        under `docs/` in an agent doc is only ever the default for when the project says
        nothing, or the example value of a `daneel.json` key, so the paragraph that names
        it says `default` or names `daneel.json`."""
        bare = []
        for doc in agent_docs():
            for paragraph in doc.read_text(encoding="utf-8").split("\n\n"):
                if re.search(r"`[^`\n]*docs/", paragraph) and "default" not in paragraph \
                        and "daneel.json" not in paragraph:
                    bare.append(f"{doc.relative_to(ROOT)}: {paragraph.strip()[:80]}")
        self.assertEqual(bare, [])

    def test_an_action_is_called_by_its_full_commit_its_tag_in_a_comment(self):
        """A tag can be moved to another commit; `review.yml` judges every change, with write access."""
        files = [*ROOT.glob(".github/workflows/*.yml"), *ROOT.glob("plugins/*/actions/*/action.yml")]
        called = [(file.name, line.strip()) for file in files for line in file.read_text(encoding="utf-8").splitlines()
                  if re.match(r"\s*(?:- )?uses:", line)]
        self.assertGreaterEqual(len(called), 7)
        self.assertEqual([call for call in called if not re.search(r"@[0-9a-f]{40} # v\d", call[1])], [])

    def test_it_names_no_project(self):
        """The names are the repository variable PROJECT_NAMES (comma-separated), since listing
        them here would break the rule."""
        names = [name.strip() for name in os.environ.get("PROJECT_NAMES", "").split(",") if name.strip()]
        if not names:
            self.skipTest("PROJECT_NAMES is not set")
        pattern = re.compile("|".join(re.escape(name) for name in names), re.IGNORECASE)
        found = []
        for path in git("ls-files").stdout.split():
            file = ROOT / path
            if file.is_symlink() or not file.is_file():
                continue
            try:
                text = file.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if pattern.search(text):
                found.append(path)
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()

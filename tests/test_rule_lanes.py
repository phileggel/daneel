"""Every common rule (`plugins/app/rules/`) has a reviewer: the lanes' prompts name the rules
they judge by ID, so a rule added, removed or renumbered without its lane fails here."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "plugins" / "app" / "rules"
AGENTS = ROOT / "plugins" / "app" / "agents"
LANES = ("reviewer-arch", "reviewer-backend", "reviewer-frontend", "reviewer-e2e")
ID = re.compile(r"\b([A-Z]{2})-(\d+)(?: to [A-Z]{2}-(\d+))?")
SHARED = "TE"  # the test rules: each lane judges them on its own files


def base_ids() -> set[str]:
    found = re.findall(r"^- \*\*([A-Z]{2}-\d+)\*\*", "\n".join(
        doc.read_text(encoding="utf-8") for doc in sorted(RULES.glob("*.md"))), re.M)
    assert len(found) == len(set(found)), "a rule ID is used twice in the base"
    return set(found)


def ids(text: str) -> set[str]:
    """`BE-21 to BE-24` is four rules."""
    found = set()
    for prefix, first, last in ID.findall(text):
        found.update(f"{prefix}-{number}" for number in range(int(first), int(last or first) + 1))
    return found


def entry(lane: str, name: str) -> str:
    """The text of one `- **<name>** — …` entry of the lane, up to the next `**` label."""
    text = (AGENTS / f"{lane}.md").read_text(encoding="utf-8")
    found = re.search(rf"\*\*{re.escape(name)}\*\* — (.*?)(?= \*\*|\n)", text)
    return found[1] if found else ""


class RuleLanes(unittest.TestCase):
    def test_every_rule_has_a_lane_and_one_only(self):
        owners: dict[str, list[str]] = {}
        for lane in LANES:
            for rule in ids(entry(lane, "Its rules")):
                owners.setdefault(rule, []).append(lane)
        elsewhere = ids(entry("reviewer-backend", "Not here")) - set(owners)
        self.assertEqual(sorted(base_ids() - set(owners) - elsewhere), [], "a rule no lane judges")
        self.assertEqual(sorted((set(owners) | elsewhere) - base_ids()), [], "a lane names a rule the base lacks")
        twice = {rule: lanes for rule, lanes in owners.items() if len(lanes) > 1 and not rule.startswith(SHARED)}
        self.assertEqual(twice, {}, "two lanes would report the same rule")

    def test_a_lane_gives_a_severity_only_to_its_own_rules(self):
        for lane in LANES:
            with self.subTest(lane=lane):
                marked = ids(entry(lane, "Red")) | ids(entry(lane, "Blue"))
                self.assertTrue(marked, "the lane names no red rule")
                self.assertEqual(sorted(marked - ids(entry(lane, "Its rules"))), [])

    def test_a_lane_reads_the_docs_of_its_rules(self):
        docs = {"BE": "backend.md", "FE": "frontend.md", "TE": "tests.md", "EE": "e2e.md"}
        for lane in LANES:
            with self.subTest(lane=lane):
                read = entry(lane, "Rules")
                for prefix in {rule.split("-")[0] for rule in ids(entry(lane, "Its rules"))}:
                    self.assertIn(f"${{CLAUDE_PLUGIN_ROOT}}/rules/{docs[prefix]}", read)


if __name__ == "__main__":
    unittest.main()

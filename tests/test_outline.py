"""Tests for app's outline.py — a folder's files with their sizes, a file's items with
their lengths — run with `python3 -m unittest discover -s tests`. Each test works in a
temporary git checkout of an invented project."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/app/scripts/outline.py"
ORDER = "src-tauri/src/context/order"

SERVICE = """use crate::shared::Clock;

pub struct OrderService {
    clock: Clock,
}

impl OrderService {
    pub fn new(clock: Clock) -> Self {
        Self { clock }
    }

    /// Places an order.
    pub(crate) async fn place_order(&self, id: u32) -> u32 {
        // fn not_an_item() {}
        id
    }

    fn cancel_order(&self) {}
}

pub(crate) enum Step {
    First,
}

fn helper<T: Into<u32>>(value: T) -> u32
where
    T: Copy,
{
    value.into()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_test() {
        assert_eq!(helper(1u32), 1);
    }
}

pub const LIMIT: u32 = 3;
"""

LIST = """import { useCallback } from "react";

type Props = { id: string };

export function OrderList({ id }: Props) {
  const reload = useCallback(() => {
    console.log(id);
  }, [id]);
  const onClick = async () => {
    reload();
  };
  function label() {
    return id;
  }
  return <button onClick={onClick}>{label()}</button>;
}

export const useOrders = () => {
  return [];
};

export default class Legacy {
  render() {
    return null;
  }
}
"""


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def of(count: int) -> str:
    """A file of that many lines."""
    return "".join(f"// line {number}\n" for number in range(1, count + 1))


class Outline(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.write(f"{ORDER}/application/service.rs", SERVICE)
        self.write(f"{ORDER}/application/service_tests.rs", of(40))
        self.write(f"{ORDER}/domain/order.rs", of(700) + "#[cfg(test)]\nmod tests {\n" + of(50) + "}\n")
        self.write(f"{ORDER}/README.md", "not a source file\n")
        self.write("src/features/order/order_list/OrderList.tsx", LIST)
        self.write("src/features/order/order_list/OrderList.test.tsx", of(30))
        self.write("src/bindings.ts", of(900))
        self.write("scripts/tool.ts", of(5))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "start")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def run_script(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo, capture_output=True, text=True)

    def printed(self, *args, cwd=None):
        result = self.run_script(*args, cwd=cwd)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        return result.stdout.splitlines()

    def stops(self, *args, cwd=None):
        result = self.run_script(*args, cwd=cwd)
        self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
        return result.stderr

    # ---------------------------------------------------------------- a folder

    def test_a_folder_lists_its_source_files_the_longest_first(self):
        self.assertEqual(self.printed(ORDER), [
            f"{ORDER}: 3 files, 835 lines, 1 over their ceiling",
            "    753    700  600 over  domain/order.rs",
            "     42     33  600       application/service.rs",
            "     40      0  test      application/service_tests.rs",
        ])

    def test_a_generated_file_and_a_file_elsewhere_have_no_ceiling(self):
        self.assertEqual(self.printed("src/bindings.ts", "scripts")[0], "src/bindings.ts: 900 lines, 900 outside tests, no ceiling")
        self.assertEqual(self.printed("scripts"), ["scripts: 1 files, 5 lines, 0 over their ceiling", "      5      5  -         tool.ts"])

    def test_the_frontend_has_its_own_ceiling(self):
        self.write("src/features/order/order_list/presenter.ts", of(301))
        self.assertEqual(self.printed("src/features/order"), [
            "src/features/order: 3 files, 357 lines, 1 over their ceiling",
            "    301    301  300 over  order_list/presenter.ts",
            "     30      0  test      order_list/OrderList.test.tsx",
            "     26     26  300       order_list/OrderList.tsx",
        ])

    def test_a_file_git_would_track_counts_and_an_ignored_one_does_not(self):
        self.write(".gitignore", "generated/\n")
        self.write(f"{ORDER}/generated/schema.rs", of(10))
        self.write(f"{ORDER}/api.rs", of(3))
        self.assertEqual(self.printed(ORDER)[0], f"{ORDER}: 4 files, 838 lines, 1 over their ceiling")

    def test_a_path_is_read_from_the_working_directory(self):
        inside = self.repo / ORDER
        self.assertEqual(self.printed("application", cwd=inside)[0], f"{ORDER}/application: 2 files, 82 lines, 0 over their ceiling")
        self.assertEqual(self.printed(".", cwd=inside)[0], f"{ORDER}: 3 files, 835 lines, 1 over their ceiling")

    def test_the_whole_checkout_is_a_folder(self):
        self.assertEqual(self.printed(".")[0], ".: 7 files, 1796 lines, 1 over their ceiling")

    # ------------------------------------------------------------------ a file

    def test_a_rust_file_lists_its_items_and_their_functions_outside_tests(self):
        self.assertEqual(self.printed(f"{ORDER}/application/service.rs"), [
            f"{ORDER}/application/service.rs: 42 lines, 33 outside tests, ceiling 600",
            "      3      4  struct OrderService",
            "      7     14  impl OrderService",
            "      8      5      fn new",
            "     13      5      async fn place_order",
            "     18      3      fn cancel_order",
            "     21      4  enum Step",
            "     25      9  fn helper<T: Into<u32>>",
        ])

    def test_a_file_over_its_ceiling_says_so(self):
        self.assertEqual(self.printed(f"{ORDER}/domain/order.rs"), [f"{ORDER}/domain/order.rs: 753 lines, 700 outside tests, ceiling 600, over it"])

    def test_a_test_file_has_nothing_outside_tests(self):
        self.assertEqual(self.printed(f"{ORDER}/application/service_tests.rs"), [f"{ORDER}/application/service_tests.rs: 40 lines, 0 outside tests, no ceiling"])

    def test_a_typescript_file_lists_its_declarations_and_their_inner_functions(self):
        self.assertEqual(self.printed("src/features/order/order_list/OrderList.tsx"), [
            "src/features/order/order_list/OrderList.tsx: 26 lines, 26 outside tests, ceiling 300",
            "      3      2  type Props",
            "      5     13  function OrderList",
            "      6      3      const reload",
            "      9      3      const onClick",
            "     12      6      function label",
            "     18      4  const useOrders",
            "     22      5  class Legacy",
        ])

    def test_several_paths_are_printed_in_the_order_given(self):
        out = self.printed(f"{ORDER}/domain/order.rs", "scripts")
        self.assertEqual([line.split(":")[0] for line in out if not line.startswith(" ")], [f"{ORDER}/domain/order.rs", "scripts"])

    # ------------------------------------------------------------ the settings

    def test_the_ceilings_are_the_working_tree_s_settings(self):
        self.write(".claude/daneel.json", json.dumps({"size-check": {"rust": 30, "generated": []}, "review": {"lanes": {}}}))
        self.assertEqual(self.printed(f"{ORDER}/application")[1], "     42     33  30 over   service.rs")
        self.assertEqual(self.printed("src/bindings.ts"), ["src/bindings.ts: 900 lines, 900 outside tests, ceiling 300, over it"])

    def test_an_exempt_file_has_no_ceiling_and_says_why(self):
        why = "the command registry: one line per command, no logic"
        self.write(".claude/daneel.json", json.dumps({"size-check": {"exempt": {f"{ORDER}/domain/order.rs": why}}}))
        self.assertEqual(self.printed(ORDER)[:2], [
            f"{ORDER}: 3 files, 835 lines, 0 over their ceiling",
            "    753    700  exempt    domain/order.rs",
        ])
        self.assertEqual(self.printed(f"{ORDER}/domain/order.rs"),
                         [f"{ORDER}/domain/order.rs: 753 lines, 700 outside tests, no ceiling, exempt: {why}"])

    def test_a_setting_it_does_not_know_stops_it(self):
        self.write(".claude/daneel.json", json.dumps({"size-check": {"rust": 600, "python": 100}}))
        self.assertEqual(self.stops(ORDER), "outline: unknown settings under size-check in .claude/daneel.json: python\n")
        self.write(".claude/daneel.json", json.dumps({"size-check": {"rust": "many"}}))
        self.assertEqual(self.stops(ORDER), "outline: size-check.rust in .claude/daneel.json is not a number of lines\n")
        self.write(".claude/daneel.json", "{")
        self.assertIn("outline: .claude/daneel.json is not a JSON object", self.stops(ORDER))

    # ------------------------------------------------------- what it cannot read

    def test_a_path_that_is_not_there_stops_it(self):
        self.assertEqual(self.stops(f"{ORDER}/api.rs"), f"outline: {ORDER}/api.rs is not there\n")

    def test_a_path_outside_the_checkout_stops_it(self):
        self.assertEqual(self.stops(".."), "outline: .. is outside the checkout\n")

    def test_a_file_of_another_kind_stops_it(self):
        self.assertEqual(self.stops(f"{ORDER}/README.md"), f"outline: {ORDER}/README.md is neither a folder nor a Rust or TypeScript file\n")

    def test_no_path_is_a_usage_error(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage: outline.py", result.stderr)

    def test_outside_a_checkout_it_stops(self):
        with tempfile.TemporaryDirectory() as bare:
            self.assertEqual(self.stops(".", cwd=bare), "outline: not in a git checkout\n")

    def test_it_writes_nothing(self):
        before = git(self.repo, "status", "--porcelain")
        self.printed(".", f"{ORDER}/application/service.rs")
        self.assertEqual(git(self.repo, "status", "--porcelain"), before)


if __name__ == "__main__":
    unittest.main()

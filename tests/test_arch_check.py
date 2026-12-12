"""Tests for app's arch-check.py — the common rules a script decides — for checks.py, which
runs every check, and for the action that runs it. Run with `python3 -m unittest
discover -s tests`. Each test works in a temporary git checkout of an invented project;
the action's step is read as text and run with bash, and no test runs a workflow."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "plugins/app"
SCRIPT = APP / "scripts/arch-check.py"
CHECKS = APP / "scripts/checks.py"
ACTION = APP / "actions/checks/action.yml"

SERVICE = "src-tauri/src/context/order/application/service.rs"
API = "src-tauri/src/context/order/api.rs"
LIST = "src/features/order/order_list/OrderList.tsx"
HOOK = "src/features/order/order_list/useOrderList.ts"
CLEAN_LIST = """import { Button } from "@/ui/components/Button";
import { useOrderList } from "./useOrderList";

export function OrderList() {
  const { orders, remove } = useOrderList();
  return (
    <form id="order-list-form">
      {orders.map((order) => (
        <Button key={order.id} id={`order-list-delete-${order.id}`} onClick={() => remove(order.id)}>
          {t("order.order_list.delete")}
        </Button>
      ))}
    </form>
  );
}
"""


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


class ArchCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.write("README.md", "an invented project\n")
        self.write(SERVICE, "use crate::context::order::domain::Order;\n\npub struct OrderService;\n")
        self.write(API, "pub async fn cancel_order(id: String) -> Result<Order, OrderError> {\n    todo!()\n}\n")
        self.write(LIST, CLEAN_LIST)
        self.write(HOOK, 'import { listOrders } from "../gateway";\n\nexport function useOrderList() {}\n')
        self.write("src/features/order/gateway.ts", 'import { commands } from "@/bindings";\n\nexport const listOrders = () => commands.listOrders();\n')
        self.commit("start")
        git(self.repo, "checkout", "-q", "-b", "feat/1-orders")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def on_main(self, path, text):
        """The file as `main` has it, the branch started again from there."""
        git(self.repo, "checkout", "-q", "main")
        self.write(path, text)
        self.commit(f"main: {path}")
        git(self.repo, "checkout", "-q", "-B", "feat/1-orders", "main")

    def settings(self, **own):
        self.on_main(".claude/daneel.json", json.dumps({"arch-check": own}))

    def run_script(self, *args, script=SCRIPT):
        return subprocess.run([sys.executable, str(script), *args], cwd=self.repo, capture_output=True, text=True)

    def assert_passes(self):
        result = self.run_script()
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        return result.stdout

    def assert_fails(self, *lines):
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[:-1], list(lines))
        return result.stdout

    # ------------------------------------------------------------ the ratchet

    def test_a_project_that_follows_the_rules_passes(self):
        self.assertEqual(self.assert_passes(), "arch-check: no failure. 5 files read, 0 places kept from the base and none added.\n")

    def test_a_place_the_base_has_is_kept_and_one_it_does_not_have_fails(self):
        self.on_main(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n')
        self.assertIn("1 places kept from the base and none added", self.assert_passes())
        self.write(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\nimport { Row } from "@/features/invoice/shared/types";\n')
        out = self.assert_fails(
            f"{HOOK}:2: the feature `order` imports `@/features/invoice/shared/types`: move the piece to `ui/` or `infra/`, "
            "or re-cut the features (FE-3)",
            f"{HOOK}: FE-3 is broken 2 times here, 1 on the base: never more than on the base")
        self.assertTrue(out.endswith("arch-check: 1 places the base does not have, in 5 files read.\n"))

    def test_a_place_that_only_moved_down_the_file_is_not_a_new_one(self):
        self.on_main(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n')
        self.write(HOOK, '// a comment\n\nimport { format } from "@/features/invoice/shared/presenter";\n')
        self.commit("move down")
        self.assert_passes()

    def test_a_file_may_trade_no_place_for_another_without_shrinking(self):
        """One place fixed and another added is as many as on the base: it passes."""
        self.on_main(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n')
        self.write(HOOK, 'import { Row } from "@/features/invoice/shared/types";\n')
        self.assert_passes()

    def test_a_new_file_keeps_nothing(self):
        self.write("src/features/order/order_form/useOrderForm.ts", 'import { commands } from "@/bindings";\n\nconst save = () => commands.saveOrder();\n')
        self.assert_fails(
            "src/features/order/order_form/useOrderForm.ts:3: `commands.` outside a `gateway.ts` or a `store.ts`: "
            "call the feature's gateway (FE-6)")

    def test_a_renamed_file_is_compared_with_its_old_path(self):
        self.on_main(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n\nexport function useOrderList() {\n  return [];\n}\n')
        git(self.repo, "mv", HOOK, "src/features/order/order_list/useOrders.ts")
        self.commit("rename")
        self.assert_passes()

    def test_work_not_committed_yet_counts(self):
        self.write(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n')
        self.assertEqual(self.run_script().returncode, 1)

    def test_it_writes_nothing(self):
        self.write(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n')
        self.commit("break")
        before = git(self.repo, "status", "--porcelain=v2", "--branch")
        self.run_script()
        self.assertEqual(git(self.repo, "status", "--porcelain=v2", "--branch"), before)

    # ------------------------------------------------------------- the rules

    def test_be_2_a_context_names_no_other_context_and_no_use_case(self):
        self.write(SERVICE, "use crate::context::order::domain::Order;\n"
                            "use crate::context::stock::StockService;\n"
                            "use crate::use_cases::ship_order::ShipOrder;\n"
                            "// use crate::context::billing::Invoice;\n"
                            "#[cfg(test)]\nmod tests {\n    use crate::context::stock::fake;\n}\n"
                            "#[cfg(test)]\nfn stock_for_tests() -> u32 {\n    crate::context::stock::fake::count()\n}\n"
                            "#[cfg(test)]\nuse crate::context::stock::{\n    fake,\n};\n"
                            "#[cfg(test)]\n#[path = \"service_tests.rs\"]\nmod more_tests;\n"
                            "use crate::context::billing::Invoice;\n")
        self.write("src-tauri/src/context/order/application/service_tests.rs", "use crate::context::stock::fake;\n")
        self.write("src-tauri/src/use_cases/ship_order/orchestrator.rs", "use crate::context::order::OrderService;\nuse crate::context::stock::StockService;\n")
        self.assert_fails(
            f"{SERVICE}:2: the context `order` names the context `stock`: a use case coordinates them (BE-2)",
            f"{SERVICE}:3: the context `order` names a use case: a use case imports contexts, never the reverse (BE-2)",
            f"{SERVICE}:20: the context `order` names the context `billing`: a use case coordinates them (BE-2)")

    def test_be_8_a_command_returns_no_string_error(self):
        self.write(API, "pub async fn cancel_order(id: String) -> Result<Order, String> {\n"
                        "pub async fn list_orders() -> Result<Vec<Result<Order, String>>, OrderError> {\n"
                        "pub async fn rename(names: HashMap<String, String>) -> Result<(), OrderError> {\n"
                        "// -> Result<Order, String>\n")
        self.write(SERVICE, "fn parse(text: &str) -> Result<u32, String> {\n")   # not a command
        self.assert_fails(
            f"{API}:1: a command returns `Result<_, String>`: return its context's typed error (BE-8)",
            f"{API}:2: a command returns `Result<_, String>`: return its context's typed error (BE-8)")   # the inner one

    def test_fe_3_a_feature_imports_no_sibling_feature(self):
        self.write(HOOK, 'import { listOrders } from "../gateway";\n'
                         'import { Badge } from "@/ui/components/Badge";\n'
                         'import { format } from "../../invoice/shared/presenter";\n'
                         "const page = import('@/features/stock');\n"
                         '// import { x } from "@/features/invoice";\n'
                         'import { own } from "@/features/order/shared/types";\n')
        self.write("src/features/shell/Layout.tsx", 'import { OrderList } from "@/features/order";\n')   # hosts the others
        self.write("src/router.tsx", 'import { OrderList } from "@/features/order";\n')
        self.write("src/features/order/order_list/OrderList.test.tsx", 'import { x } from "@/features/invoice";\n')
        self.assert_fails(
            f"{HOOK}:3: the feature `order` imports `../../invoice/shared/presenter`: move the piece to `ui/` or `infra/`, or re-cut the features (FE-3)",
            f"{HOOK}:4: the feature `order` imports `@/features/stock`: move the piece to `ui/` or `infra/`, or re-cut the features (FE-3)")

    def test_fe_6_commands_are_called_from_a_gateway_or_a_store_only(self):
        self.write("src/features/order/store.ts", "const load = () => commands.listOrders();\n")
        self.write("src/infra/cache/orderStore.ts", "const load = () => commands.listOrders();\n")
        self.write("src/features/order/restore.ts", "const again = () => commands.restoreOrder();\n")   # no store
        self.write("src/bindings.ts", "export const commands = { listOrders: () => invoke() };\ncommands.listOrders();\n")
        self.write(HOOK, 'const label = "commands.listOrders";\n// commands.listOrders()\nconst subcommands = recommands.x;\nconst rows = commands.listOrders();\n')
        self.assert_fails(
            f"{HOOK}:4: `commands.` outside a `gateway.ts` or a `store.ts`: call the feature's gateway (FE-6)",
            "src/features/order/restore.ts:1: `commands.` outside a `gateway.ts` or a `store.ts`: call the feature's gateway (FE-6)")

    def test_fe_17_feature_code_holds_no_literal_text_attribute(self):
        self.write(LIST, CLEAN_LIST.replace('<form id="order-list-form">',
                                            '<form id="order-list-form" aria-label="Orders" title={t("order.order_list.title")} aria-labelledby="order-title">'))
        self.write("src/ui/components/Badge.tsx", 'export const Badge = () => <span title="Badge" />;\n')   # not feature code
        self.write("src/shell/Sidebar.tsx", 'export const Sidebar = () => <nav id="sidebar" placeholder="Search here" />;\n')
        self.assert_fails(
            f"{LIST}:7: a literal `aria-label`: pass it through `t()` (FE-17)",
            "src/shell/Sidebar.tsx:1: a literal `placeholder`: pass it through `t()` (FE-17)")

    def test_fe_19_every_interactive_element_has_an_id_and_comes_from_ui(self):
        self.write(LIST, """export function OrderList(props) {
  return (
    <form
      onSubmit={(event) => save(event)}
    >
      <Button onClick={() => (a > b ? one() : two())}>{t("order.order_list.save")}</Button>
      <IconButton {...props} />
      <TextField
        id="order-list-name"
        label={t("order.order_list.name")}
      />
      <ButtonGroup />
      <button type="button" id="order-list-raw">x</button>
      {/* <Button /> */}
      <dialog id="order-list-dialog" title={a > b ? "x" : "y"} />
    </form>
  );
}
""")
        self.write("src/ui/components/Button.tsx", "export const Button = (props) => <button {...props} />;\n")   # where raw elements live
        self.assert_fails(
            f"{LIST}:3: `<form>` has no `id` (FE-19)",
            f"{LIST}:6: `<Button>` has no `id` (FE-19)",
            f"{LIST}:13: a raw `<button>`: take the element from `ui/` (FE-19)")

    # ---------------------------------------------------------- the settings

    def test_the_components_that_take_an_id_are_the_base_s_setting(self):
        self.settings(components=["OrderField"])
        self.write(LIST, "export const OrderList = () => (\n  <>\n    <OrderField />\n    <Button />\n  </>\n);\n")
        self.assert_fails(f"{LIST}:3: `<OrderField>` has no `id` (FE-19)")

    def test_a_rule_leaves_out_the_paths_the_base_exempts(self):
        self.settings(exempt={"FE-17": ["src/features/design_system/*"]})
        self.write("src/features/design_system/Page.tsx", 'export const Page = () => <div title="Every button" />;\n')
        self.write("src/features/shell/Layout.tsx", 'import { OrderList } from "@/features/order";\n')   # FE-3's default stays
        self.assert_passes()

    def test_a_rule_named_in_exempt_replaces_its_default(self):
        self.settings(exempt={"FE-3": ["src/features/host/*"]})
        self.write("src/features/host/Layout.tsx", 'import { OrderList } from "@/features/order";\n')
        self.write("src/features/shell/Layout.tsx", 'import { OrderList } from "@/features/order";\n')
        self.assert_fails(
            "src/features/shell/Layout.tsx:1: the feature `shell` imports `@/features/order`: move the piece to `ui/` or `infra/`, "
            "or re-cut the features (FE-3)")

    def test_a_branch_cannot_loosen_its_own_settings(self):
        self.write(".claude/daneel.json", json.dumps({"arch-check": {"exempt": {"FE-6": ["src/*"]}}}))
        self.write(HOOK, "const rows = commands.listOrders();\n")
        self.commit("loosen and break")
        self.assertEqual(self.run_script().returncode, 1)

    def test_a_setting_it_does_not_know_stops_the_check(self):
        for own, message in (
            ({"rules": ["FE-3"]}, "unknown settings under arch-check in .claude/daneel.json: rules"),
            ({"components": "Button"}, "arch-check.components in .claude/daneel.json is not a list of component names"),
            ({"components": ["button("]}, "arch-check.components in .claude/daneel.json is not a list of component names"),
            ({"exempt": ["src/*"]}, "arch-check.exempt in .claude/daneel.json is not an object of rule to paths"),
            ({"exempt": {"FE-3": "src/*"}}, "arch-check.exempt in .claude/daneel.json is not an object of rule to paths"),
            ({"exempt": {"FE-99": ["src/*"]}}, "arch-check.exempt in .claude/daneel.json names a rule this script does not check: FE-99"),
        ):
            with self.subTest(own):
                self.settings(**own)
                result = self.run_script()
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn(message, result.stderr)

    def test_no_base_stops_the_check(self):
        git(self.repo, "branch", "-m", "main", "trunk")
        result = self.run_script()
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("arch-check: no base to compare with", result.stderr)
        self.assertEqual(self.run_script("--base", "trunk").returncode, 0)

    # ----------------------------------------------------- every check at once

    def test_checks_runs_the_size_ceiling_then_the_architecture_rules(self):
        result = self.run_script(script=CHECKS)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([line.split(":")[0] for line in result.stdout.splitlines()], ["size-check", "arch-check"])

    def test_checks_fails_when_one_check_fails_and_still_runs_the_other(self):
        self.write(HOOK, "const rows = commands.listOrders();\n")
        result = self.run_script(script=CHECKS)
        self.assertEqual(result.returncode, 1)
        self.assertIn("size-check: no failure.", result.stdout)
        self.assertIn("(FE-6)", result.stdout)
        self.write(HOOK, "".join(f"// line {number}\n" for number in range(301)))
        result = self.run_script(script=CHECKS)
        self.assertEqual(result.returncode, 1)
        self.assertIn("301 lines, ceiling 300 (FE-27)", result.stdout)
        self.assertIn("arch-check: no failure.", result.stdout)

    def test_checks_says_when_a_check_did_not_run(self):
        git(self.repo, "branch", "-m", "main", "trunk")
        result = self.run_script(script=CHECKS)
        self.assertEqual(result.returncode, 2)
        self.assertIn("size-check: no base to compare with", result.stderr)
        self.assertIn("arch-check: no base to compare with", result.stderr)
        self.assertEqual(self.run_script("--base", "trunk", script=CHECKS).returncode, 0)

    def test_a_check_that_stops_on_its_own_error_exits_2_never_1(self):
        """Exit 1 means a rule is broken: an error of the script's own must not read as one."""
        sys.path.insert(0, str(APP / "scripts"))
        self.addCleanup(sys.path.remove, str(APP / "scripts"))
        import check_base

        def broken():
            raise KeyError("a bug")

        def stopped():
            raise check_base.Stop("no base")

        with tempfile.TemporaryFile("w+") as errors:
            stderr, sys.stderr = sys.stderr, errors
            try:
                codes = (check_base.guarded("arch-check", broken), check_base.guarded("arch-check", stopped),
                         check_base.guarded("arch-check", lambda: 1))
            finally:
                sys.stderr = stderr
            errors.seek(0)
            said = errors.read()
        self.assertEqual(codes, (2, 2, 1))
        self.assertIn("KeyError: 'a bug'", said)
        self.assertIn("arch-check: it stopped on the error above", said)
        self.assertIn("arch-check: no base", said)
        for script in (SCRIPT, APP / "scripts/size-check.py"):
            self.assertIn('sys.exit(guarded("', script.read_text(encoding="utf-8"))

    def test_a_check_killed_by_a_signal_did_not_run(self):
        spec = __import__("importlib.util").util.spec_from_file_location("checks", CHECKS)
        checks = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(checks)
        killed = self.repo / "killed.py"
        killed.write_text("import os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n")
        odd = self.repo / "odd.py"
        odd.write_text("import sys\nsys.exit(7)\n")
        self.assertEqual((checks.run(killed, []), checks.run(odd, [])), (2, 2))

    def test_checks_runs_every_check_this_plugin_ships(self):
        named = sorted(path.name for path in (APP / "scripts").glob("*.py") if "from check_base import" in path.read_text(encoding="utf-8"))
        self.assertEqual(named, ["arch-check.py", "size-check.py"])
        text = CHECKS.read_text(encoding="utf-8")
        for name in named:
            self.assertIn(f'"{name}"', text)

    # ------------------------------------------------------------- the action

    def step(self, **env):
        shell = ACTION.read_text(encoding="utf-8").split("\n      run: ", 1)[1].strip()
        env = dict(os.environ, GITHUB_ACTION_PATH=str(ACTION.parent), **env)
        return subprocess.run(["bash", "-e", "-c", shell], cwd=self.repo, env=env, capture_output=True, text=True)

    def test_the_action_runs_every_check_of_this_release_against_the_remote_s_base(self):
        text = ACTION.read_text(encoding="utf-8")
        self.assertIn('run: python3 "$GITHUB_ACTION_PATH/../../scripts/checks.py" --base "origin/$BASE"\n', text)
        self.assertEqual((ACTION.parent / "../../scripts/checks.py").resolve(), CHECKS)
        self.assertIn("BASE: ${{ inputs.base || github.base_ref || 'main' }}", text)
        git(self.repo, "branch", "-m", "main", "trunk")
        git(self.repo, "update-ref", "refs/remotes/origin/trunk", "trunk")
        passed = self.step(BASE="trunk")
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertIn("size-check: no failure.", passed.stdout)
        self.assertIn("arch-check: no failure.", passed.stdout)
        self.write(HOOK, "const rows = commands.listOrders();\n")
        self.commit("break")
        failed = self.step(BASE="trunk")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("(FE-6)", failed.stdout)

    def test_the_action_s_step_holds_no_expression_no_secret_and_calls_no_other_action(self):
        runs = ACTION.read_text(encoding="utf-8").split("\nruns:\n", 1)[1]
        self.assertNotIn("${{", runs.split("\n      run: ", 1)[1])
        self.assertNotIn("secrets.", runs)
        self.assertNotIn("uses:", runs)


if __name__ == "__main__":
    unittest.main()

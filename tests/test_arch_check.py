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
INLINE = "a test module written in the file: move it to `{}_tests.rs` beside it, declared with `#[path]` (TE-8)"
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


CHANGED = "the branch changes this file, so it leaves it with no missing `id` (FE-19)"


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
        for layer in ("domain", "infrastructure"):
            self.write(f"src-tauri/src/context/order/{layer}/mod.rs", "")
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
        self.assertEqual(self.assert_passes(), "arch-check: no failure. 7 files read, 0 places kept from the base and none added.\n")

    def test_a_place_the_base_has_is_kept_and_one_it_does_not_have_fails(self):
        self.on_main(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\n')
        self.assertIn("1 places kept from the base and none added", self.assert_passes())
        self.write(HOOK, 'import { format } from "@/features/invoice/shared/presenter";\nimport { Row } from "@/features/invoice/shared/types";\n')
        out = self.assert_fails(
            f"{HOOK}:2: the feature `order` imports `@/features/invoice/shared/types`: move the piece to `ui/` or `infra/`, "
            "or re-cut the features (FE-3)",
            f"{HOOK}: FE-3 is broken 2 times here, 1 on the base: never more than on the base")
        self.assertTrue(out.endswith("arch-check: 1 places to fix, in 7 files read.\n"))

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

    def test_tests_that_move_to_a_subject_s_file_keep_their_places(self):
        folder = "src-tauri/src/context/order/domain/"
        held = "    #[test]\n    fn a_line_is_split() {\n        assert_eq!(split().unwrap(), 2);\n    }\n"
        self.on_main(folder + "order_line.rs", "pub struct Line;\n#[cfg(test)]\nmod tests {\n" + held + "}\n")
        self.write(folder + "order_line.rs", 'pub struct Line;\n#[cfg(test)]\n#[path = "order_line_split_tests.rs"]\nmod split;\n')
        self.write(folder + "order_line_split_tests.rs", held)
        self.assertIn("1 places kept from the base and none added", self.assert_passes())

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

    def test_tests_that_move_to_their_sibling_file_keep_their_places(self):
        file, tests = "src-tauri/src/context/order/service.rs", "src-tauri/src/context/order/service_tests.rs"
        held = "assert_eq!(place(1).unwrap().status, Status::Placed);"
        inline = f"pub fn place() {{}}\n\n#[cfg(test)]\nmod tests {{\n    #[test]\n    fn an_order_is_placed() {{\n        {held}\n        {held}\n    }}\n}}\n"
        self.on_main(file, inline)
        self.write(file, 'pub fn place() {}\n\n#[cfg(test)]\n#[path = "service_tests.rs"]\nmod tests;\n')
        self.write(tests, f"#[test]\nfn an_order_is_placed() {{\n    {held}\n    {held}\n}}\n")
        self.assertIn("2 places kept from the base and none added", self.assert_passes())
        # One more than left the file is a new one.
        self.write(tests, f"#[test]\nfn an_order_is_placed() {{\n    {held}\n    {held}\n    {held}\n}}\n")
        message = "an `unwrap()` or an `expect()` inside an assertion: bind the value on the line before (TE-12)"
        self.assert_fails(f"{tests}:5: {message}", f"{tests}: TE-12 is broken 3 times here, 2 on the base: never more than on the base")
        # A place the file still has stays the file's: the sibling keeps none of it.
        self.write(file, inline)
        self.write(tests, f"#[test]\nfn another() {{\n    {held}\n}}\n")
        self.assert_fails(f"{tests}:3: {message}")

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
                            "use crate::context::billing::Invoice;\n"
                            "#[cfg(test)]\n#[path = \"service_tests.rs\"]\nmod more_tests;\n")
        self.write("src-tauri/src/context/order/application/service_tests.rs", "use crate::context::stock::fake;\n")
        self.write("src-tauri/src/use_cases/ship_order/orchestrator.rs", "use crate::context::order::OrderService;\nuse crate::context::stock::StockService;\n")
        self.assert_fails(
            f"{SERVICE}:2: the context `order` names the context `stock`: a use case coordinates them (BE-2)",
            f"{SERVICE}:3: the context `order` names a use case: a use case imports contexts, never the reverse (BE-2)",
            f"{SERVICE}:17: the context `order` names the context `billing`: a use case coordinates them (BE-2)",
            f"{SERVICE}:6: " + INLINE.format("service"))

    def test_be_2_no_file_outside_a_context_names_a_module_inside_it(self):
        ship = "src-tauri/src/use_cases/ship_order/orchestrator.rs"
        self.write(ship, "use crate::context::order::OrderService;\n"
                         "use crate::context::order::domain::Order;\n"
                         "use crate::context::stock::{\n    StockService,\n    domain::Stock,\n};\n"
                         "// use crate::context::order::domain::Line;\n"
                         "let order = crate::context::order::load(id);\n"
                         "let service = crate::context::order::OrderService::new();\n"
                         "crate::context::billing::domain::rate();\n"
                         "#[cfg(test)]\nuse crate::context::order::domain::fake;\n")
        self.write("src-tauri/src/app.rs", "use crate::context::order::domain::Order;\n")   # the composition root may
        self.write("src-tauri/src/changes.rs", "use crate::context::order::infrastructure::rows::OrderRow;\n")
        inside = "`crate::context::{0}::domain::…` is a path inside the context: import what `{0}` shows at its root (BE-2)"
        self.assert_fails("src-tauri/src/changes.rs:1: " + inside.format("order").replace("domain", "infrastructure"),
                          f"{ship}:2: " + inside.format("order"), f"{ship}:3: " + inside.format("stock"),
                          f"{ship}:10: " + inside.format("billing"))

    def test_be_2_and_be_3_read_a_group_an_alias_and_a_module_named_whole(self):
        orchestrator = "src-tauri/src/use_cases/checkout/orchestrator.rs"
        self.write(SERVICE, "use crate::context::{billing::Invoice, order::Order};\n"
                            "use crate::{\n    context::stock::Stock,\n    use_cases::{checkout::Cart},\n};\n"
                            "use crate::context::order::domain as own;\n")
        self.write(orchestrator, "use crate::use_cases::{checkout::Cart, refund::Refund};\n"
                                 "use crate::context::order::domain as orders;\n"
                                 "use crate::context::order::{load_order, OrderService as Orders};\n"
                                 "use crate::context::{order::api, stock::Stock};\n")
        other = "the context `order` names the context `{}`: a use case coordinates them (BE-2)"
        inside = "`crate::context::order::{}::…` is a path inside the context: import what `order` shows at its root (BE-2)"
        self.assert_fails(
            f"{SERVICE}:1: " + other.format("billing"),
            f"{SERVICE}:2: " + other.format("stock"),
            f"{SERVICE}:2: the context `order` names a use case: a use case imports contexts, never the reverse (BE-2)",
            f"{orchestrator}:2: " + inside.format("domain"),
            f"{orchestrator}:4: " + inside.format("api"),
            f"{orchestrator}:1: the use case `checkout` names the use case `refund`: a use case imports contexts, never another use case (BE-3)")

    def be_5(self, path, line, item):
        return f"{path}:{line}: `pub {item}` is used by nothing outside the crate: make it `pub(crate)`, its re-export too, or private (BE-5)"

    def test_be_5_what_nothing_outside_the_crate_uses_is_not_public(self):
        order, folder = "src-tauri/src/context/order/domain/order.rs", "src-tauri/src/context/order/"
        self.on_main("src-tauri/src/lib.rs", "pub mod context;\n")
        self.on_main("src-tauri/src/context/mod.rs", "pub mod order;\n")
        self.write(folder + "mod.rs", "mod domain;\nmod service;\npub mod totals;\npub mod hidden;\npub use domain::*;\n")
        self.write(order, "pub struct Order {\n    pub state: State,\n    lines: Vec<Line>,\n}\n\npub enum State {\n    Placed,\n    Refund(Reason),\n}\n\n"
                          "pub struct Reason;\npub struct Line;\npub struct Refund;\n\n"
                          "impl Order {\n    pub fn place() -> Self { todo!() }\n    pub const fn total(&self) -> i64 { 0 }\n    pub fn weight(&self) -> i64 { 0 }\n"
                          "    pub(crate) fn kept(&self) {}\n}\n\nimpl Line {\n    pub fn total(&self) -> i64 { 0 }\n}\n\n"
                          "// pub fn told() {}\n#[cfg(test)]\npub fn built() {}\npub fn fold() {}\n")
        self.write(API, "#[tauri::command]\n#[specta::specta]\npub async fn cancel_order(asked: Cancel) -> Result<(), OrderError> {\n    todo!()\n}\n"
                        "pub struct Cancel;\npub enum OrderError {\n    Late,\n}\npub struct Late;\n")
        self.write("src-tauri/tests/order_flow.rs", "use acme::context::order::{totals as sums, Order, State};\n\n#[test]\nfn ord_s1() {\n    let order = Order::place();\n"
                                                    "    assert!(matches!(order.state, State::Refund(_)));\n    order.total();\n    sums::day();\n    // fold() and Line\n}\n")
        self.write("src-tauri/dev/fixtures.rs", "use acme::context::order as shown;\nfn main() {\n    shown::totals::names::FIRST;\n}\n")
        self.write(folder + "totals.rs", "pub fn day() {}\npub fn month() {}\npub mod names {\n    pub const FIRST: u8 = 1;\n    pub const LAST: u8 = 9;\n}\n")
        self.assert_fails(
            self.be_5(API, 10, "struct Late"), self.be_5(order, 12, "struct Line"), self.be_5(order, 13, "struct Refund"),
            self.be_5(order, 18, "fn weight"), self.be_5(order, 23, "fn total"), self.be_5(order, 29, "fn fold"),
            self.be_5(folder + "mod.rs", 4, "mod hidden"), self.be_5(folder + "totals.rs", 2, "fn month"),
            self.be_5(folder + "totals.rs", 5, "const LAST"))

    def test_be_5_an_item_that_changes_file_keeps_its_place_and_one_made_public_does_not(self):
        rules, moved = "src-tauri/src/context/order/domain/rules.rs", "src-tauri/src/context/order/domain/fees.rs"
        self.on_main("src-tauri/src/lib.rs", "")
        self.on_main(rules, "pub fn fee() {}\npub(crate) fn rate() {}\n")
        self.write(rules, "pub(crate) fn rate() {}\n")
        self.write(moved, "pub fn fee() {}\n")
        self.assert_passes()
        self.write(rules, "pub fn rate() {}\n")
        self.assert_fails(self.be_5(rules, 1, "fn rate"))

    def test_be_5_an_item_whose_last_use_outside_goes_fails(self):
        rules, flow = "src-tauri/src/context/order/domain/rules.rs", "src-tauri/tests/fee_flow.rs"
        self.on_main("src-tauri/src/lib.rs", "")
        self.on_main(rules, "pub fn fee() {}\n")
        self.on_main(flow, "use acme::context::order::fee;\n")
        self.assert_passes()
        self.write(flow, "\n")
        self.assert_fails(self.be_5(rules, 1, "fn fee"))

    def test_be_7_a_type_a_command_reads_refuses_unknown_fields(self):
        folder = "src-tauri/src/context/order/"
        plain, strict = "#[derive(Debug, Deserialize)]\n", "#[derive(Deserialize)]\n#[serde(rename_all = \"camelCase\", deny_unknown_fields)]\n"
        self.write(API, "#[tauri::command]\n#[specta::specta]\npub async fn cancel_order(\n    state: State<'_, Arc<Mutex<Config>>>,\n    order: CancelOrder,\n"
                        "    kind: Kind,\n    id: OrderId,\n    page: Page,\n    notes: Notes,\n) -> Result<Order, OrderError> {\n}\n\nfn local(row: Row) {}\n")
        self.write(folder + "dto.rs", strict + "pub struct CancelOrder {\n    pub lines: Vec<Line>,\n    pub reason: Option<Reason>,\n}\n"
                                      + plain + "pub struct Line {\n    pub count: u32,\n}\n"                       # 8: at depth
                                      + plain + "pub enum Reason {\n    Late { days: u32 },\n    Other,\n}\n"      # 12: with data
                                      + plain + "pub enum Kind {\n    One,\n    Two,\n}\n"
                                      + plain + "pub struct OrderId(String);\n"
                                      + plain + "pub struct Page {\n    #[serde(flatten)]\n    pub size: Size,\n}\n"
                                      + plain + "pub struct Size {\n    pub rows: u32,\n}\n"
                                      + plain + "pub struct Config {\n    pub path: String,\n}\n"                   # the app's state
                                      + plain + "pub struct Row {\n    pub id: u32,\n}\n"                         # no command takes it
                                      + "#[derive(Serialize)]\npub struct Order {\n    pub id: u32,\n}\n")
        self.write(folder + "notes.rs", plain + "pub struct Notes(pub Vec<Note>);\n" + plain + "pub struct Note {\n    pub text: String,\n}\n")
        self.write("src-tauri/src/context/stock/dto.rs", plain + "pub struct Line {\n    pub id: u32,\n}\n")     # another context's
        message = folder + "dto.rs:{}: a command reads `{}`: add `#[serde(deny_unknown_fields)]` (BE-7)"
        result = self.run_script().stdout.splitlines()
        self.assertEqual([line for line in result if "(BE-7)" in line], [message.format(8, "Line"), message.format(12, "Reason"),
                         message.format(4, "Note").replace("dto.rs", "notes.rs")])

    def test_be_8_a_command_returns_no_string_error(self):
        self.write(API, "pub async fn cancel_order(id: String) -> Result<Order, String> {\n"
                        "pub async fn list_orders() -> Result<Vec<Result<Order, String>>, OrderError> {\n"
                        "pub async fn rename(names: HashMap<String, String>) -> Result<(), OrderError> {\n"
                        "// -> Result<Order, String>\n")
        self.write(SERVICE, "fn parse(text: &str) -> Result<u32, String> {\n")   # not a command
        self.assert_fails(
            f"{API}:1: a command returns `Result<_, String>`: return its context's typed error (BE-8)",
            f"{API}:2: a command returns `Result<_, String>`: return its context's typed error (BE-8)")   # the inner one

    def test_be_8_a_command_returns_no_anyhow_error(self):
        self.write(API, "use anyhow::{Context, Result};\n"
                        "pub async fn cancel_order(id: String) -> anyhow::Result<Order> {\n"
                        "pub async fn list_orders() -> Result<Vec<Order>, anyhow::Error> {\n"
                        "fn path_text(path: anyhow::Result<PathBuf>) -> Result<String, OrderError> {\n"   # taken, not returned
                        "fn port_text(port: Result<u16, anyhow::Error>) -> Result<String, OrderError> {\n"
                        "use anyhow::Context;\n"
                        "    .map_err(|_| anyhow::anyhow!(\"no such order\"))\n")
        self.assert_fails(
            f"{API}:1: a command returns `anyhow::Result`: return its context's typed error (BE-8)",
            f"{API}:2: a command returns `anyhow::Result`: return its context's typed error (BE-8)",
            f"{API}:3: a command returns `Result<_, anyhow::Error>`: return its context's typed error (BE-8)")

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
            f"{LIST}:13: a raw `<button>`: take the element from `ui/` (FE-19)",
            f"{LIST}:3: `<form>` has no `id` (FE-19)",
            f"{LIST}:6: `<Button>` has no `id` (FE-19)",
            f"{LIST}: {CHANGED}")

    def test_fe_19_a_raw_element_is_seen_when_its_tag_is_written_on_several_lines(self):
        self.write("src/features/order/order_list/Row.tsx",
                   'export const Row = () => (\n  <button\n    type="button"\n    id="order-list-row"\n  >\n    x\n  </button>\n);\n')
        self.assert_fails("src/features/order/order_list/Row.tsx:2: a raw `<button>`: take the element from `ui/` (FE-19)")

    def test_fe_19_ui_code_gives_an_id_to_each_element_it_renders(self):
        modal = "src/ui/components/Modal.tsx"
        self.write(modal, """export function Modal({ id, children, ...rest }) {
  return (
    <dialog id={id}>
      <input type="hidden" name="token" />
      <a href="#top">{children}</a>
      <button {...rest} />
      <IconButton
        onClick={close}
      />
      <button
        type="button"
        onClick={close}
      >
        x
      </button>
      <select id={`${id}-size`} />
    </dialog>
  );
}
""")
        self.write("src/ui/hooks/useModal.ts", "export const useModal = () => null;\n")
        self.write("src/ui/components/Modal.test.tsx", "render(<button />);\n")
        self.assert_fails(f"{modal}:7: `<IconButton>` has no `id` (FE-19)", f"{modal}:10: `<button>` has no `id` (FE-19)")

    def test_a_file_the_branch_changes_is_left_with_no_missing_id(self):
        """The base's missing ids stay while the file does; its raw element stays as any other place."""
        old = 'export const OrderList = () => (\n  <>\n    <Button />\n    <button type="button" id="order-list-raw" />\n  </>\n);\n'
        self.on_main(LIST, old)
        self.assertIn("2 places kept from the base and none added", self.assert_passes())
        self.write(LIST, "// sorted by date\n" + old)
        out = self.assert_fails(f"{LIST}:4: `<Button>` has no `id` (FE-19)", f"{LIST}: {CHANGED}")
        self.assertTrue(out.endswith("arch-check: 1 places to fix, in 7 files read.\n"))
        self.write(LIST, "// sorted by date\n" + old.replace("<Button />", '<Button id="order-list-save" />'))
        self.assertIn("1 places kept from the base and none added", self.assert_passes())

    def test_a_changed_file_the_base_exempts_keeps_its_missing_ids(self):
        gallery = "src/features/design_system/Page.tsx"
        self.settings(exempt={"FE-19": ["src/features/design_system/*"]})
        self.on_main(gallery, "export const Page = () => <Button />;\n")
        self.write(gallery, "export const Page = () => (\n  <>\n    <Button />\n    <IconButton />\n  </>\n);\n")
        self.assert_passes()

    # ---------------------------------------------------------- the settings

    def test_be_3_a_use_case_names_no_other_use_case(self):
        orchestrator = "src-tauri/src/use_cases/checkout/orchestrator.rs"
        self.write(orchestrator, "use crate::context::{order::OrderService, stock::StockService};\nuse crate::use_cases::checkout::Cart;\n"
                                 "use crate::use_cases::shared::Clock;\nuse crate::use_cases::refund::RefundOrchestrator;\n"
                                 "// use crate::use_cases::refund::Other;\n"
                                 "#[cfg(test)]\nuse crate::use_cases::refund::fake;\n")
        tests = "src-tauri/src/use_cases/checkout/orchestrator_tests.rs"
        self.write(tests, "use super::*;\nuse crate::use_cases::{\n    checkout::Cart,\n    refund::RefundOrchestrator,\n};\n")
        self.write("src-tauri/tests/refund_flow.rs", "use acme::use_cases::refund::RefundOrchestrator;\n")     # a flow test is no use case's
        self.write("src-tauri/src/use_cases/mod.rs", "pub mod checkout;\npub use crate::use_cases::refund::RefundOrchestrator;\n")   # no use case
        message = "the use case `checkout` names the use case `refund`: a use case imports contexts, never another use case (BE-3)"
        self.assert_fails(f"{orchestrator}:4: {message}", f"{orchestrator}:7: {message}", f"{tests}:2: {message}")

    def test_be_3_a_test_that_moves_to_its_sibling_file_keeps_the_use_case_it_names(self):
        file = "src-tauri/src/use_cases/checkout/orchestrator.rs"
        held = "use crate::use_cases::refund::RefundOrchestrator;\n"
        self.on_main(file, "pub fn pay() {}\n\n#[cfg(test)]\nmod tests {\n    " + held + "}\n")
        self.write(file, 'pub fn pay() {}\n\n#[cfg(test)]\n#[path = "orchestrator_tests.rs"]\nmod tests;\n')
        self.write(file.replace(".rs", "_tests.rs"), held)
        self.assert_passes()

    def test_be_19_an_orchestrator_and_a_service_name_no_sqlx_and_no_concrete_repository(self):
        orchestrator = "src-tauri/src/use_cases/checkout/orchestrator.rs"
        self.write("src-tauri/src/context/order/infrastructure/sqlite_order_repository.rs",
                   "use sqlx::SqlitePool;\n\npub struct SqliteOrderRepository(SqlitePool);\n\n"
                   "impl OrderRepository for SqliteOrderRepository {}\n")                          # where sqlx belongs
        self.write(orchestrator, "use crate::context::{order::{OrderRepository, OrderService}, stock::StockService};\n"
                                 "use sqlx::Transaction;\n"
                                 "fn build(pool: &SqlitePool) -> SqliteOrderRepository { todo!() }\n"
                                 'const NOTE: &str = "sqlx and SqliteOrderRepository";\n'
                                 "#[cfg(test)]\nmod tests {\n    use sqlx::SqlitePool;\n}\n")
        self.write(SERVICE, "use crate::context::order::domain::Order;\n\npub struct OrderService {\n    orders: SqliteOrderRepository,\n}\n")
        self.write("src-tauri/src/context/order/application/service_tests.rs", "use sqlx::SqlitePool;\n")   # a test file
        self.assert_fails(
            f"{SERVICE}:4: an orchestrator or a service names the concrete repository `SqliteOrderRepository`: depend on its trait (BE-19)",
            f"{orchestrator}:2: an orchestrator or a service names sqlx: depend on a service, a repository trait or a unit of work trait (BE-19)",
            f"{orchestrator}:3: an orchestrator or a service names sqlx: depend on a service, a repository trait or a unit of work trait (BE-19)",
            f"{orchestrator}:3: an orchestrator or a service names the concrete repository `SqliteOrderRepository`: depend on its trait (BE-19)",
            f"{orchestrator}:6: " + INLINE.format("orchestrator"))

    def test_be_19_an_orchestrator_and_a_service_reach_no_context_s_infrastructure_by_its_path(self):
        orchestrator = "src-tauri/src/use_cases/checkout/orchestrator.rs"
        reached = ("an orchestrator or a service reaches the infrastructure of the context `{}` by its module path: "
                   "depend on its service, a repository trait or a domain type (BE-19)")
        self.write(orchestrator,
                   "use crate::context::order::{OrderRepository, OrderService};\n"                      # 1: its surface
                   "use crate::context::order::infrastructure::rows::OrderRow;\n"                       # 2: a row type
                   "use crate::context::{\n    order::{infrastructure::FsTemplateStore, Order},\n"   # 3 to 6: a group over lines
                   "    stock::infrastructure,\n};\n"
                   "use crate::shared::infrastructure::UnitOfWork;\n"                                  # 7: not a context's
                   "use crate::context::order::infrastructure_notes::Note;\n"                          # 8: a module whose name starts with the word
                   "fn load() { crate::context::billing::infrastructure::client::fetch(); }\n"         # 9: in the code
                   'const NOTE: &str = "crate::context::order::infrastructure";\n'                     # 10: a string
                   "// use crate::context::order::infrastructure::Other;\n"                            # 11: a comment
                   "#[cfg(test)]\nuse crate::context::order::infrastructure::fake;\n")                # a test's
        self.write(SERVICE, "use crate::context::order::infrastructure::SqliteStore;\n")
        self.write("src-tauri/src/app.rs", "use crate::context::order::infrastructure::SqliteStore;\n")   # the composition root may
        self.write("src-tauri/src/context/order/application/service_tests.rs", "use crate::context::order::infrastructure::fake;\n")
        self.assert_fails(
            f"{SERVICE}:1: " + reached.format("order"),
            f"{orchestrator}:8: `crate::context::order::infrastructure_notes::…` is a path inside the context: "
            "import what `order` shows at its root (BE-2)",
            f"{orchestrator}:2: " + reached.format("order"),
            f"{orchestrator}:3: " + reached.format("order"),
            f"{orchestrator}:3: " + reached.format("stock"),
            f"{orchestrator}:9: " + reached.format("billing"))

    def test_be_19_leaves_out_a_unit_of_work_file_the_base_exempts(self):
        self.settings(exempt={"BE-19": ["src-tauri/src/use_cases/*/sqlx_uow.rs"]})
        self.write("src-tauri/src/use_cases/checkout/sqlx_uow.rs", "use sqlx::SqlitePool;\n")
        self.assert_passes()

    def test_be_1_a_context_has_its_three_folders(self):
        invoice = "src-tauri/src/context/invoice/"
        self.write(invoice + "mod.rs", "mod domain;\n")
        self.write(invoice + "domain/mod.rs", "")
        self.write("src-tauri/src/context/mod.rs", "pub mod invoice;\n")
        missing = invoice + "mod.rs:1: the context has no `{}/` folder: every context has the three, even with an empty `mod.rs` (BE-1)"
        self.assert_fails(missing.format("application"), missing.format("infrastructure"))
        self.on_main(invoice + "mod.rs", "mod domain;\n")
        self.write(invoice + "domain/mod.rs", "")
        self.assertIn("places kept from the base and none added", self.assert_passes())

    def test_be_3_a_use_case_of_one_context_is_misplaced(self):
        folder = "src-tauri/src/use_cases/"
        self.write(folder + "checkout/orchestrator.rs", "use crate::context::{order::OrderService, stock::StockService};\n")
        self.write(folder + "refund/orchestrator.rs", "use crate::context::order::OrderService;\n#[cfg(test)]\nuse crate::context::stock::fake;\n")
        self.write(folder + "refund/api.rs", "use crate::context::order::OrderError;\n")
        self.write(folder + "backup/orchestrator.rs", "use crate::shared::infrastructure::Folder;\n")   # no context
        self.write(folder + "shared/clock.rs", "use crate::context::order::Clock;\n")                   # no use case
        self.assert_fails(f"{folder}refund/mod.rs:1: the use case `refund` imports the context `order` only: its work is that context's service's (BE-3)")

    def test_be_40_an_allow_states_its_reason(self):
        self.write(SERVICE, "#![allow(clippy::unreachable)]\n\n"
                            '#[allow(clippy::too_many_arguments, reason = "a factory")]\nfn a() {}\n'
                            "#[allow(clippy::too_many_arguments)] // a factory\nfn b() {}\n"
                            "// a factory\n#[allow(clippy::too_many_arguments)]\nfn c() {}\n"
                            "#[allow(dead_code)]\nfn d() {}\n"
                            "/// Builds an order.\n#[allow(clippy::too_many_arguments)]\nfn g() {}\n"
                            "#[allow(clippy::unwrap_used)]\nfn e() {}\n"
                            "#[cfg(test)]\n#[allow(clippy::unwrap_used)]\nfn f() {}\n")
        message = "an `allow(clippy::…)` states no reason: add `reason = \"…\"`, or a comment above (BE-40)"
        self.assert_fails(f"{SERVICE}:1: {message}", f"{SERVICE}:13: {message}", f"{SERVICE}:15: {message}")

    def test_fe_15_the_frontend_emits_no_event(self):
        self.write(HOOK, 'import { emit, listen } from "@tauri-apps/api/event";\n\nawait emit("order-saved");\nlisten("emit(", () => {});\n'
                         'getCurrentWindow().emitTo("main", "a");\n// emit("x")\n')
        self.write("src/features/order/order_list/useBus.ts", 'import { bus } from "./bus";\n\nbus.emit("own");\n')   # no Tauri event
        message = "the frontend emits a Tauri event: call a command of the backend (FE-15)"
        self.assert_fails(f"{HOOK}:3: {message}", f"{HOOK}:5: {message}")

    def test_fe_17_a_text_between_two_tags_goes_through_t(self):
        self.write(LIST, "export const OrderList = () => (\n  <>\n    <h1>Your orders</h1>\n    <p>\n      No order yet.\n    </p>\n    <b>{t(\"order.total\")}</b>\n"
                         "    <i>×</i>\n    <i>{count} / {total}</i>\n    {/* <p>A comment</p> */}\n  </>\n);\n"
                         "const f = (a: number): Map<string, number> => a > 2 ? g(a) : h<Row>(a);\n")
        self.write("src/ui/Title.tsx", "export const Title = () => <h1>Title</h1>;\n")   # no feature code
        literal = "a literal text `{}`: pass it through `t()` (FE-17)"
        self.assert_fails(f"{LIST}:3: " + literal.format("Your orders"), f"{LIST}:5: " + literal.format("No order yet."))

    def locales(self, **languages):
        for language, keys in languages.items():
            self.write(f"src/infra/i18n/locales/{language}.json", json.dumps(keys, indent=2) + "\n")

    def test_fe_18_every_language_has_the_same_keys(self):
        self.write(HOOK, 't("order.title");\nt("order.count", { count });\nt("order.empty");\n')
        self.locales(en={"order": {"title": "Orders", "count_one": "1", "count_other": "n", "empty": "None"}},
                     fr={"order": {"title": "Commandes", "count_one": "1", "count_many": "n", "count_other": "n"}})
        self.assert_fails("src/infra/i18n/locales/fr.json:1: `order.empty` is missing here, and another language has it (FE-18)")

    def test_fe_18_a_key_is_used(self):
        self.write(HOOK, 't("order.title");\nt(`order.status.${status}`);\nt(`${kind}.added`);\nt("order.steps", { returnObjects: true });\n'
                         't("orders:order.named");\nt("order.field_" + name);\nt("order.greet", { context: "late" });\n')
        self.write("src/features/order/order_form/useForm.ts", 'const { t } = useTranslation("orders", { keyPrefix: "form" });\nt("save");\n')
        self.write(SERVICE, 'const KEY: &str = "order.from_backend";\n')
        self.write("src/features/order/order_list/useOrderList.test.ts", 't("order.only_tested");\n')
        self.locales(en={"order": {"title": "a", "status": {"open": "a"}, "steps": {"one": {"text": "a"}}, "named": "a", "field_name": "a", "greet_late": "a",
                                   "from_backend": "a", "only_tested": "a", "gone": "a"}, "stock": {"added": "a"}, "form": {"save": "a", "gone": "b"}})
        unused = "src/infra/i18n/locales/en.json:{}: nothing uses `{}`: delete it from every language (FE-18)"
        self.assert_fails(unused.format(16, "order.only_tested"), unused.format(17, "order.gone"), unused.format(24, "form.gone"))

    def test_fe_18_reads_a_folder_per_language_and_keeps_what_the_base_has(self):
        folder = "src/i18n/locales/"
        self.on_main(folder + "en/order.json", '{"gone": "a", "title": "b"}\n')
        self.write(HOOK, 't("title");\n')
        self.assertIn("1 places kept", self.assert_passes())
        self.write(folder + "fr/order.json", '{"title": "b"}\n')
        self.write(folder + "fr/stock.json", "no json")
        self.assert_fails(f"{folder}fr/order.json:1: `gone` is missing here, and another language has it (FE-18)")

    def test_a_change_that_leaves_a_key_with_no_use_fails(self):
        self.locales(en={"order": {"title": "a"}})
        self.on_main(HOOK, 't("order.title");\n')
        self.assert_passes()
        self.write(HOOK, "export {};\n")
        self.assert_fails("src/infra/i18n/locales/en.json:3: nothing uses `order.title`: delete it from every language (FE-18)")

    def test_fe_22_a_colour_is_a_token(self):
        self.write(LIST, 'const a = "#ff0000";\nconst b = "bg-red-100 text-primary-60 text-neutral-60";\nconst c = "rgba(0, 0, 0, 0.5)";\n'
                         'const d = "w-[#abc] text-[#abcdef]";\n// #ff0000\nconst e = "see #864";\nconst f = "text-white #section";\n'
                         "const g = <p style={{ left: place.left }} />;\nconst h = <p style={{ color: \"red\", width: 3 }} />;\nconst i = `flex\n  hover:bg-sky-50/20\n`;\n")
        raw, fixed = "`{}` is a raw colour: use the design system's token (FE-22)", "a `style` whose values never change: use the design system's classes (FE-22)"
        self.assert_fails(f"{LIST}:1: " + raw.format("#ff0000"), f"{LIST}:2: " + raw.format("bg-red-100"), f"{LIST}:3: " + raw.format("rgba("),
                          f"{LIST}:4: " + raw.format("#abc"), f"{LIST}:4: " + raw.format("#abcdef"), f"{LIST}:11: " + raw.format("bg-sky-50"), f"{LIST}:9: {fixed}")

    def test_the_e2e_rules(self):
        test, helper = "e2e/order/order.test.ts", "e2e/helpers/react.ts"
        self.write(test, 'await $("button=Save").click();\nawait $(\'[aria-label="Close"]\').click();\nawait $(`td=${NAME}`).click();\n'
                         'await $("button[type=\\"submit\\"][form=\\"order-form\\"]").click();\nawait input.setValue("a");\nawait browser.url("/");\n'
                         "await browser.pause(500);\nawait row.waitForDisplayed();\nawait row.waitForDisplayed({ timeout: 5000 });\n"
                         "await browser.waitUntil(async () => (await rows()).length > 1, {\n  timeout: 5000,\n});\n"
                         "await browser.waitUntil(async () => shown(1));\nawait browser.waitUntil(shown, LONG);\nawait row.waitForExist(WAIT);\n"
                         '// browser.url("/")\nawait $("//button[text()=\'Save\']").click();\n'
                         'await browser.waitUntil(shown, { timeoutMsg: "no timeout" });\nawait browser.waitUntil(shown);\n')
        self.write(helper, "await browser.pause(50);\nawait element.setValue(text);\n")
        text = "an element is found by its text or its `aria-label`, which change with the language: use its `id` (EE-1)"
        value = "`setValue()` does not reach React's state: fill the input through the project's helper (EE-2)"
        self.assert_fails(
            f"{helper}:2: {value}", f"{test}:1: {text}", f"{test}:2: {text}", f"{test}:17: {text}", f"{test}:5: {value}",
            f"{test}:6: `browser.url()` breaks the loaded window: navigate by clicking (EE-3)",
            f"{test}:7: a test waits for a time, not for a state: wait for what it expects, with a timeout (EE-5)",
            f"{test}:8: `waitForDisplayed` states no `timeout` (EE-5)", f"{test}:13: `waitUntil` states no `timeout` (EE-5)",
            f"{test}:18: `waitUntil` states no `timeout` (EE-5)", f"{test}:19: `waitUntil` states no `timeout` (EE-5)")

    def test_fe_8_a_gateway_never_throws(self):
        self.write("src/features/order/gateway.ts", 'import { commands } from "@/bindings";\n\n'
                   "export const listOrders = async () => {\n  const result = await commands.listOrders();\n"
                   '  if (result.status === "error") throw new Error(result.error.code);\n  return result.data;\n};\n'
                   'const label = "never throw here";\n')
        self.write("src/features/order/orderGateway.ts", "export const one = () => {\n  throw new Error();\n};\n")
        self.write(HOOK, "export function useOrderList() {\n  throw new Error();\n}\n")                 # no gateway
        self.write("src/features/order/gateway.test.ts", "it('fails', () => {\n  throw new Error();\n});\n")   # a test
        self.assert_fails(
            "src/features/order/gateway.ts:5: a gateway throws: return the backend's `Result` unchanged (FE-8)",
            "src/features/order/orderGateway.ts:2: a gateway throws: return the backend's `Result` unchanged (FE-8)")

    def test_fe_10_a_presenter_imports_neither_react_nor_the_translation_library(self):
        presenter = "src/features/order/shared/presenter.ts"
        self.write(presenter, 'import { useMemo } from "react";\nimport { useTranslation } from "react-i18next";\n'
                              'import type { Order } from "@/bindings";\nimport { reaction } from "./reactions";\n')
        self.write(HOOK, 'import { useState } from "react";\n\nexport function useOrderList() {}\n')   # no presenter
        self.assert_fails(
            f"{presenter}:1: a presenter imports `react`: return a value or a translation key, the component renders and translates (FE-10)",
            f"{presenter}:2: a presenter imports `react-i18next`: return a value or a translation key, the component renders and translates (FE-10)")

    def test_fe_20_a_submit_button_names_its_form(self):
        self.write(LIST, """export function OrderList(props) {
  return (
    <form id="order-list-form">
      <Button id="order-list-save" type="submit" form="order-list-form" />
      <Button id="order-list-apply" type="submit" />
      <Button
        id="order-list-send"
        type={"submit"}
      />
      <Button id="order-list-pass" type="submit" {...props} />
      <Button id="order-list-cancel" type="button" />
    </form>
  );
}
""")
        self.assert_fails(
            f"{LIST}:5: the submit `<Button>` names no form: add `form=\"<the form's id>\"` (FE-20)",
            f"{LIST}:6: the submit `<Button>` names no form: add `form=\"<the form's id>\"` (FE-20)")

    def test_be_33_the_domain_and_the_application_never_read_the_clock(self):
        order = "src-tauri/src/context/order/domain/order.rs"
        self.write(order, "pub fn is_late(due: DateTime<Utc>) -> bool {\n    due < Utc::now()\n}\n"
                          "// Utc::now()\n"
                          "#[cfg(test)]\nfn today() -> DateTime<Utc> {\n    Utc::now()\n}\n")
        self.write(SERVICE, "pub fn stamp() -> SystemTime {\n    SystemTime::now()\n}\n")
        self.write("src-tauri/src/context/order/infrastructure/clock.rs", "pub fn now() -> DateTime<Utc> {\n    Utc::now()\n}\n")   # where it belongs
        self.write("src-tauri/src/context/order/domain/order_tests.rs", "fn today() -> DateTime<Utc> {\n    Utc::now()\n}\n")        # a test file
        message = "`domain/` and `application/` never read the clock: take the time as a parameter or an injected clock (BE-33)"
        self.assert_fails(f"{SERVICE}:2: {message}", f"{order}:2: {message}")

    def test_be_33_knows_jiff_s_clock(self):
        """Daneel ticket #462."""
        calls = ("jiff::Zoned::now().date()", "jiff::ZonedDateTime::now().date()", "Timestamp::now()")
        self.write(SERVICE, "pub fn stamps() {\n" + "".join(f"    keep({call});\n" for call in calls) + "}\n")
        message = "`domain/` and `application/` never read the clock: take the time as a parameter or an injected clock (BE-33)"
        self.assert_fails(*(f"{SERVICE}:{line}: {message}" for line in (2, 3, 4)))

    def test_te_8_a_file_s_tests_are_in_a_sibling_file(self):
        order = "src-tauri/src/context/order/domain/order.rs"
        self.write(order, "pub struct Order;\n\n#[cfg(test)]\n#[allow(clippy::unwrap_used)]\nmod tests {\n    use super::*;\n}\n")
        self.write("src-tauri/src/context/order/domain/line.rs",
                   'pub struct Line;\n\n#[cfg(test)]\n#[path = "line_tests.rs"]\nmod tests;\n\n#[cfg(test)]\nfn sample() -> Line {\n    Line\n}\n')
        self.write("src-tauri/src/context/order/domain/line_tests.rs", "use super::*;\n\nmod grouped {\n}\n")
        self.assert_fails(f"{order}:5: " + INLINE.format("order"))

    def test_te_8_a_test_file_has_its_file_s_name_and_is_declared_last(self):
        folder = "src-tauri/src/context/order/domain/"
        module = '#[cfg(test)]\n#[path = "{}"]\nmod {};\n'
        self.write(folder + "line.rs", "pub struct Line;\n" + module.format("line_tests.rs", "tests") + module.format("line_split_tests.rs", "split"))
        self.write(folder + "mod.rs", "pub mod line;\n" + module.format("mod_tests.rs", "tests"))
        self.write(folder + "price.rs", "pub struct Price;\n" + module.format("price_test.rs", "tests"))
        self.write(folder + "total.rs", "pub struct Total;\n#[cfg(test)]\nmod tests;\n")
        self.write(folder + "tax.rs", "#[cfg(test)]\nmod test_support;\n" + module.format("tax_tests.rs", "tests") + "\n// the code\npub struct Tax;\n")
        self.write(folder + "unit.rs", 'pub struct Unit;\n#[path = "unit_tests.rs"]\n#[cfg(test)]\nmod tests;\n')
        self.write(folder + "vat.rs", 'pub struct Vat;\n#[path = "vat_test.rs"]\n#[cfg(test)]\nmod rates;\n')
        named = "the tests of `{0}.rs` are in `{0}_tests.rs` beside it, or `{0}_<subject>_tests.rs`, declared with `#[path]` (TE-8)"
        self.assert_fails(f"{folder}price.rs:4: " + named.format("price"),
                          f"{folder}tax.rs:5: a test file is declared at the end of its file, after the code (TE-8)",
                          f"{folder}total.rs:3: " + named.format("total"), f"{folder}vat.rs:4: " + named.format("vat"))

    def test_te_12_an_assertion_holds_no_unwrap(self):
        tests = "src-tauri/src/context/order/domain/order_tests.rs"
        flow = "src-tauri/tests/order_flow.rs"
        self.write(tests, "#[test]\nfn ord_s1_an_order_is_cancelled() {\n    let order = load().unwrap();\n"
                          "    assert_eq!(order.cancel().unwrap().status, Status::Cancelled);\n"
                          "    assert!(order.ship().is_err());\n"
                          '    assert_eq!(order.note, "never unwrap() here");\n'
                          "    assert!(order.lines().unwrap_or_default().is_empty());\n}\n")
        self.write(flow, '#[test]\nfn a_shipped_order_is_kept() {\n    assert!(find(1).expect("an order").shipped);\n}\n')
        several = "src-tauri/src/context/order/domain/refund_tests.rs"
        self.write(several, "fn a_refund_is_refused<'a>() {\n    assert_eq!(\n        to_value(refund())\n            .unwrap(),\n        json!({})\n    );\n"
                            "    assert_eq!(\n        refused.unwrap_err(),\n        Refusal::Late\n    );\n"
                            "    assert!(matches!(\n        refund, // never unwrap() here\n        Ok(_)\n    ));\n    let order = load().unwrap();\n"
                            '    assert_eq!(text, r#"a ( "quoted" .unwrap()"#);\n    let other = load().unwrap();\n'
                            "    assert_eq!(sign, '(');\n    let last = load().expect(\"one\");\n}\n")
        message = "an `unwrap()` or an `expect()` inside an assertion: bind the value on the line before (TE-12)"
        self.assert_fails(f"{tests}:4: {message}", f"{several}:2: {message}", f"{several}:7: {message}", f"{flow}:3: {message}")

    def test_te_16_a_before_each_takes_a_block_body(self):
        test = "src/features/order/order_list/OrderList.test.tsx"
        self.write(test, "beforeEach(() => vi.clearAllMocks());\n"
                         "beforeEach(() => {\n  vi.clearAllMocks();\n});\n"
                         "beforeEach(async () =>\n  reset());\n"
                         "beforeEach(async () =>\n{\n  await reset();\n});\n"
                         "// beforeEach(() => vi.clearAllMocks());\n"
                         "afterEach(() => cleanup());\n")
        self.write(HOOK, "beforeEach(() => vi.clearAllMocks());\n")   # no test file
        message = "`beforeEach` returns its expression, which Vitest runs as a teardown: give it a block body (TE-16)"
        self.assert_fails(f"{test}:1: {message}", f"{test}:5: {message}")

    def test_te_14_a_test_mocks_no_ui_component(self):
        test = "src/features/order/order_list/OrderList.test.tsx"
        self.write(test, 'vi.mock("../../gateway");\nvi.mock("@/ui/components/field/ComboboxField", () => ({}));\n'
                         'vi.mock("../../../ui/components/modal/Dialog");\nvi.mock("@/ui/components/snackbar/snackbarStore");\n'
                         'vi.mock("@/ui/format/formatters");\nvi.mock("@/ui/components/snackbar/SnackbarStore");\n'
                         '// vi.mock("@/ui/components/Button");\n')
        self.write(HOOK, 'vi.mock("@/ui/components/Button");\n')                                          # no test file
        self.assert_fails(
            f"{test}:2: a test mocks the `ui/` component `ComboboxField`: render the real one, mock the gateway (TE-14)",
            f"{test}:3: a test mocks the `ui/` component `Dialog`: render the real one, mock the gateway (TE-14)")

    def test_te_14_a_test_mocks_no_ui_folder_that_holds_a_component(self):
        """Daneel ticket #251: a mock of a folder, or of its barrel, replaces every component it exports."""
        self.write("src/ui/components/button/Button.tsx", "export const Button = () => null;\n")
        self.write("src/ui/components/snackbar/Snackbar.tsx", "export const Snackbar = () => null;\n")
        self.write("src/ui/components/snackbar/toastService.ts", "export const toastService = {};\n")
        self.write("src/ui/hooks/useDebounce.ts", "export const useDebounce = () => 0;\n")
        self.write("src/ui/components/button/Button.test.tsx", "test('a', () => {});\n")   # a test is no component
        self.write("src/ui/format/Money.test.tsx", "test('a', () => {});\n")
        test = "src/features/order/order_list/OrderList.test.tsx"
        self.write(test, 'vi.mock("@/ui/components");\nvi.mock("@/ui/components/button", () => ({}));\n'
                         'vi.mock("../../../ui/components/snackbar/index");\nvi.mock("@/ui/components/snackbar/toastService");\n'
                         'vi.mock("@/ui/hooks");\nvi.mock("@/ui/format");\nvi.mock("@/ui");\nvi.mock("@/uix");\n')
        message = "and with it the components it holds: mock the one module the test replaces, render the real components (TE-14)"
        self.assert_fails(
            f"{test}:1: a test mocks the `ui/` folder `components`, {message}",
            f"{test}:2: a test mocks the `ui/` folder `button`, {message}",
            f"{test}:3: a test mocks the `ui/` folder `snackbar`, {message}",
            f"{test}:7: a test mocks the `ui/` folder `ui`, {message}")

    def test_the_rules_that_name_this_script_are_the_rules_it_checks(self):
        import re
        named = set()
        for doc in sorted((APP / "rules").glob("*.md")):
            for rule, text in re.findall(r"^- \*\*([A-Z]{2}-\d+)\*\* (.*?)(?=^- \*\*|^## |\Z)", doc.read_text(encoding="utf-8"), re.M | re.S):
                if re.search(r"\(arch-check\b", text):
                    named.add(rule)
        checked = set(re.findall(r'"([A-Z]{2}-\d+)": [a-z]{2}_\d+', SCRIPT.read_text(encoding="utf-8")))
        self.assertEqual(sorted(named), sorted(checked))

    def test_the_components_that_take_an_id_are_the_base_s_setting(self):
        self.settings(components=["OrderField"])
        self.write(LIST, "export const OrderList = () => (\n  <>\n    <OrderField />\n    <Button />\n  </>\n);\n")
        self.assert_fails(f"{LIST}:3: `<OrderField>` has no `id` (FE-19)", f"{LIST}: {CHANGED}")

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
        self.assertEqual([line.split(":")[0] for line in result.stdout.splitlines()], ["size-check", "arch-check", "infra-check", "security-check"])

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
        for script in (SCRIPT, APP / "scripts/size-check.py", APP / "scripts/infra-check.py", APP / "scripts/security-check.py"):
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
        self.assertEqual(named, ["arch-check.py", "guides-check.py", "infra-check.py", "outline.py", "security-check.py", "size-check.py"])
        text = CHECKS.read_text(encoding="utf-8")
        for name in named:
            # These two share their reading and are reports: they fail nothing, so they are no check.
            (self.assertNotIn if name in ("outline.py", "guides-check.py") else self.assertIn)(f'"{name}"', text)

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

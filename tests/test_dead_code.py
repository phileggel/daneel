"""Tests for app's dead-code.py — the commands no frontend code calls and the Rust items
with no production caller — run with `python3 -m unittest discover -s tests`. Each test
works in a temporary git checkout of an invented project; the compiler is never run: its
answer is given as the JSON lines `cargo check` prints."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "plugins/app"
SCRIPT = APP / "scripts/dead-code.py"
SPEC = importlib.util.spec_from_file_location("dead_code", SCRIPT)
dead_code = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dead_code)

LIB = """//! An invented app.
#![deny(missing_docs)]
pub mod context;
pub mod shared;
mod app;
pub use app::run;
pub use context::order::OrderRepository;
pub use context::{
    order::Order,
    customer::Customer,
};
pub(crate) use shared::logger::BACKEND;
"""
BUILDER = """pub fn builder() -> Builder {
    Builder::new().commands(tauri_specta::collect_commands![
        context::order::api::place_order,
        // context::order::api::old_order,
        context::order::api::cancel_order,
        context::order::api::export_orders::<Csv, Vec<u8>>,
        app_version,
    ])
}
"""
MAIN = """use acme_lib::shared::logger::BACKEND as LOG;
use acme_lib::{
    run,
    shared::{bindings_path, self},
};
use acme_lib::tasks::Queue as Q;
fn main() {
    acme_lib::shared::database::open();
    acme_lib::shared::Clock::now();
    // acme_lib::shared::never();
    run();
}
"""


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def said(path, line, message, code="dead_code", level="warning"):
    """One line of `cargo check --message-format=json`."""
    return json.dumps({"reason": "compiler-message", "message": {
        "message": message, "level": level, "code": {"code": code} if code else None, "rendered": f"{level}: {message}",
        "spans": [{"file_name": path, "line_start": line, "is_primary": True}]}})


RUN = subprocess.run


def only_cargo(cargo):
    """`subprocess.run` with `cargo` answered by the test and git left as it is."""
    return lambda command, *args, **kwargs: (cargo if command[0] == "cargo" else RUN)(command, *args, **kwargs)


class DeadCode(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.write("src-tauri/Cargo.toml", '[package]\nname = "acme"\nversion = "1.0.0"\n\n[lib]\nname = "acme_lib"\n')
        self.write("src-tauri/src/lib.rs", LIB)
        self.write("src-tauri/src/main.rs", MAIN)
        self.write("src-tauri/src/shared/builder.rs", BUILDER)
        self.write("src/bindings.ts", 'TAURI_INVOKE("place_order"); TAURI_INVOKE("cancel_order"); TAURI_INVOKE("export_orders");\n')
        self.write("src/features/order/gateway.ts", "export const place = () => commands.placeOrder();\n")
        self.write("src/features/order/gateway.test.ts", "commands.cancelOrder();\n")
        self.write("src/__preview__/main.tsx", "commands.cancelOrder();\n")
        self.write("src/infra/version.ts", 'export const version = () => invoke<string>("app_version");\n')

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def run_script(self, *args, compiler=None):
        """The exit code, what is printed and what is said, the compiler's answer given."""
        cargo = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout="\n".join(compiler or []), stderr=""))
        out, err = [], []
        with mock.patch.object(dead_code, "project_root", return_value=self.repo), \
                mock.patch.object(dead_code.subprocess, "run", side_effect=only_cargo(cargo)), \
                mock.patch.object(dead_code.shutil, "which", return_value="/usr/bin/cargo"), \
                mock.patch.object(sys, "argv", ["dead-code.py", *args]), \
                mock.patch("builtins.print", side_effect=lambda *a, file=None, **_: (err if file else out).append(" ".join(map(str, a)))):
            code = dead_code.main()
        self.cargo = cargo
        return code, out, "\n".join(err)

    # ------------------------------------------------------------ commands

    def test_a_registered_command_no_production_frontend_file_calls_is_listed(self):
        code, out, err = self.run_script("--commands-only")
        self.assertEqual(code, 1)
        self.assertEqual(out, [
            "src-tauri/src/shared/builder.rs:5: command `cancel_order` is registered and no frontend code calls it",
            "src-tauri/src/shared/builder.rs:6: command `export_orders` is registered and no frontend code calls it"])
        self.assertIn("2 commands no frontend code calls, the compiler was not run", err)
        self.cargo.assert_not_called()

    def test_every_command_called_is_exit_0(self):
        self.write("src/features/order/gateway.ts", "commands.placeOrder(); commands?.cancelOrder(); commands.exportOrders();\n")
        self.assertEqual(self.run_script("--commands-only")[:2], (0, []))

    def test_generate_handler_is_read_as_collect_commands(self):
        self.write("src-tauri/src/shared/builder.rs", "fn run() { app.invoke_handler(tauri::generate_handler![place_order, ping]); }\n")
        code, out, _ = self.run_script("--commands-only")
        self.assertEqual(out, ["src-tauri/src/shared/builder.rs:1: command `ping` is registered and no frontend code calls it"])

    def test_a_command_the_project_keeps_is_not_listed(self):
        self.write(".claude/daneel.json", json.dumps({"dead-code": {"keep": {
            "cancel_order": "called from the tray menu", "export_orders": "called by a deep link"}}}))
        self.assertEqual(self.run_script("--commands-only")[:2], (0, []))

    # ------------------------------------------------------------ Rust

    def test_the_binaries_entries_are_read_and_cut_after_a_type(self):
        taken = dead_code.taken_by_the_binaries(self.repo / "src-tauri", "acme_lib")
        self.assertEqual(taken, {"run", "shared", "shared::logger::BACKEND", "shared::bindings_path", "shared::Clock",
                                 "tasks::Queue", "shared::database::open"})   # `as` inside a name is no alias
        self.assertEqual(dead_code.crate_name(self.repo / "src-tauri"), "acme_lib")
        self.write("src-tauri/Cargo.toml", '[package]\nname = "acme-app"\n')
        self.assertEqual(dead_code.crate_name(self.repo / "src-tauri"), "acme_app")

    def test_the_root_gets_private_modules_and_keeps_public_what_the_binaries_take(self):
        root = dead_code.private_root(LIB, {"run", "shared::logger::BACKEND", "shared::Clock", "other::thing"})
        self.assertIn("\nmod context;\nmod shared;\nmod app;\n", root)
        self.assertIn("\npub use app::run;\n", root)                               # a binary takes it
        self.assertIn("\npub(crate) use context::order::OrderRepository;\n", root)  # only a test did
        self.assertIn("\npub(crate) use context::{\n    order::Order,\n    customer::Customer,\n};\n", root)   # over several lines
        self.assertIn("pub mod dead_code_entries {\n    pub use crate::shared::Clock;\n    pub use crate::shared::logger::BACKEND;\n}\n", root)
        self.assertNotIn("other::thing", root)                                     # no module of the root
        self.assertIn("\nmod context;\npub mod shared;\n", dead_code.private_root(LIB, {"run", "shared"}))   # taken whole
        self.assertIn("#[allow(unused_imports, missing_docs)]", root)

    def test_the_commands_no_frontend_calls_leave_the_registered_list(self):
        left = dead_code.without_commands(BUILDER, {"cancel_order", "export_orders"})
        self.assertIn("context::order::api::place_order,", left)
        self.assertIn("app_version,", left)
        self.assertNotIn("api::cancel_order", left)
        self.assertNotIn("export_orders", left)
        self.assertNotIn("Vec<u8>", left)                # the whole entry left, its second type too
        self.assertEqual(left.count("["), left.count("]"))

    def test_the_compiler_runs_on_a_copy_with_private_modules_and_its_dead_code_is_listed(self):
        seen = {}

        def cargo(command, cwd, env, **_):
            seen["command"], seen["cwd"], seen["target"] = command, Path(cwd), env["CARGO_TARGET_DIR"]
            seen["root"] = (Path(cwd) / "src/lib.rs").read_text()
            seen["builder"] = (Path(cwd) / "src/shared/builder.rs").read_text()
            seen["beside"] = sorted(entry.name for entry in Path(cwd).parent.iterdir())
            lines = [said("src/context/order/service.rs", 40, "method `find_by_customer` is never used"),
                     said("src/context/order/api.rs", 12, "function `cancel_order` is never used"),      # the command, listed above
                     said("src/context/order/domain.rs", 9, "associated function `with_id` is never used"),
                     said("src/lib.rs", 3, "unused import: `x`", code="unused_imports"),
                     said("src/lib.rs", 2, "missing documentation for a module", code="missing_docs", level="error"),
                     "not json"]
            return subprocess.CompletedProcess(command, 101, stdout="\n".join(lines), stderr="")

        self.write(".claude/daneel.json", json.dumps({"dead-code": {"keep": {"with_id": "the integration tests build with it"},
                                                                   "cargo": ["--no-default-features"]}}))
        with mock.patch.object(dead_code, "project_root", return_value=self.repo), \
                mock.patch.object(dead_code.subprocess, "run", side_effect=only_cargo(cargo)), \
                mock.patch.object(dead_code.shutil, "which", return_value="/usr/bin/cargo"), \
                mock.patch.object(sys, "argv", ["dead-code.py"]), mock.patch("builtins.print") as printed:
            code = dead_code.main()
        lines = [call.args[0] for call in printed.call_args_list]
        self.assertEqual(code, 1)
        self.assertEqual(lines[2], "src-tauri/src/context/order/service.rs:40: method `find_by_customer` is never used")
        self.assertEqual(len(lines), 4)   # two commands, one Rust item, the count
        self.assertIn("2 commands no frontend code calls, 1 Rust item with no production caller", lines[3])
        self.assertEqual(seen["command"], ["cargo", "check", "--lib", "--message-format=json", "--no-default-features"])
        self.assertEqual(seen["cwd"], self.repo / "src-tauri/target/dead-code/checkout/src-tauri")
        self.assertEqual(seen["target"], str(self.repo / "src-tauri/target/dead-code/target"))
        self.assertIn("\nmod context;\n", seen["root"])
        self.assertNotIn("cancel_order", seen["builder"])
        self.assertIn("src", seen["beside"])                                        # the frontend, by a link
        self.assertNotIn(".git", seen["beside"])
        self.assertIn("pub mod context;", (self.repo / "src-tauri/src/lib.rs").read_text())   # the checkout is not written
        self.assertFalse((self.repo / "src-tauri/target/dead-code/checkout").exists())

    def test_a_build_that_fails_is_exit_2_with_the_compiler_s_words(self):
        code, out, err = self.run_script(compiler=[said("src/lib.rs", 4, "unresolved import `shared::gone`", code="E0432", level="error")])
        self.assertEqual((code, out), (2, []))
        self.assertIn("`cargo check --lib` fails on the copy with private modules (1 errors)", err)
        self.assertIn("unresolved import `shared::gone`", err)

    # ------------------------------------------------------------ what stops it

    def test_a_setting_no_piece_reads_is_refused(self):
        self.write(".claude/daneel.json", json.dumps({"dead-code": {"keeps": {}}}))
        code, _, err = self.run_script("--commands-only")
        self.assertEqual(code, 2)
        self.assertIn("unknown dead-code settings", err)
        self.assertIn("keeps", err)

    def test_a_kept_item_gives_its_reason(self):
        self.write(".claude/daneel.json", json.dumps({"dead-code": {"keep": {"with_id": ""}}}))
        code, _, err = self.run_script("--commands-only")
        self.assertEqual(code, 2)
        self.assertIn("dead-code.keep", err)

    def test_a_checkout_with_no_crate_is_exit_2(self):
        import shutil
        shutil.rmtree(self.repo / "src-tauri")
        code, _, err = self.run_script("--commands-only")
        self.assertEqual(code, 2)
        self.assertIn("no src-tauri/ in this checkout", err)


if __name__ == "__main__":
    unittest.main()

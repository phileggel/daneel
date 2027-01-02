"""Tests for app's sql-check.py — what a script can decide about a SQLite migration — run
with `python3 -m unittest discover -s tests`. Each test works in a temporary git checkout
of an invented project."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/app/scripts/sql-check.py"
CLEAN = """-- Orders and their lines; a BOOLEAN here is a comment's word.
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY NOT NULL,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    placed_on TEXT NOT NULL DEFAULT 'DATE; VARCHAR(10)',
    paid INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
"""
ONE = "migrations/0001_orders.sql"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


class SqlCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "project"
        (self.repo / "migrations").mkdir(parents=True)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.write("README.md", "an invented project\n")
        self.commit("start")
        git(self.repo, "checkout", "-q", "-b", "feat/1-orders")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def run_script(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True, check=False)

    def check(self, sql, path=ONE):
        self.write(path, sql)
        result = self.run_script(path)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_a_migration_with_nothing_to_report_says_so(self):
        """A comment's and a quoted string's words are not SQL; an indexed foreign key is fine."""
        self.assertEqual(self.check(CLEAN), "No finding.\n")

    def test_a_required_column_that_may_be_null_is_a_warning(self):
        out = self.check("CREATE TABLE IF NOT EXISTS a (\n    id TEXT PRIMARY KEY,\n    name TEXT,\n    created_at TEXT NOT NULL,\n    status TEXT DEFAULT 'new',\n    note TEXT\n);\n")
        self.assertEqual(out, f"{ONE}\n- 🟡 line 3 — `a.name` may be null: `NOT NULL`\n- 🟡 line 5 — `a.status` may be null: `NOT NULL`\n")

    def test_an_added_column_is_read_for_it_too(self):
        out = self.check("ALTER TABLE a ADD COLUMN status TEXT;\nALTER TABLE a ADD COLUMN name TEXT NOT NULL DEFAULT '';\n")
        self.assertEqual(out, f"{ONE}\n- 🟡 line 1 — `a.status` may be null: `NOT NULL`\n")

    def test_a_data_change_with_no_way_back_says_so(self):
        loses = "- 🟡 line {} — `{}` on `orders` loses what it held, and no `-- IRREVERSIBLE: <reason>` comment\n"
        add = "ALTER TABLE orders ADD COLUMN total INTEGER;\n"
        for sql, kind in (("UPDATE orders SET paid = 1, total = 0 WHERE id = 'a';", "UPDATE"), ("DELETE FROM orders WHERE paid = 0;", "DELETE"),
                          ("WITH old AS (SELECT id FROM orders) DELETE FROM orders;", "DELETE"), ("UPDATE orders SET paid = CASE WHEN paid IS NULL THEN 0 ELSE 1 END;", "UPDATE"),
                          ("UPDATE orders SET paid = (SELECT 1 WHERE paid IS NULL);", "UPDATE"), ("UPDATE orders SET paid = 0 WHERE paid IS NULL OR id = 'a';", "UPDATE"),
                          ("UPDATE orders SET total = (SELECT SUM(x) FROM lines WHERE y = 1), paid = 0;", "UPDATE"),
                          ("DELETE FROM orders WHERE paid = 0;\nCREATE TABLE IF NOT EXISTS n (id TEXT PRIMARY KEY);\nDROP TABLE old_lines;\nALTER TABLE n RENAME TO orders;", "DELETE"),
                          ("UPDATE orders SET paid = 0 WHERE NOT (paid IS NULL);", "UPDATE"), ("UPDATE orders SET paid = 0 WHERE NOT paid IS NULL;", "UPDATE"),
                          ("UPDATE orders SET paid = 0 WHERE id IN (SELECT id FROM refunds WHERE paid IS NULL);", "UPDATE"),
                          ("UPDATE OR IGNORE \"orders\" SET (total, paid) = (1, 2);", "UPDATE")):
            with self.subTest(sql):
                self.assertEqual(self.check(add + sql + "\n").split("\nTo judge")[0], f"{ONE}\n" + loses.format(2, kind))
                self.assertEqual(self.check("-- IRREVERSIBLE: paid twice\n" + add + sql + "\n"), "No finding.\n")
        for sql in ("UPDATE orders SET total = (SELECT 1 WHERE paid = 1);", "UPDATE orders SET paid = 0 WHERE paid IS NULL;",
                    "UPDATE orders SET paid = 0 WHERE id IS NOT NULL AND paid IS NULL;",
                    "CREATE TABLE IF NOT EXISTS b (id TEXT PRIMARY KEY);\nDELETE FROM b;",
                    "CREATE TABLE IF NOT EXISTS n (id TEXT PRIMARY KEY);\nALTER TABLE n RENAME TO b;\nDELETE FROM b;"):
            with self.subTest(sql):
                self.assertEqual(self.check(add + sql + "\n"), "No finding.\n")

    def test_a_table_or_an_index_without_if_not_exists_is_a_warning(self):
        out = self.check(CLEAN.replace("TABLE IF NOT EXISTS", "TABLE").replace("INDEX IF NOT EXISTS", "INDEX"))
        self.assertEqual(out, f"{ONE}\n- 🟡 line 2 — `CREATE TABLE orders` without `IF NOT EXISTS`\n"
                              "- 🟡 line 8 — `CREATE INDEX` without `IF NOT EXISTS`\n")

    def test_a_foreign_key_with_no_index_in_the_migration_is_a_warning(self):
        out = self.check(CLEAN.replace("CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);\n", ""))
        self.assertEqual(out, f"{ONE}\n- 🟡 line 4 — `orders.customer_id` references a table and has no index in this migration\n")

    def test_a_table_level_foreign_key_and_an_added_column_are_read_too(self):
        out = self.check("CREATE TABLE IF NOT EXISTS lines (\n    id TEXT PRIMARY KEY,\n    order_id TEXT NOT NULL,\n"
                         "    FOREIGN KEY (order_id) REFERENCES orders(id)\n);\n"
                         "ALTER TABLE lines ADD COLUMN product_id TEXT REFERENCES products(id);\n")
        self.assertIn("- 🟡 line 4 — `lines.order_id` references a table", out)
        self.assertIn("- 🟡 line 6 — `lines.product_id` references a table", out)

    def test_a_key_a_unique_column_and_the_first_of_a_composite_are_indexed(self):
        out = self.check("CREATE TABLE IF NOT EXISTS stock (\n    product_id TEXT NOT NULL REFERENCES products(id),\n"
                         "    depot_id TEXT NOT NULL REFERENCES depots(id),\n    code TEXT UNIQUE REFERENCES codes(id),\n"
                         "    PRIMARY KEY (product_id, depot_id)\n);\n")
        self.assertEqual(out.split("\n\nTo judge:")[0], f"{ONE}\n- 🟡 line 3 — `stock.depot_id` references a table and has no index in this migration")

    def test_an_index_on_the_name_a_rebuilt_table_takes_counts(self):
        """SQLite's rebuild: the new table is made, filled, renamed, then indexed under its final name."""
        out = self.check("CREATE TABLE IF NOT EXISTS orders_new (\n    id TEXT PRIMARY KEY,\n    customer_id TEXT REFERENCES customers(id)\n);\n"
                         "INSERT INTO orders_new SELECT * FROM orders;\nDROP TABLE orders;\n-- IRREVERSIBLE: the old column is gone\n"
                         "ALTER TABLE orders_new RENAME TO orders;\nCREATE INDEX IF NOT EXISTS idx_orders_customer ON orders (customer_id);\n")
        self.assertEqual(out, "No finding.\n")

    REBUILD = ("-- no-transaction\nPRAGMA foreign_keys = OFF;\nBEGIN;\nCREATE TABLE orders_new (\n    id TEXT PRIMARY KEY\n);\n"
               "INSERT INTO orders_new SELECT id FROM orders;\nDROP TABLE orders; -- IRREVERSIBLE: the old column is gone\n"
               "ALTER TABLE orders_new RENAME TO orders;\nCOMMIT;\nPRAGMA foreign_keys = ON;\n")

    def test_the_rebuild_sqlite_prescribes_is_no_finding(self):
        """Daneel ticket #466."""
        self.assertEqual(self.check(self.REBUILD), "No finding.\n")

    def test_another_statement_outside_the_transaction_is_critical(self):
        self.assertEqual(self.check(self.REBUILD + "DELETE FROM carts;\n"),
                         f"{ONE}\n- 🔴 line 12 — 3 statements of a `-- no-transaction` migration are outside its own `BEGIN; … COMMIT;`\n")
        self.assertIn("🔴 line 2 — 2 statements", self.check("-- no-transaction\nDELETE FROM carts;\nDELETE FROM orders;\n"))

    def test_one_statement_alone_or_a_migration_sqlx_wraps_is_not(self):
        self.assertEqual(self.check("-- no-transaction\nVACUUM;\n"), "No finding.\n")
        self.assertEqual(self.check("-- IRREVERSIBLE: old carts\nDELETE FROM carts;\nDELETE FROM orders;\n"), "No finding.\n")

    def test_only_a_table_created_then_renamed_in_its_transaction_goes_without_if_not_exists(self):
        table = "CREATE TABLE {} (\n    id TEXT PRIMARY KEY\n);\n"
        for name, sql in (("orders", "ALTER TABLE orders RENAME TO orders_old;\n" + table.format("orders")),
                          ("carts", self.REBUILD.replace("COMMIT;", table.format("carts") + "COMMIT;")),
                          ("orders_new", "-- no-transaction\n" + table.format("orders_new")
                                         + "BEGIN;\nALTER TABLE orders_new RENAME TO orders;\nCOMMIT;\n"),
                          ("orders_new", "-- no-transaction\nBEGIN;\n" + table.format("orders_new")
                                         + "COMMIT;\nBEGIN;\nALTER TABLE orders_new RENAME TO orders;\nCOMMIT;\n")):
            with self.subTest(name=name):
                self.assertIn(f"`CREATE TABLE {name}` without `IF NOT EXISTS`", self.check(sql))

    def test_the_types_sqlite_reads_as_numeric_are_warnings_and_varchar_a_suggestion(self):
        out = self.check("CREATE TABLE IF NOT EXISTS parcels (\n    id TEXT PRIMARY KEY,\n    sent BOOLEAN NOT NULL,\n    sent_on DATETIME,\n"
                         "    \"date\" TEXT,\n    label VARCHAR(40),\n    weight BIGINT\n);\nALTER TABLE parcels ADD due DATE;\n")
        self.assertEqual(out, f"{ONE}\n- 🟡 line 3 — `parcels.sent` is `BOOLEAN` (NUMERIC affinity: `INTEGER` 0/1)\n"
                              "- 🟡 line 4 — `parcels.sent_on` is `DATETIME` (NUMERIC affinity: `TEXT` ISO-8601)\n"
                              "- 🔵 line 6 — `parcels.label` is `VARCHAR(40)` (the length is ignored: `TEXT`)\n"
                              "- 🟡 line 9 — `parcels.due` is `DATE` (NUMERIC affinity: `TEXT` ISO-8601)\n")

    def test_a_table_without_a_key_is_critical_and_another_key_is_left_to_judge(self):
        out = self.check("CREATE TABLE IF NOT EXISTS notes (\n    body TEXT NOT NULL\n);\n"
                         "CREATE TABLE IF NOT EXISTS tags (\n    name TEXT PRIMARY KEY NOT NULL\n);\n"
                         "CREATE TABLE IF NOT EXISTS counters (\n    id INTEGER PRIMARY KEY AUTOINCREMENT\n);\n")
        self.assertEqual(out, f"{ONE}\n- 🔴 line 1 — `notes` has no primary key\n\nTo judge:\n{ONE}\n"
                              "- line 5 — `tags`'s key is `name TEXT PRIMARY KEY NOT NULL`, not `id TEXT PRIMARY KEY`\n"
                              "- line 8 — `counters`'s key is `id INTEGER PRIMARY KEY AUTOINCREMENT`, not `id TEXT PRIMARY KEY`\n")

    def test_a_temporary_table_and_a_table_made_from_a_select_have_no_column_read(self):
        out = self.check("CREATE TEMP TABLE moving (sent BOOLEAN);\nCREATE TABLE IF NOT EXISTS orders_backup AS SELECT * FROM orders;\n")
        self.assertEqual(out, "No finding.\n")

    def test_a_trigger_s_body_is_one_statement(self):
        out = self.check(CLEAN + "CREATE TRIGGER IF NOT EXISTS paid_once AFTER UPDATE ON orders BEGIN\n"
                                 "    UPDATE orders SET paid = 1 WHERE id = NEW.id;\n    SELECT 1;\nEND;\n"
                                 "CREATE INDEX idx_orders_paid ON orders(paid);\n")
        self.assertEqual(out, f"{ONE}\n- 🟡 line 13 — `CREATE INDEX` without `IF NOT EXISTS`\n")

    def test_a_destructive_statement_is_left_to_judge_unless_the_migration_says_irreversible(self):
        sql = "ALTER TABLE orders DROP COLUMN note;\nALTER TABLE orders RENAME COLUMN paid TO settled;\nDROP TABLE IF EXISTS carts;\n"
        self.assertEqual(self.check(sql), f"No finding.\n\nTo judge:\n{ONE}\n"
                                          "- line 1 — `DROP COLUMN note`, and no `-- IRREVERSIBLE:` comment in the migration\n"
                                          "- line 2 — `RENAME COLUMN paid`, and no `-- IRREVERSIBLE:` comment in the migration\n"
                                          "- line 3 — `DROP TABLE IF EXISTS carts`, and no `-- IRREVERSIBLE:` comment in the migration\n")
        self.assertEqual(self.check("-- IRREVERSIBLE: carts were never used\n" + sql), "No finding.\n")

    def test_a_migration_main_has_and_the_branch_edits_is_a_decision_with_only_what_the_edit_brings(self):
        git(self.repo, "checkout", "-q", "main")
        self.write(ONE, CLEAN.replace("INDEX IF NOT EXISTS", "INDEX"))
        self.commit("the first migration")
        git(self.repo, "checkout", "-q", "feat/1-orders")
        git(self.repo, "merge", "-q", "main")
        self.assertEqual(self.run_script(ONE).stdout, f"{ONE}\n- 🟡 line 8 — `CREATE INDEX` without `IF NOT EXISTS`\n")
        out = self.check(CLEAN.replace("INDEX IF NOT EXISTS", "INDEX").replace("paid INTEGER", "paid BOOLEAN"))
        self.assertEqual(out, f"{ONE}\n- 🔴 `[DECISION]` a migration `main` already has, edited: fix forward with a new one\n"
                              "- 🟡 line 6 — `orders.paid` is `BOOLEAN` (NUMERIC affinity: `INTEGER` 0/1)\n")
        self.commit("the edit, committed")
        self.assertIn("`[DECISION]`", self.run_script(ONE).stdout)

    def test_a_finding_main_had_is_not_the_edit_s_when_lines_above_it_move(self):
        git(self.repo, "checkout", "-q", "main")
        self.write(ONE, CLEAN.replace("INDEX IF NOT EXISTS", "INDEX") + "DROP TABLE carts;\n")
        self.commit("the first migration")
        git(self.repo, "checkout", "-q", "feat/1-orders")
        git(self.repo, "merge", "-q", "main")
        out = self.check("-- a note\n\n" + CLEAN.replace("INDEX IF NOT EXISTS", "INDEX") + "DROP TABLE carts;\nCREATE INDEX idx_two ON orders(paid);\n")
        self.assertEqual(out, f"{ONE}\n- 🔴 `[DECISION]` a migration `main` already has, edited: fix forward with a new one\n"
                              "- 🟡 line 12 — `CREATE INDEX` without `IF NOT EXISTS`\n")

    def test_several_migrations_are_read_and_a_deleted_one_is_skipped(self):
        self.write("migrations/0002_lines.sql", "CREATE TABLE lines (id TEXT PRIMARY KEY);\n")
        out = self.run_script(ONE, "migrations/0002_lines.sql")
        self.assertEqual(out.stdout, "migrations/0002_lines.sql\n- 🟡 line 1 — `CREATE TABLE lines` without `IF NOT EXISTS`\n")

    def test_no_path_or_an_option_is_a_usage_error_and_nothing_is_written(self):
        self.assertEqual(self.run_script().returncode, 2)
        self.assertEqual(self.run_script("--output=x", ONE).returncode, 2)
        self.check(CLEAN)
        self.assertEqual(git(self.repo, "status", "--short"), f"?? {ONE.split('/')[0]}/\n")

    def test_a_project_that_is_no_git_checkout_is_still_read(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "0001.sql"
            file.write_text("CREATE TABLE t (id TEXT PRIMARY KEY);\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(file)], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertIn("without `IF NOT EXISTS`", result.stdout)


if __name__ == "__main__":
    unittest.main()

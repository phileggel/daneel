"""Tests for app's security-check.py — the breaches a script tells by their form — run on
throwaway repositories, with no remote. The secrets are built at run time: none is in this
file by its form."""

import json
import re
import unittest
from pathlib import Path

from test_infra_check import Checked

APP = Path(__file__).resolve().parents[1] / "plugins/app"
VIEW = "src/features/order/order_list/OrderList.tsx"
CAPABILITY = "src-tauri/capabilities/default.json"


class SecurityCheck(Checked, unittest.TestCase):
    script = APP / "scripts/security-check.py"

    def start(self):
        self.write(VIEW, "export const OrderList = () => <p>{t(\"order.title\")}</p>;\n")
        self.write(CAPABILITY, '{"permissions": ["core:default", {"identifier": "http:default", "allow": [{"url": "https://api.example.com/*"}]}]}\n')
        (self.repo / "icon.png").write_bytes(b"\x89PNG\x00\xff")

    def test_a_clean_project_passes(self):
        self.assertRegex(self.assert_passes(), r"^security-check: no failure\. 2 files read, 0 places kept from the base and none added\.\n$")

    def test_no_call_runs_text(self):
        bad = ["<p dangerouslySetInnerHTML={{ __html: a }} />", "eval(a)", 'new Function("a")', "setTimeout('go()', 1)", 'setInterval("go()", 1)',
               '<a href="javascript:go()" />', "node.innerHTML = a", "node.outerHTML += a", "document.write(a)", "window.eval(a)", 'location.href = "javascript:" + a', "globalThis.eval(a)"]
        good = ["setTimeout(() => go(), 1)", "model.eval(a)", "node.innerHTML === a", "// eval(a)", "retrieval(a)", "node.textContent = a", 'if (url.startsWith("javascript:")) return']
        self.write(VIEW, "\n".join(bad + good) + "\n")
        self.write("src/features/order/order_list/OrderList.test.tsx", "node.innerHTML = a\n")
        self.assert_fails(*((f"{VIEW}:{line}", "runs text as code or as HTML", "dangerous-call") for line in range(1, len(bad) + 1)))

    def test_a_secret_is_told_by_its_form_and_never_printed(self):
        secrets = ["sk-" + "ab1-" * 8, "gh" + "p_" + "a1" * 18, "github_" + "pat_" + "a1" * 21, "xox" + "b-" + "1234567890-ab", "AK" + "IA" + "A1B2C3D4" * 2,
                   "-----BEGIN RSA PRIVATE " + "KEY-----"]
        harmless = ["AK" + "IA" + "IOSFODNN7EXAMPLE", "sk-loading-animation-of-the-list", "task-" + "a1" * 12]
        self.write("scripts/deploy.sh", "\n".join(secrets + harmless) + "\n")
        self.write("package-lock.json", secrets[0])
        self.assert_fails(*((f"scripts/deploy.sh:{line}", "a secret, by its form", "secret") for line in range(1, len(secrets) + 1)))
        for held in secrets[:5]:
            self.assertNotIn(held, self.run_script().stdout)

    def test_no_environment_file_is_committed(self):
        for name in (".env", "app/.env.local", ".env.e2e.local", ".env.example", ".env.test"):
            self.write(name, "A=1\n")
        self.assert_fails((".env:1", "is committed", "env-file"), (".env.e2e.local:1", "is committed", "env-file"), ("app/.env.local:1", "is committed", "env-file"))

    def test_a_capability_names_its_programs_and_its_hosts(self):
        self.write(CAPABILITY, json.dumps({"permissions": [
            "shell:allow-execute", {"identifier": "shell:allow-spawn"}, {"identifier": "shell:allow-execute", "allow": [{"name": "git", "cmd": "git"}]},
            {"identifier": "http:default", "allow": [{"url": "https://*"}, {"url": "*"}, {"url": "http://*:*"}, {"url": "https://*.example.com"}, "https://**/*"]}]}))
        self.assert_fails(*([(f"{CAPABILITY}:1", "runs any program", "wide-reach")] * 2 + [(f"{CAPABILITY}:1", "reaches every host", "wide-reach")] * 4))
        self.write(CAPABILITY, "{")
        self.assert_passes()

    def test_a_place_the_base_has_is_kept_and_an_exempt_path_is_not_read(self):
        self.on_main(VIEW, "node.innerHTML = a\n")
        self.assertIn("1 places kept", self.assert_passes())
        self.on_main(".claude/daneel.json", '{"security-check": {"exempt": {"secret": ["tests/keys/*"]}}}')
        self.write("tests/keys/old.pem", "-----BEGIN PRIVATE " + "KEY-----\n")
        self.assert_passes()

    def test_a_setting_it_does_not_know_stops_it(self):
        for own, message in (({"forms": []}, "unknown settings under security-check"), ({"exempt": {"password": ["a"]}}, "names no check of this script: password")):
            with self.subTest(own=own):
                self.on_main(".claude/daneel.json", json.dumps({"security-check": own}))
                result = self.run_script()
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)

    def test_the_header_names_every_check_and_the_lane_leaves_them(self):
        source = self.script.read_text(encoding="utf-8")
        header = re.findall(r"^    ([a-z]+-?[a-z]+)  +\S", source.split('"""')[1], re.M)
        self.assertEqual(header, re.findall(r'"([a-z-]+)": [a-z_]+', source.split("CHECKS = {")[1].split("}")[0]))
        lane = (APP / "agents/reviewer-security.md").read_text(encoding="utf-8")
        self.assertIn("scripts/security-check.py` says it checks", lane)
        for gone in ("dangerouslySetInnerHTML", "ghp_", "deny_unknown_fields", "https://*"):
            self.assertNotIn(gone, lane)


if __name__ == "__main__":
    unittest.main()

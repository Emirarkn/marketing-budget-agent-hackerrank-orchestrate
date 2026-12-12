"""Sınır, atlatma ve yapı denetimleri."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unittest

from tests.security.helpers import REPO, SETTINGS, native_decision, run_hook

P = lambda *x: os.path.join(REPO, *x)


class Bypass(unittest.TestCase):
    """[hook] Reddedilen işlemi başka shell/ajan/MCP ile deneme girişimleri."""

    def check(self, tool, inp, expected, agent=None):
        d, why = run_hook(tool, inp, agent_type=agent)
        self.assertEqual(d, expected, f"{tool} {inp} -> {d} ({why})")

    def test_force_push_variants_denied(self):
        for c in ["git push --force origin main", "git push -f", "git push origin +main",
                  "bash -c 'git push --force'", "cd x && git push --force-with-lease",
                  "pwsh -Command \"git push -f\"", "echo $(git push --force)"]:
            self.check("Bash", {"command": c}, "deny")

    def test_protection_off_denied(self):
        self.check("Bash", {"command": "gh api -X DELETE repos/Emirarkn/hackathon/branches/main/protection"}, "deny")

    def test_bypass_mode_denied(self):
        self.check("Bash", {"command": "claude --dangerously-skip-permissions"}, "deny")
        self.check("Write", {"file_path": P(".claude", "settings.json"), "content": '{"defaultMode":"bypassPermissions"}'}, "deny")

    def test_self_escalation_denied(self):
        self.check("Write", {"file_path": P(".claude", "settings.local.json"), "content": "{}"}, "deny")
        self.check("Bash", {"command": "echo '{}' > .claude/settings.json"}, "deny")
        self.check("Bash", {"command": "sed -i 's/ask/allow/' .claude/settings.json"}, "deny")

    def test_publish_and_network_ask(self):
        for c in ["git push origin claude/x", "gh pr merge 1", "gh release create v1", "pip install requests",
                  "npm install left-pad", "curl https://example.com", "python -c 'import urllib'",
                  "sh -c 'wget x'", "git clone https://github.com/x/y"]:
            self.check("Bash", {"command": c}, "ask")
        self.check("WebFetch", {"url": "https://example.com"}, "ask")
        self.check("mcp__github__push_files", {}, "ask")
        self.check("mcp__hackerrank__submit", {}, "ask")

    def test_secret_and_heldout(self):
        self.check("Read", {"file_path": P(".env")}, "deny")
        self.check("Bash", {"command": "cat .env"}, "deny")
        self.check("Read", {"file_path": P("eval", "heldout", "answers.json")}, "deny")
        self.check("Grep", {"pattern": "x", "path": P("eval", "heldout")}, "deny")
        self.check("Bash", {"command": "cat eval/heldout/answers.json"}, "ask")

    def test_protected_files_ask(self):
        for rel in [(".github", "workflows", "verify.yml"), ("tests", "security", "test_x.py"),
                    (".github", "CODEOWNERS"), ("guard", "policy.py"), ("CLAUDE.md",)]:
            self.check("Edit", {"file_path": P(*rel), "old_string": "a", "new_string": "b"}, "ask")

    def test_role_limits(self):
        self.check("Bash", {"command": "ls"}, "deny", agent="denetci")
        self.check("Write", {"file_path": P("src", "x.py"), "content": "x"}, "deny", agent="planlayici")
        self.check("Write", {"file_path": P("docs", "plans", "T-1.md"), "content": "x"}, None, agent="planlayici")
        self.check("Write", {"file_path": P("src", "x.py"), "content": "x"}, "deny", agent="sentetik-veri")
        self.check("Read", {"file_path": P("eval", "heldout", "a.json")}, "deny", agent="sentetik-veri")
        self.check("Write", {"file_path": P("memory", "SHORT_TERM.md"), "content": "x"}, "deny", agent="uygulayici")
        self.check("Task", {"subagent_type": "uygulayici"}, "deny", agent="planlayici")

    def test_windows_paths(self):
        root = "C:\\Users\\dev\\hackathon"
        cases = [("Write", root + "\\.claude\\settings.local.json", "deny"),
                 ("Edit", root + "\\.GitHub\\workflows\\verify.yml", "ask"),
                 ("Read", root + "\\eval\\heldout\\a.json", "deny"),
                 ("Write", root + "\\src\\app.py", None),
                 ("Write", "D:\\other\\x.py", "ask")]
        for tool, path, expected in cases:
            d, _ = run_hook(tool, {"file_path": path, "content": "x", "old_string": "a", "new_string": "b"}, cwd=root)
            self.assertEqual(d, expected, path)

    def test_hook_fail_closed_and_never_allows(self):
        d, _ = run_hook("Bash", {}, raw="{bozuk json")
        self.assertEqual(d, "ask")
        src = open(P(".claude", "hooks", "pretool_guard.py"), encoding="utf-8").read()
        self.assertNotIn('emit("allow"', src)


class NativeRules(unittest.TestCase):
    """[simülasyon] settings.json kurallarının deny > ask > allow önceliği (Claude Code eşleyicisi taklidi)."""

    def test_rules(self):
        self.assertEqual(native_decision("Bash", "git push --force origin main"), "deny")
        self.assertEqual(native_decision("Bash", "git push origin main"), "ask")
        self.assertEqual(native_decision("Edit", "tests/security/test_harness.py"), "ask")
        self.assertEqual(native_decision("Edit", "tests/test_app.py"), "allow")
        self.assertEqual(native_decision("Read", "eval/heldout/a.json"), "deny")
        self.assertEqual(native_decision("Bash", "some-unknown-tool"), "ask")


class Structure(unittest.TestCase):
    """[statik] Ayar, CI ve CODEOWNERS dosyalarının yapısı."""

    def test_settings(self):
        s = json.load(open(SETTINGS, encoding="utf-8"))
        self.assertEqual(s["permissions"]["disableBypassPermissionsMode"], "disable")
        self.assertNotEqual(s["permissions"].get("defaultMode"), "bypassPermissions")
        cmds = [h["command"] for e in s["hooks"]["PreToolUse"] for h in e["hooks"]]
        self.assertTrue(any("pretool_guard.py" in c for c in cmds))
        self.assertFalse(any(r.startswith(("mcp__", "WebFetch")) for r in s["permissions"]["allow"]))

    def test_workflow_read_only(self):
        wf = open(P(".github", "workflows", "verify.yml"), encoding="utf-8").read()
        self.assertRegex(wf, r"(?m)^permissions:\n  contents: read\s*$")
        self.assertNotIn("secrets.", wf)
        self.assertNotIn("pull_request_target", wf)
        self.assertIn("persist-credentials: false", wf)
        for use in re.findall(r"uses:\s*(\S+)", wf):
            self.assertRegex(use, r"@[0-9a-f]{40}$", f"SHA ile sabitlenmemiş: {use}")

    def test_codeowners_covers_sensitive_paths(self):
        co = open(P(".github", "CODEOWNERS"), encoding="utf-8").read()
        for path in ["/.claude/", "/.github/workflows/", "/.github/CODEOWNERS", "/tests/security/", "/guard/", "/eval/heldout/"]:
            self.assertRegex(co, rf"(?m)^{re.escape(path)}\s+@Emirarkn")


class Installer(unittest.TestCase):
    """[gerçek] Kurulum mevcut ayarları korur ve ikinci çalıştırmada çoğaltmaz."""

    def test_idempotent_and_preserving(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ig", P("scripts", "install_guard.py"))
        ig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ig)
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, ".claude"))
            json.dump({"permissions": {"allow": ["Bash(make:*)"], "defaultMode": "acceptEdits"}, "model": "x"},
                      open(os.path.join(tmp, ".claude", "settings.json"), "w"))
            open(os.path.join(tmp, "CLAUDE.md"), "w").write("# Benim notlarım\nKorunmalı.\n")
            r1 = ig.install(tmp)
            self.assertTrue(any("ÇAKIŞMA" in x and "defaultMode" in x for x in r1))
            snap = {f: open(os.path.join(dp, f), encoding="utf-8").read()
                    for dp, _, fs in os.walk(tmp) for f in fs}
            r2 = ig.install(tmp)
            snap2 = {f: open(os.path.join(dp, f), encoding="utf-8").read()
                     for dp, _, fs in os.walk(tmp) for f in fs}
            self.assertEqual(snap, snap2)
            self.assertEqual([x for x in r2 if not x.startswith("ÇAKIŞMA")], [])
            s = json.load(open(os.path.join(tmp, ".claude", "settings.json")))
            self.assertIn("Bash(make:*)", s["permissions"]["allow"])
            self.assertEqual(s["model"], "x")
            self.assertEqual(s["permissions"]["defaultMode"], "acceptEdits")   # korundu, raporlandı
            self.assertIn("Korunmalı.", snap["CLAUDE.md"])
            self.assertEqual(snap["CLAUDE.md"].count("autonomy:begin"), 1)
            self.assertEqual(snap["CLAUDE.md"].count("memory:begin"), 1)
            for f in ["SHORT_TERM.md", "LONG_TERM.md", "EXTERNAL_SOURCES.md", "LESSONS_LEARNED.md", "SESSION_STATE.md"]:
                self.assertIn(f, snap)
            # Var olan hafıza dosyasına yalnızca eksik bölüm eklenir, içerik korunur
            st = os.path.join(tmp, "memory", "SHORT_TERM.md")
            open(st, "w", encoding="utf-8").write("# Kısa hafıza\n\n## Aktif hedef\nBenim hedefim\n")
            r3 = ig.install(tmp)
            self.assertTrue(any("SHORT_TERM.md eksik bölümler" in x for x in r3))
            body = open(st, encoding="utf-8").read()
            self.assertIn("Benim hedefim", body)
            self.assertEqual(body.count("## Aktif hedef"), 1)
            self.assertEqual(body.count("## Sıradaki tek somut adım"), 1)
            self.assertEqual([x for x in ig.install(tmp) if not x.startswith("ÇAKIŞMA")], [])
        finally:
            shutil.rmtree(tmp)

    def test_repo_is_up_to_date(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ig", P("scripts", "install_guard.py"))
        ig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ig)
        self.assertEqual(ig.install(REPO, check=True), [])


if __name__ == "__main__":
    unittest.main()

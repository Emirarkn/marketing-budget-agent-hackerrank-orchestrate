"""Ajan organizasyonu sınırları (coordinator / engineer / operations).
Sentetik hook yükleriyle test edilir; canlı oturumda ölçülmedi."""
import os
import re
import unittest

from tests.security.helpers import REPO, run_hook

P = lambda *a: os.path.join(REPO, *a)
AGENTS = os.path.join(REPO, ".claude", "agents")


def _fm(name):
    txt = open(os.path.join(AGENTS, name + ".md"), encoding="utf-8").read()
    head = txt.split("---")[1]
    return dict(re.findall(r"^(\w+):\s*(.+)$", head, re.M))


class AgentsOrg(unittest.TestCase):
    def check(self, tool, inp, expected, agent):
        d, why = run_hook(tool, inp, agent_type=agent)
        self.assertEqual(d, expected, f"{agent} {tool} {why}")

    def test_coordinator_boundaries(self):
        for tool, inp in [("Write", {"file_path": P("src", "x.py"), "content": "x"}),
                          ("Edit", {"file_path": P("src", "x.py"), "old_string": "a", "new_string": "b"}),
                          ("Bash", {"command": "ls"})]:
            self.check(tool, inp, "deny", "coordinator")
        self.check("Read", {"file_path": P("docs", "plans", "tasks", "T-1.md")}, None, "coordinator")
        self.check("Agent", {"subagent_type": "engineer"}, None, "coordinator")
        self.check("Agent", {"subagent_type": "operations"}, None, "coordinator")
        self.check("Agent", {"subagent_type": "uygulayici"}, "deny", "coordinator")
        self.check("Agent", {"subagent_type": "coordinator"}, "deny", "coordinator")

    def test_workers_cannot_spawn(self):
        for a in ("engineer", "operations"):
            self.check("Agent", {"subagent_type": "engineer"}, "deny", a)

    def test_operations_scope(self):
        self.check("Bash", {"command": "ls"}, "deny", "operations")
        self.check("Write", {"file_path": P("src", "x.py"), "content": "x"}, "deny", "operations")
        self.check("Write", {"file_path": P("memory", "SHORT_TERM.md"), "content": "özet"}, None, "operations")
        self.check("Write", {"file_path": P("docs", "plans", "tasks", "T-1.md"), "content": "x"}, None, "operations")
        self.check("Write", {"file_path": P("guard", "policy.py"), "content": "x"}, "deny", "operations")
        self.check("Write", {"file_path": P("memory", "x.md"), "content": "api_key = sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA"}, "deny", "operations")

    def test_engineer_no_memory(self):
        self.check("Write", {"file_path": P("memory", "SHORT_TERM.md"), "content": "x"}, "deny", "engineer")

    def test_frontmatter(self):
        c, e, o = _fm("coordinator"), _fm("engineer"), _fm("operations")
        self.assertEqual((c["model"], e["model"], o["model"]),
                         ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"))
        self.assertEqual(c["tools"], "Agent(engineer, operations), Read, Glob")
        for forbidden in ("Bash", "Write", "Edit"):
            self.assertNotIn(forbidden, c["tools"])
        for w in (e, o):
            self.assertNotIn("Agent", w["tools"])
        self.assertNotIn("Bash", o["tools"])


if __name__ == "__main__":
    unittest.main()

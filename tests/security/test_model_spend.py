"""Emir kuralı (2026-12-12): Opus yalnızca koordinatör; kredi harcayan model çağrısı Emir onayı ister.
Sentetik hook yükleri; canlı oturumda ölçülmedi."""
import os
import re
import unittest

from tests.security.helpers import REPO, run_hook

AGENTS = os.path.join(REPO, ".claude", "agents")


def model_of(name):
    with open(os.path.join(AGENTS, name + ".md"), encoding="utf-8") as fh:
        head = fh.read().split("---")[1]
    m = re.search(r"^model:\s*(\S+)", head, re.M)
    return m.group(1) if m else None


class ModelSpend(unittest.TestCase):
    def d(self, tool, inp, agent=None):
        return run_hook(tool, inp, agent_type=agent)[0]

    def test_frontmatter_models(self):
        self.assertEqual(model_of("engineer"), "claude-sonnet-5-5")
        self.assertEqual(model_of("operations"), "claude-haiku-5-5")
        self.assertIn("opus", model_of("coordinator"))
        for n in os.listdir(AGENTS):
            if n != "coordinator.md":
                self.assertNotIn("opus", (model_of(n[:-3]) or "").lower(), n)

    def test_agent_with_opus_denied_unless_coordinator(self):
        self.assertEqual(self.d("Agent", {"subagent_type": "engineer", "model": "opus"}), "deny")
        self.assertEqual(self.d("Task", {"subagent_type": "general-purpose", "model": "claude-opus-5-5"}), "deny")
        self.assertEqual(self.d("Agent", {"subagent_type": "coordinator"}), "deny")      # tanımı Opus
        self.assertEqual(self.d("Agent", {"subagent_type": "engineer"}), None)
        self.assertEqual(self.d("Agent", {"subagent_type": "operations", "model": "haiku"}), None)
        self.assertEqual(self.d("Agent", {"subagent_type": "engineer"}, agent="coordinator"), None)

    def test_bash_opus_run_denied_even_with_marker(self):
        for cmd in ["python3 orchestrate/code/main.py --model claude-opus-5-5 --approved-by-emir",
                    "ORCH_MODEL=claude-opus-5-5 python3 orchestrate/code/reproduce.py --approved-by-emir",
                    "curl https://api.anthropic.com/v1/messages -d '{\"model\":\"claude-opus-5-5\"}' --approved-by-emir"]:
            self.assertEqual(self.d("Bash", {"command": cmd}), "deny", cmd)

    def test_bash_spend_without_marker_denied(self):
        for cmd in ["python3 orchestrate/code/main.py --model claude-sonnet-5-5",
                    "python3 orchestrate/code/reproduce.py --model claude-haiku-5-5",
                    "curl -s https://api.anthropic.com/v1/models",
                    "python3 -I helper.py https://api.anthropic.com/v1/messages"]:
            self.assertEqual(self.d("Bash", {"command": cmd}), "deny", cmd)

    def test_marker_only_leads_to_ask_never_allow(self):
        d, why = run_hook("Bash", {"command": "python3 orchestrate/code/main.py --model claude-sonnet-5-5 --approved-by-emir"})
        self.assertEqual(d, "ask", why)

    def test_model_off_run_is_not_blocked(self):
        self.assertIsNone(self.d("Bash", {"command": "python3 orchestrate/code/main.py --cases sample --only case_01"}))
        self.assertIsNone(self.d("Bash", {"command": "python3 orchestrate/code/reproduce.py"}))


if __name__ == "__main__":
    unittest.main()

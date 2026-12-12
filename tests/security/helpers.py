"""Test yardımcıları. Ağ yok, gerçek sır yok."""
from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOK = os.path.join(REPO, ".claude", "hooks", "pretool_guard.py")
SETTINGS = os.path.join(REPO, ".claude", "settings.json")


def run_hook(tool_name, tool_input, cwd=REPO, agent_type=None, extra=None, raw=None):
    """Gerçek hook betiğini Claude Code'un PreToolUse JSON biçimiyle çalıştırır.

    Dönüş: (karar, gerekçe). Karar: "deny" | "ask" | None (hook karışmadı).
    """
    payload = {
        "session_id": "test-session",
        "transcript_path": "",
        "cwd": cwd,
        "permission_mode": "default",
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
    }
    if agent_type:
        payload["agent_type"] = agent_type
    payload.update(extra or {})
    env = dict(os.environ, CLAUDE_PROJECT_DIR=REPO)
    p = subprocess.run([sys.executable, HOOK], input=raw if raw is not None else json.dumps(payload),
                       capture_output=True, text=True, env=env, timeout=20)
    assert p.returncode == 0, p.stderr
    if not p.stdout.strip():
        return None, ""
    out = json.loads(p.stdout)["hookSpecificOutput"]
    return out["permissionDecision"], out["permissionDecisionReason"]


def _rule_match(rule, tool, arg):
    if "(" not in rule:
        return rule == tool
    name, spec = rule.split("(", 1)
    spec = spec[:-1]
    if name != tool:
        return False
    if tool == "Bash":
        return arg.startswith(spec[:-2]) if spec.endswith(":*") else arg == spec
    return fnmatch.fnmatch(arg if arg.startswith("./") else "./" + arg, spec)


def native_decision(tool, arg):
    """settings.json kurallarının Claude Code'daki önceliğini (deny > ask > allow) taklit eder.

    Bu bir SİMÜLASYONDUR; Claude Code'un gerçek eşleyicisi ölçülmüş sayılmaz.
    """
    perms = json.load(open(SETTINGS, encoding="utf-8"))["permissions"]
    for kind in ("deny", "ask", "allow"):
        if any(_rule_match(r, tool, arg) for r in perms.get(kind, [])):
            return kind
    return "ask"   # defaultMode: default -> listede olmayan şey sorulur

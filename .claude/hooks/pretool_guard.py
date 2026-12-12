#!/usr/bin/env python3
"""Claude Code PreToolUse hook'u.

stdin: Claude Code'un hook JSON'u (tool_name, tool_input, session_id, cwd,
       alt ajanda varsa agent_type). Konuşma geçmişi (transcript) OKUNMAZ.
stdout: YASAK -> permissionDecision "deny", ONAY -> "ask". OTONOM -> çıktı yok.
Hook asla "allow" döndürmez; izni yalnızca daraltır.
İç hata olursa "ask" döner (fail-closed). Python hiç başlamazsa Claude Code
hook'u hatalı sayıp devam eder: bu durum docs/AUTONOMY.md'de açık olarak yazılı.
"""
import hashlib
import json
import os
import sys
import time

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)


def emit(decision: str, reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=False))


def audit(payload: dict, risk: str, rule: str) -> None:
    try:
        state = os.path.join(ROOT, ".claude", "state")
        os.makedirs(state, exist_ok=True)
        raw = json.dumps(payload.get("tool_input", {}), sort_keys=True).encode()
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "session": payload.get("session_id", "")[:12],
            "agent": payload.get("agent_type"),
            "tool": payload.get("tool_name"),
            "input_sha256": hashlib.sha256(raw).hexdigest()[:16],   # ham girdi loga yazılmaz
            "risk": risk,
            "rule": rule,
        }
        with open(os.path.join(state, "guard-audit.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        from guard import policy
        d = policy.classify(
            payload.get("tool_name", ""),
            payload.get("tool_input", {}) or {},
            root=payload.get("cwd") or ROOT,
            agent_type=payload.get("agent_type"),
        )
    except Exception as exc:  # fail-closed
        emit("ask", f"Güvenlik hook'u çalışırken hata: {type(exc).__name__}. Emir onayı gerekli.")
        return 0
    audit(payload, d.risk, d.rule)
    if d.risk == policy.YASAK:
        emit("deny", f"[YASAK:{d.rule}] {d.reason} Aynı işlemi başka araç, shell, MCP veya ajanla deneme; Emir'e bildir.")
    elif d.risk == policy.ONAY:
        emit("ask", f"[ONAY:{d.rule}] {d.reason} Bu onay yalnızca bu çağrı içindir.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

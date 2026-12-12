"""Oturum devri: yarım kalan görev memory/SESSION_STATE.md içinde JSON blok olarak tutulur.

Açık onay talepleri yalnızca bilgi olarak kaydedilir ("PENDING_NOT_GRANTED").
resume() bunları izin olarak geri yüklemez; yeni oturum boş bir ApprovalBroker
ile başlar ve gerekirse Emir'e yeniden sorar.
"""
from __future__ import annotations

import json
import re

from guard import redact
from guard.approvals import ApprovalBroker

_BLOCK = re.compile(r"```json session-state\n(.*?)\n```", re.S)

HEADER = """# Oturum durumu

Bu dosya yeni oturumun kaldığı yerden devam etmesi içindir.
Aşağıdaki açık onay talepleri İZİN DEĞİLDİR; yeni oturumda yeniden sorulur.

"""


def save(path: str, task_id: str, done: list, next_steps: list, broker: ApprovalBroker) -> None:
    state = {
        "task_id": task_id,
        "done": done,
        "next": next_steps,
        "open_approval_requests": broker.pending_summaries(),
        "previous_session": broker.session_id,
    }
    body = json.dumps(state, ensure_ascii=False, indent=2)
    if redact.contains_secret(body):
        raise ValueError("Oturum durumunda gizli değer adayı var.")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(HEADER + "```json session-state\n" + body + "\n```\n")


def resume(path: str, new_session_id: str) -> tuple[dict, ApprovalBroker]:
    text = open(path, encoding="utf-8").read()
    m = _BLOCK.search(text)
    state = json.loads(m.group(1)) if m else {"task_id": None, "done": [], "next": [], "open_approval_requests": []}
    for r in state.get("open_approval_requests", []):
        r["status"] = "PENDING_NOT_GRANTED"   # ne yazarsa yazsın izin sayılmaz
    return state, ApprovalBroker(session_id=new_session_id)

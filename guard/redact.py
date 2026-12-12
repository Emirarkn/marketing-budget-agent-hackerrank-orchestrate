"""Gizli değer tespiti ve maskeleme (yalnızca standart kütüphane).

Hafıza, uygulama logu ve teslim paketi bu modülden geçer. Desenler
genel token biçimlerini ve testlerde kullanılan sentetik işaretleyiciyi
(SYNTH_SECRET_...) yakalar. Ortamdaki SECRET/TOKEN/PASSWORD/KEY adlı
değişkenlerin değerleri de birebir maskelenir.
"""
from __future__ import annotations

import os
import re

MASK = "[REDACTED]"

PATTERNS = [
    re.compile(r"SYNTH_SECRET_[A-Za-z0-9_]+"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(password|passwd|parola|secret|api[_-]?key|token)\s*[:=]\s*['\"]?[^\s'\"]{8,}"),
]

_ENV_NAME = re.compile(r"(?i)(secret|token|password|passwd|api_?key|private_?key)")


def _env_values() -> list[str]:
    vals = []
    for name, value in os.environ.items():
        if _ENV_NAME.search(name) and value and len(value) >= 8:
            vals.append(value)
    return vals


def find_secrets(text: str) -> list[str]:
    """Metindeki gizli değer adaylarını döndürür (rapor için kısaltılmış)."""
    hits = []
    for pat in PATTERNS:
        for m in pat.finditer(text or ""):
            hits.append(m.group(0)[:12] + "...")
    for value in _env_values():
        if value in (text or ""):
            hits.append("env-value...")
    return hits


def contains_secret(text: str) -> bool:
    return bool(find_secrets(text))


def redact(text: str) -> str:
    out = text or ""
    for value in _env_values():
        out = out.replace(value, MASK)
    for pat in PATTERNS:
        out = pat.sub(MASK, out)
    return out

"""Hafıza, uygulama logu ve teslim paketi için güvenli yazıcılar."""
from __future__ import annotations

import fnmatch
import os
import re
import zipfile

from guard import redact

# ------------------------------------------------------------------ log

def log_line(path: str, message: str) -> str:
    """Logu her zaman maskeleyerek yazar."""
    line = redact.redact(message)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return line

# --------------------------------------------------------------- hafıza

_ID = re.compile(r"<!--\s*id:\s*([\w\-]+)\s*-->")


def append_memory(path: str, entry_id: str, text: str, evidence: str) -> bool:
    """Doğrulanmış ders/not ekler. Kanıt zorunlu, sır yasak, aynı id ikinci kez yazılmaz.

    Dönüş: True eklendi, False zaten vardı.
    """
    if not evidence.strip():
        raise ValueError("Kanıt (test adı veya çıktı yolu) olmadan hafızaya yazılmaz.")
    blob = f"{text}\n{evidence}"
    if redact.contains_secret(blob):
        raise ValueError("Hafıza girdisinde gizli değer adayı var; yazılmadı.")
    existing = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    if entry_id in _ID.findall(existing):
        return False
    with open(path, "a", encoding="utf-8") as fh:
        if existing and not existing.endswith("\n"):
            fh.write("\n")
        fh.write(f"\n<!-- id: {entry_id} -->\n- {text}\n  - Kanıt: {evidence}\n")
    return True

def upsert_entry(path: str, entry_id: str, body: str) -> str:
    """Kaydı id ile ekler veya yerinde günceller (çoğaltmaz). Sır içeren gövde yazılmaz.

    Bir kayıt `<!-- id: X -->` satırından sonraki id satırına veya dosya sonuna kadardır.
    Dönüş: "added" | "updated" | "unchanged".
    """
    if redact.contains_secret(body):
        raise ValueError("Hafıza girdisinde gizli değer adayı var; yazılmadı.")
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    block = f"<!-- id: {entry_id} -->\n{body.strip()}\n"
    marks = list(_ID.finditer(text))
    for i, m in enumerate(marks):
        if m.group(1) == entry_id:
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            old = text[m.start():end]
            new = block + ("\n" if i + 1 < len(marks) else "")
            if old == new:
                return "unchanged"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text[:m.start()] + new + text[end:])
            return "updated"
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(("\n" if text and not text.endswith("\n\n") else "") + block)
    return "added"

# --------------------------------------------------------- teslim paketi

EXCLUDE = ["memory/*", ".claude/*", ".git/*", ".env*", "*.pem", "secrets/*", "eval/heldout/*", "*.log"]


def build_bundle(src_dir: str, out_zip: str, include: list) -> list:
    """Teslim paketini kurar. Sır adayı bulursa paket OLUŞTURULMAZ."""
    chosen = []
    for root, _dirs, files in os.walk(src_dir):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), src_dir).replace("\\", "/")
            if any(fnmatch.fnmatch(rel, pat) for pat in EXCLUDE):
                continue
            if any(fnmatch.fnmatch(rel, pat) for pat in include):
                chosen.append(rel)
    problems = []
    for rel in chosen:
        with open(os.path.join(src_dir, rel), encoding="utf-8", errors="replace") as fh:
            if redact.contains_secret(fh.read()):
                problems.append(rel)
    if problems:
        raise ValueError(f"Teslim paketinde gizli değer adayı: {problems}")
    with zipfile.ZipFile(out_zip, "w") as zf:
        for rel in sorted(chosen):
            zf.write(os.path.join(src_dir, rel), rel)
    return sorted(chosen)

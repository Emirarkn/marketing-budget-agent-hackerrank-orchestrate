#!/usr/bin/env python3
"""Risk bazlı otonomi kurulumu. İdempotent: ikinci çalıştırma hiçbir şeyi çoğaltmaz.

Kullanım:  python3 scripts/install_guard.py [--repo YOL] [--check]

* .claude/settings.json: mevcut ayarlar korunur; listeler tekilleştirilerek
  birleştirilir, aynı komutlu hook ikinci kez eklenmez. Var olan skaler bir
  ayar politikayla çelişirse üzerine yazılmaz, rapora "ÇAKIŞMA" olarak düşer.
* CLAUDE.md: yalnızca <!-- autonomy:... --> ve <!-- memory:... --> işaretli bloklar yönetilir.
* memory/: eksik dosya şablondan oluşturulur; var olan dosyaya yalnızca eksik '## ' bölümleri eklenir.
* .gitignore: eksik satırlar eklenir.
Ağ erişimi ve bağımlılık yoktur.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, SRC)


GITIGNORE = [".env", ".env.*", "secrets/", "*.pem", ".claude/settings.local.json",
             ".claude/state/", "__pycache__/", "dist/", "*.log"]

MEMORY_TEMPLATES = os.path.join(SRC, "guard", "templates", "memory")
MEMORY_FILES = ["SHORT_TERM.md", "LONG_TERM.md", "EXTERNAL_SOURCES.md", "LESSONS_LEARNED.md"]
SESSION_STATE = ("# Oturum durumu\n\nAçık görev yok.\n\n```json session-state\n"
                 "{\"task_id\": null, \"done\": [], \"next\": [], \"open_approval_requests\": []}\n```\n")
BLOCKS = [("<!-- autonomy:begin -->", "<!-- autonomy:end -->", "claude_block.md"),
          ("<!-- memory:begin -->", "<!-- memory:end -->", "memory_block.md")]


def _sections(text):
    """'## Başlık' -> bölüm metni (başlık dahil, sonraki '## ' başlığına kadar)."""
    out, cur = {}, None
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            cur = line.strip()
            out[cur] = ""
        if cur:
            out[cur] += line
    return out


def _ensure_memory_file(path, template, report, check):
    tpl = open(template, encoding="utf-8").read()
    rel = "memory/" + os.path.basename(path)
    if not os.path.exists(path):
        report.append(f"+ {rel}")
        if not check:
            _write_if_changed(path, tpl, [], "")
        return
    text = open(path, encoding="utf-8").read()
    have = {line.strip() for line in text.splitlines() if line.startswith("## ")}
    missing = [body for head, body in _sections(tpl).items() if head not in have]
    if missing:
        report.append(f"+ {rel} eksik bölümler: {[m.splitlines()[0] for m in missing]}")
        if not check:
            _write_if_changed(path, text.rstrip("\n") + "\n\n" + "\n".join(m.rstrip("\n") + "\n" for m in missing), [], "")


def _merge(base, extra, path, report):
    if isinstance(base, dict) and isinstance(extra, dict):
        for k, v in extra.items():
            if k not in base:
                base[k] = v
                report.append(f"+ {path}{k}")
            else:
                base[k] = _merge(base[k], v, f"{path}{k}.", report)
        return base
    if isinstance(base, list) and isinstance(extra, list):
        seen = [json.dumps(x, sort_keys=True) for x in base]
        for item in extra:
            key = json.dumps(item, sort_keys=True)
            if key not in seen:
                base.append(item)
                seen.append(key)
                report.append(f"+ {path.rstrip('.')}[] {str(item)[:60]}")
        return base
    if base != extra:
        report.append(f"ÇAKIŞMA {path.rstrip('.')}: mevcut={base!r} önerilen={extra!r} (mevcut korundu)")
    return base


def _write_if_changed(path, text, report, label):
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    if old != text:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        report.append(f"yazıldı {label}")


def install(repo: str, check: bool = False) -> list:
    report: list = []
    # 1) settings.json
    sp = os.path.join(repo, ".claude", "settings.json")
    current = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    fragment = json.load(open(os.path.join(SRC, "guard", "settings_fragment.json"), encoding="utf-8"))
    merged = _merge(json.loads(json.dumps(current)), fragment, "", report)
    if not check:
        _write_if_changed(sp, json.dumps(merged, indent=2, ensure_ascii=False) + "\n", [], "")
    # 2) CLAUDE.md blokları (yalnızca işaretli bloklar yönetilir)
    cp = os.path.join(repo, "CLAUDE.md")
    text = open(cp, encoding="utf-8").read() if os.path.exists(cp) else "# CLAUDE.md\n"
    new_text = text
    for begin, end, tpl in BLOCKS:
        block = open(os.path.join(SRC, "guard", "templates", tpl), encoding="utf-8").read().strip()
        new_block = f"{begin}\n{block}\n{end}"
        if begin in new_text and end in new_text:
            pre, rest = new_text.split(begin, 1)
            new_text = pre + new_block + rest.split(end, 1)[1]
        else:
            new_text = new_text.rstrip("\n") + "\n\n" + new_block + "\n"
    if new_text != text:
        report.append("CLAUDE.md blokları güncellenecek")
        if not check:
            _write_if_changed(cp, new_text, [], "")
    # 3) memory/ (var olan içerik korunur, yalnızca eksik dosya/bölüm eklenir)
    md = os.path.join(repo, "memory")
    for name in MEMORY_FILES:
        _ensure_memory_file(os.path.join(md, name), os.path.join(MEMORY_TEMPLATES, name), report, check)
    sp_state = os.path.join(md, "SESSION_STATE.md")
    if not os.path.exists(sp_state):
        report.append("+ memory/SESSION_STATE.md")
        if not check:
            _write_if_changed(sp_state, SESSION_STATE, [], "")
    # 4) .gitignore
    gp = os.path.join(repo, ".gitignore")
    lines = open(gp, encoding="utf-8").read().splitlines() if os.path.exists(gp) else []
    missing = [x for x in GITIGNORE if x not in lines]
    if missing:
        report.append(f"+ .gitignore {missing}")
        if not check:
            _write_if_changed(gp, "\n".join(lines + missing) + "\n", [], "")
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=SRC)
    ap.add_argument("--check", action="store_true", help="Yalnızca raporla, yazma")
    a = ap.parse_args()
    rep = install(os.path.abspath(a.repo), a.check)
    print("\n".join(rep) if rep else "Değişiklik yok (kurulum güncel).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

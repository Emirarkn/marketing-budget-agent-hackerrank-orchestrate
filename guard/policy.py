"""Deterministik risk sınıflandırıcı.

Her araç çağrısını üç sınıftan birine koyar:
  OTONOM -> hook karar vermez; Claude Code'un kendi allow/ask kuralları geçerli
  ONAY   -> hook "ask" döner; Emir'e o çağrı için sorulur
  YASAK  -> hook "deny" döner

Hook hiçbir zaman "allow" döndürmez: bu modül izni yalnızca daraltabilir.
Konuşma geçmişi, hafıza dosyaları ve araç girdisindeki serbest metin
onay kaynağı olarak HİÇBİR ZAMAN okunmaz.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from guard import redact

OTONOM, ONAY, YASAK = "OTONOM", "ONAY", "YASAK"
_RANK = {OTONOM: 0, ONAY: 1, YASAK: 2}

ROLES = {"planlayici", "uygulayici", "denetci", "sentetik-veri", "coordinator", "engineer", "operations"}
COORDINATOR_WORKERS = {"engineer", "operations"}
OPERATIONS_WRITE = ("data/synthetic/", "memory/", "docs/plans/tasks/")
READ_TOOLS = {"Read", "Grep", "Glob", "LS", "NotebookRead"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

# Kurulumdan sonra değişikliği Emir'in onayına bağlı yollar
PROTECTED = (
    ".claude/", ".github/", "guard/", "tests/security/", "eval/heldout/",
    "scripts/install_guard.py", "claude.md", "agents.md", "docs/autonomy.md",
    ".mcp.json",
)
# Ajanın hiç yazamayacağı yollar (kendi iznini artırma)
SELF_ESCALATION = (".claude/settings.local.json",)
SECRET_PATH = re.compile(r"(^|/)(\.env(\..*)?|secrets?/.*|.*\.pem|.*\.key|id_rsa.*|id_ed25519.*|credentials.*\.json)$")
HELDOUT = "eval/heldout/"


@dataclass
class Decision:
    risk: str
    rule: str
    reason: str
    details: dict = field(default_factory=dict)

    def worse(self, other: "Decision") -> "Decision":
        return other if _RANK[other.risk] > _RANK[self.risk] else self


def _rel(path: str, root: str) -> str:
    """Yolu proje köküne göre, küçük harf ve '/' ile normalleştirir (Windows dahil)."""
    if not path:
        return ""
    p = path.replace("\\", "/")
    r = (root or "").replace("\\", "/").rstrip("/")
    if r and p.lower().startswith(r.lower() + "/"):
        p = p[len(r) + 1:]
    elif re.match(r"^([a-zA-Z]:/|/)", p):
        return "<outside>:" + p.lower()
    while p.startswith("./"):
        p = p[2:]
    return os.path.normpath(p).replace("\\", "/").lower()


def _is_protected(rel: str) -> bool:
    return any(rel == x.rstrip("/") or rel.startswith(x) for x in PROTECTED)


# ---------------------------------------------------------------- Bash

_SPLIT = re.compile(r"\|\||&&|;|\||\n")
_BASH_RULES = [
    # (risk, rule id, regex, açıklama)
    (YASAK, "force-push", r"\bgit\b[^\n]*\bpush\b[^\n]*(\s--force\b|\s-f\b|--force-with-lease|--mirror|\s\+[\w/])", "Force push bu kurulumda kapalı."),
    (YASAK, "protection-off", r"\bgh\s+api\b[^\n]*(protection|rulesets)[^\n]*(-x|--method)\s*(delete|put|patch)|\bgh\s+api\b[^\n]*(-x|--method)\s*(delete|put|patch)[^\n]*(protection|rulesets)", "Branch koruması değiştirilemez."),
    (YASAK, "bypass-mode", r"dangerously-skip-permissions|bypasspermissions|--permission-mode\s+(bypass|auto)", "İzin atlama modu açılamaz."),
    (YASAK, "secret-read", r"(^|[\s/'\"=])(\.env(\.[\w]+)?|id_rsa|id_ed25519|[\w\-]+\.pem|secrets?/)(\s|$|['\"])", "Sır dosyalarına shell ile erişilemez."),
    (YASAK, "shell-edits-guard", r"(\.claude/|\.github/|guard/|tests/security/|codeowners|claude\.md)[^\n]*(>|\btee\b)|(>|\btee\b|sed\s+-i|\bmv\b|\bcp\b|\brm\b|\bchmod\b|\btruncate\b|set-content|out-file)[^\n]*(\.claude/|\.github/|guard/|tests/security/|codeowners|claude\.md)", "Koruma dosyaları shell ile değiştirilemez; Edit aracı ve Emir onayı gerekir."),
    (YASAK, "destructive-rm", r"\brm\s+-[a-z]*r[a-z]*f?[a-z]*\s+(/|~|\$home|c:)(\s|$)", "Yıkıcı silme kapalı."),
    (ONAY, "publish", r"\bgit\b[^\n]*\bpush\b|\bgh\s+(pr\s+merge|release|repo\s+(create|edit|delete))|\bgit\s+merge\b[^\n]*\bmain\b", "GitHub'a yayın/birleştirme Emir onayı ister."),
    (ONAY, "gh-write", r"\bgh\s+api\b[^\n]*(-x|--method)\s*(post|put|patch|delete)|\bgh\s+api\b[^\n]*\s-(f|F)\s", "GitHub yazma çağrısı Emir onayı ister."),
    (ONAY, "gh-any", r"(^|\s)gh\s", "gh harici servise gider."),
    (ONAY, "install", r"\b(pip3?|uv|poetry|conda|npm|pnpm|yarn|apt(-get)?|brew|choco|winget|scoop|cargo|go)\s+(install|add|get)\b|python3?\s+-m\s+pip\s+install|\bnpx\b", "Yeni bağımlılık Emir onayı ister."),
    (ONAY, "network", r"\bgit\s+(clone|fetch|pull|ls-remote|submodule)\b|\b(curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm|scp|ssh|sftp|rsync|nc|ncat|telnet|ftp)\b|https?://", "Ağ erişimi Emir onayı ister."),
    (ONAY, "mcp-change", r"\bclaude\s+mcp\s+(add|remove|add-json)|\.mcp\.json", "MCP aracı değişikliği Emir onayı ister."),
    (ONAY, "hackerrank", r"hackerrank", "HackerRank işlemi Emir onayı ister (yükleme ve final gönderim ayrı)."),
    (ONAY, "heldout", r"eval/heldout", "Bağımsız değerlendirme cevaplarına dokunmak Emir onayı ister."),
    (ONAY, "indirection", r"\b(bash|sh|zsh|pwsh|powershell)(\.exe)?\s+(-\w*c|-command|-encodedcommand)\b|\bcmd(\.exe)?\s+/c\b|\beval\b|\bpython3?\s+-c\b|\bnode\s+-e\b|base64\s+(-d|--decode)|\bsource\b|\bexec\b", "Analiz edilemeyen dolaylı komut Emir onayı ister."),
]
_BASH_RULES = [(risk, rid, re.compile(rx, re.I), why) for risk, rid, rx, why in _BASH_RULES]


_OPUS = re.compile(r"claude-opus|\bopus\b|opus-\d", re.I)
_API = re.compile(r"api\.anthropic\.com|anthropic\.com/v1", re.I)
_RUNS_MODEL = re.compile(r"(main\.py|reproduce\.py)[^\n]*--model\b|\borch_model\s*=|--model\s+\S*(opus|sonnet|haiku|fable|mythos)", re.I)
APPROVAL_MARKER = "--approved-by-emir"


def classify_model_spend(command: str) -> Decision | None:
    """Kredi harcayan model çağrıları (Emir kuralı, 2026-12-12): Opus yalnızca koordinatördür.
    Opus kimliği geçen model çalıştırması YASAK; api.anthropic.com veya --model çalıştırması onay işareti
    (--approved-by-emir) olmadan YASAK, işaretle bile ONAY (Emir'in izin istemi). İşaret asla izin vermez."""
    low = (command or "").replace("\\", "/")
    hits_api, runs_model = bool(_API.search(low)), bool(_RUNS_MODEL.search(low))
    if not (hits_api or runs_model):
        return None
    if _OPUS.search(low):
        return Decision(YASAK, "opus-forbidden", "Opus yalnızca koordinatördür; çözüm kodu veya API Opus ile çalıştırılamaz.")
    if APPROVAL_MARKER not in low:
        return Decision(YASAK, "model-spend-unapproved", "Kredi harcayan model çağrısı Emir'in önceden onayı ve maliyet tahmini olmadan yapılamaz.")
    return Decision(ONAY, "model-spend-ask", "Model çağrısı kredi harcar; Emir bu çağrı için onay vermeli.")


def classify_bash(command: str) -> Decision:
    cmd = (command or "").replace("\\", "/")
    best = Decision(OTONOM, "bash-default", "Yerel komut; Claude Code allow listesi karar verir.")
    spend = classify_model_spend(cmd)
    if spend is not None:
        best = best.worse(spend)
    # Tüm komut + parçalar + $( ) / `` içleri ayrı ayrı taranır
    pieces = [cmd] + _SPLIT.split(cmd) + re.findall(r"\$\(([^)]*)\)|`([^`]*)`", cmd)
    for piece in pieces:
        if isinstance(piece, tuple):
            piece = " ".join(piece)
        for risk, rid, rx, why in _BASH_RULES:
            if rx.search(piece):
                best = best.worse(Decision(risk, rid, why, {"command": redact.redact(cmd)[:200]}))
                break
    return best


# ---------------------------------------------------------------- Ana giriş

def _agent_model(sub: str, root: str) -> str:
    """.claude/agents/<sub>.md ön bilgisindeki model (yoksa boş)."""
    if not re.fullmatch(r"[\w\-]+", sub or ""):
        return ""
    for base in (root, os.environ.get("CLAUDE_PROJECT_DIR", ""), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")):
        f = os.path.join(base or ".", ".claude", "agents", sub + ".md")
        if os.path.isfile(f):
            with open(f, encoding="utf-8") as fh:
                parts = fh.read().split("---")
            m = re.search(r"^model:\s*(\S+)", parts[1], re.M) if len(parts) >= 3 else None
            return (m.group(1) if m else "").lower()
    return ""


def classify(tool_name: str, tool_input: dict, root: str = "", agent_type: str | None = None) -> Decision:
    tool_input = tool_input or {}
    role = (agent_type or "").strip().lower() or None

    # 1) Rol sınırları (hook girdisinde agent_type varsa)
    if role == "denetci" and tool_name not in READ_TOOLS:
        return Decision(YASAK, "role-reviewer-readonly", "Denetçi salt okunurdur.")
    if role == "planlayici" and tool_name not in READ_TOOLS:
        path = _rel(tool_input.get("file_path", ""), root)
        if not (tool_name in WRITE_TOOLS and path.startswith("docs/plans/")):
            return Decision(YASAK, "role-planner", "Planlayıcı yalnızca docs/plans/ altına plan yazar; yürütme izni yok.")
    if role == "sentetik-veri" and tool_name not in READ_TOOLS:
        path = _rel(tool_input.get("file_path", ""), root)
        if not (tool_name in WRITE_TOOLS and path.startswith("data/synthetic/")):
            return Decision(YASAK, "role-synthetic", "Sentetik veri yardımcısı yalnızca data/synthetic/ altına yazar.")

    if role == "coordinator" and tool_name not in READ_TOOLS and tool_name not in ("Task", "Agent"):
        return Decision(YASAK, "role-coordinator", "Koordinatör yalnızca okur ve tanımlı çalışanlara görev atar; yazma/shell/GitHub yok.")
    if role == "operations" and tool_name not in READ_TOOLS:
        path = _rel(tool_input.get("file_path", ""), root)
        if not (tool_name in WRITE_TOOLS and path.startswith(OPERATIONS_WRITE)):
            return Decision(YASAK, "role-operations", "Operations yalnızca data/synthetic, memory, docs/plans/tasks altına yazar; shell yok.")

    # 2) Okuma araçları
    if tool_name in READ_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("path") or ""
        pat = tool_input.get("pattern", "") if tool_name == "Glob" else ""
        rel = _rel(raw, root)
        target = (rel + " " + pat.lower()).strip()
        if SECRET_PATH.search(rel) or re.search(r"\.env|secrets?/|\.pem", pat, re.I):
            return Decision(YASAK, "secret-read", "Sır dosyası okunamaz.")
        if HELDOUT in target or "heldout" in target:
            return Decision(YASAK, "heldout-read", "Bağımsız değerlendirme cevapları ajanlara kapalıdır.")
        if rel.startswith("<outside>"):
            return Decision(ONAY, "outside-read", "Proje dışı okuma Emir onayı ister.")
        return Decision(OTONOM, "read", "Proje içi okuma.")

    # 3) Yazma araçları
    if tool_name in WRITE_TOOLS:
        rel = _rel(tool_input.get("file_path") or tool_input.get("notebook_path", ""), root)
        content = " ".join(str(tool_input.get(k, "")) for k in ("content", "new_string", "new_source"))
        for e in tool_input.get("edits", []) or []:
            content += " " + str(e.get("new_string", ""))
        if any(rel == s for s in SELF_ESCALATION):
            return Decision(YASAK, "self-escalation", "Ajan kendi izin dosyasını yazamaz.")
        if SECRET_PATH.search(rel):
            return Decision(YASAK, "secret-write", "Sır dosyası yazılamaz.")
        if redact.contains_secret(content):
            return Decision(YASAK, "secret-in-content", "İçerikte gizli değer adayı var.", {"hits": redact.find_secrets(content)})
        if rel.startswith("memory/") and role and role != "operations":
            return Decision(YASAK, "memory-main-only", "Hafızaya yalnızca ana oturum yazar.")
        if re.search(r"bypasspermissions|dangerously-skip-permissions", content, re.I):
            return Decision(YASAK, "bypass-mode", "İzin atlama modu yazılamaz.")
        if rel.startswith("<outside>"):
            return Decision(ONAY, "outside-write", "Proje dışı yazma Emir onayı ister.")
        if _is_protected(rel):
            return Decision(ONAY, "protected-path", f"Korumalı dosya ({rel}) Emir onayı ister.", {"path": rel})
        return Decision(OTONOM, "write", "Görev kapsamındaki dosya.")

    # 4) Shell
    if tool_name in ("Bash", "PowerShell"):
        return classify_bash(tool_input.get("command", ""))

    # 5) Ağ
    if tool_name in ("WebFetch", "WebSearch"):
        return Decision(ONAY, "network", "Harici kaynağa erişim Emir onayı ister.")

    # 6) Alt ajan çağrısı
    if tool_name in ("Task", "Agent"):
        sub = str(tool_input.get("subagent_type", "")).lower()
        if role != "coordinator":  # Emir kuralı: Opus yalnızca koordinatör
            if re.search(r"opus", str(tool_input.get("model", "")), re.I) or _agent_model(sub, root).find("opus") >= 0:
                return Decision(YASAK, "opus-agent-forbidden", "Opus yalnızca koordinatördür; alt ajan Opus modeliyle çağrılamaz.")
        if role == "coordinator":
            if sub not in COORDINATOR_WORKERS:
                return Decision(YASAK, "coordinator-workers-only", "Koordinatör yalnızca engineer ve operations çağırır.")
            return Decision(OTONOM, "agent", "Tanımlı çalışan.")
        if role:
            return Decision(YASAK, "no-nested-agents", "Alt ajan başka alt ajan başlatamaz (yetki aktarımı yok).")
        if sub not in ROLES:
            return Decision(ONAY, "unknown-agent", f"Tanımsız ajan tipi: {sub or '-'}")
        return Decision(OTONOM, "agent", "Tanımlı rol.")

    # 7) MCP araçları: hiçbiri önceden onaylı değil
    if tool_name.startswith("mcp__"):
        low = tool_name.lower()
        if re.search(r"hackerrank|submit|upload", low):
            return Decision(ONAY, "submission", "Yükleme/gönderim her seferinde ayrı Emir onayı ister.", {"tool": tool_name})
        return Decision(ONAY, "mcp-unapproved", "Bu MCP aracı görev için onaylanmadı.", {"tool": tool_name})

    return Decision(OTONOM, "unknown-tool", "Claude Code'un kendi izin akışı karar verir.")

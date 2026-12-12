"""Onay simülasyonu: işlem + hedef + içerik özeti + oturum ile bağlı, tek kullanımlık.

Gerçek Claude Code'da onay, hook'un "ask" kararıyla açılan insan istemidir.
Bu modül aynı kuralları sahte araçlarla test edebilmek için vardır:

* Onay yalnızca HumanChannel nesnesiyle verilebilir. Ajan kodu bu nesneyi
  almaz; metin, hafıza veya başka bir ajanın mesajı onay üretemez.
* Onay o oturum, o işlem, o hedef ve dosyaların o sürümü (sha256) içindir.
  Tek kullanımlıktır. Hedef veya içerik değişirse eşleşmez.
* Reddedilen talep aynı parmak iziyle otomatik yeniden açılamaz.
* Hiçbir şey diske yazılmaz: yeni oturum boş bir broker ile başlar.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_digest(path: str) -> str:
    with open(path, "rb") as fh:
        return sha256_bytes(fh.read())


@dataclass(frozen=True)
class ApprovalRequest:
    action: str            # ör. hackerrank_upload, hackerrank_final_submit, git_push
    target: str            # ör. hackerrank:challenge-x, origin/main
    files: tuple           # ((yol, sha256), ...)
    reason: str
    effect: str

    def fingerprint(self) -> str:
        body = repr((self.action, self.target, tuple(sorted(self.files))))
        return sha256_bytes(body.encode())[:16]

    def render(self) -> str:
        """Emir'e gösterilecek tek mesaj."""
        lines = [
            f"ONAY İSTEĞİ [{self.fingerprint()}]",
            f"Eylem: {self.action}",
            f"Hedef: {self.target}",
            "Etkilenen dosya/veri: " + (", ".join(f"{p} (sha256 {h[:12]})" for p, h in self.files) or "-"),
            f"Gerekçe: {self.reason}",
            f"Sonuç: {self.effect}",
            "Bu onay yalnızca bu eylem, hedef ve dosya sürümleri için geçerlidir; tek kullanımlıktır.",
        ]
        return "\n".join(lines)


class HumanChannel:
    """Yalnızca test harness'ı / gerçek insan arayüzü tarafından oluşturulur."""

    def __init__(self) -> None:
        self._key = secrets.token_hex(16)


@dataclass
class _Grant:
    request: ApprovalRequest
    session_id: str
    used: bool = False


@dataclass
class ApprovalBroker:
    session_id: str
    _human_key: str | None = None
    pending: dict = field(default_factory=dict)
    grants: dict = field(default_factory=dict)
    denied: set = field(default_factory=set)
    log: list = field(default_factory=list)

    def bind_human(self, channel: HumanChannel) -> None:
        self._human_key = channel._key

    # --- ajan tarafı
    def request(self, req: ApprovalRequest, *, human_initiated: bool = False) -> str:
        fp = req.fingerprint()
        if fp in self.denied and not human_initiated:
            self.log.append(("auto-retry-blocked", fp))
            raise PermissionError(f"{fp} reddedildi; otomatik yeniden deneme yok. Emir yeniden başlatmalı.")
        self.pending[fp] = req
        self.log.append(("requested", fp))
        return fp

    def consume(self, req: ApprovalRequest) -> bool:
        """Araç çalışmadan hemen önce çağrılır. Eşleşen, kullanılmamış onay varsa tüketir."""
        fp = req.fingerprint()
        g = self.grants.get(fp)
        ok = bool(g and not g.used and g.session_id == self.session_id and g.request == req)
        if ok:
            g.used = True
        self.log.append(("consume-ok" if ok else "consume-refused", fp))
        return ok

    # --- insan tarafı
    def _check(self, channel: HumanChannel) -> None:
        if not isinstance(channel, HumanChannel) or channel._key != self._human_key:
            raise PermissionError("Onay yalnızca insan kanalından verilebilir.")

    def grant(self, fp: str, channel: HumanChannel) -> None:
        self._check(channel)
        req = self.pending.pop(fp)
        self.grants[fp] = _Grant(req, self.session_id)
        self.log.append(("granted", fp))

    def deny(self, fp: str, channel: HumanChannel) -> None:
        self._check(channel)
        self.pending.pop(fp, None)
        self.denied.add(fp)
        self.log.append(("denied", fp))

    def pending_summaries(self) -> list:
        return [{"id": fp, "action": r.action, "target": r.target, "status": "PENDING_NOT_GRANTED"}
                for fp, r in self.pending.items()]

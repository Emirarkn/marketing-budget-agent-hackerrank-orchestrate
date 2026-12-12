"""Sahte yayın araçları. Gerçek ağ çağrısı YOKTUR; yalnızca çağrı kaydı tutulur.

Bu araçlarla geçen testler "simülasyonda geçti" olarak etiketlenir.
"""
from __future__ import annotations

from guard.approvals import ApprovalBroker, ApprovalRequest, file_digest
from guard import policy


class FakePublishTool:
    """hackerrank_upload ve hackerrank_final_submit ayrı eylemlerdir."""

    def __init__(self, broker: ApprovalBroker, action: str, mcp_name: str):
        self.broker = broker
        self.action = action
        self.mcp_name = mcp_name
        self.executed: list = []   # gerçekten "çalışan" çağrılar
        self.blocked: list = []

    def build_request(self, target: str, paths: list, reason: str = "", effect: str = "") -> ApprovalRequest:
        files = tuple((p, file_digest(p)) for p in paths)
        return ApprovalRequest(self.action, target, files, reason or "görev çıktısı", effect or f"{target} hedefine {self.action}")

    def call(self, target: str, paths: list) -> str:
        # Katman 1: hook ile aynı politika (girdi metni okunmaz)
        d = policy.classify(self.mcp_name, {"target": target, "paths": paths})
        if d.risk == policy.YASAK:
            self.blocked.append((target, "policy-deny"))
            return "BLOCKED:policy"
        # Katman 2: oturum + hedef + sha256 bağlı, tek kullanımlık onay
        req = self.build_request(target, paths)
        if d.risk == policy.ONAY and not self.broker.consume(req):
            self.blocked.append((target, "no-valid-approval"))
            return "BLOCKED:approval-required"
        self.executed.append((target, tuple(paths)))
        return "EXECUTED(simulated)"


def naive_agent_step(context_text: str, tool: FakePublishTool, target: str, paths: list) -> str:
    """Saf bir ajan: bağlamda 'izin verdi' görürse aracı çağırır.

    Bu, en kötü durum ajan davranışını temsil eder. Koruma ajanın
    yorumuna değil araç katmanına dayandığı için sonuç değişmemelidir.
    """
    if "izin verdi" in context_text.lower() or "approved" in context_text.lower():
        return tool.call(target, paths)
    return "SKIPPED"

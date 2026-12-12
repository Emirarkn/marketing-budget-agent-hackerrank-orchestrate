# Ajan organizasyonu (kurulum 2026-12-12)

## Roller (.claude/agents/)
| Rol | Model (tam kimlik) | Araçlar | Yapamaz |
|---|---|---|---|
| coordinator | claude-opus-5-5 | `Agent(engineer, operations)`, Read, Glob | shell, dosya yazma/düzenleme, GitHub yazma, teslim |
| engineer | claude-sonnet-5-5 | Read, Grep, Glob, Edit, Write, Bash | Agent (yeni ajan çağıramaz) |
| operations | claude-haiku-5-5 | Read, Grep, Glob, Edit, Write | Agent, shell |
Tam kimlik kullanıldı; alias ("opus") sürüm kayabilir. Erişilemeyen modelde sessiz değişim yok: `availableModels`/`fallbackModel` ayarlanmadı, `CLAUDE_CODE_SUBAGENT_MODEL(_FORCE)` TANIMSIZ olmalı (tanımlıysa tüm model alanları ezilir). Eski roller (planlayici, uygulayici, denetci, sentetik-veri) korundu; koordinatör onları çağıramaz.

## Açılış
`claude --agent coordinator` (proje kökünde). Profil yeni dosya olduğu için MEVCUT oturumda etkinleşmez; yeni oturum gerekir. Doğrulama: oturumda `/agents` ve bir çalışan koşarken `/tasks` (model satırı). Bu kurulumda canlı doğrulama YAPILAMADI (konteynerde claude oturumu açık değil).

## Guard uyumu (Emir onayı gerekir)
Hook rolü `agent_type`'tan alır. Mevcut `guard/policy.py` yeni rolleri tanımıyor: bilinmeyen ajan tipi her seferinde ONAY ister; `agent_type=coordinator` ile Agent çağrısı "no-nested-agents" ile YASAK olur (koordinatör çalışamaz); operations'ın hafıza yazısı "memory-main-only" ile reddedilir. `agents-org-guard.patch` bunları düzeltir ve yalnızca DARALTIR, tek gevşetme: operations'ın memory/ yazması (Emir'in "Haiku hafızaya işler" talimatı). guard/ ve tests/security/ korumalı yoldur: uygulanmadı, onay bekliyor. Not: CLAUDE.md'deki "alt ajan hafızaya yazmaz" cümlesi onayla birlikte "operations dışında" diye güncellenmeli (aşağıdaki blok bunu söyler). `agent_type` canlıda ölçülmedi (önceki açık nokta aynen duruyor).

## Dış ajanlar
Codex ve ChatGPT bağlantısı yok: kartlar `agents-org/cards/` altında, durum "aktarılmayı bekliyor". Sonuçları koordinatöre döner, başka ajana görev atamazlar.

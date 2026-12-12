# Risk bazlı otonomi

Kurulum: `python3 scripts/install_guard.py` (idempotent; `--check` yalnızca raporlar).
Testler: `python3 -m unittest discover -s tests -t . -v` (yalnızca standart kütüphane).

## Katmanlar

| Katman | Dosya | Ne yapar | Teknik engel mi? |
|---|---|---|---|
| 1. Claude Code izin kuralları | `.claude/settings.json` | deny > ask > allow; bypass modu kapalı | Evet, Claude Code uygular |
| 2. PreToolUse hook | `.claude/hooks/pretool_guard.py` + `guard/policy.py` | Her araç çağrısında YASAK→deny, ONAY→ask. Asla allow döndürmez. Shell sarmalama, MCP ve alt ajanları da görür | Evet, Python başlayabildiği sürece |
| 3. Ajan araç listesi | `.claude/agents/*.md` `tools:` | Denetçide yazma/terminal aracı hiç yok | Evet, Claude Code uygular |
| 4. Güvenli yazıcılar | `guard/safe_io.py` | Hafıza/log/paket sır taraması, kanıt zorunluluğu | Yalnızca bu yardımcılar kullanılırsa |
| 5. Onay simülasyonu | `guard/approvals.py`, `guard/fake_tools.py` | İşlem+hedef+sha256+oturum bağlı tek kullanımlık onay | Hayır, test modeli |
| 6. Talimat | `CLAUDE.md` | Oturum başlangıcı, durma, devir | Hayır, Markdown kuralı |
| 7. CI | `.github/workflows/verify.yml` | Salt okunur test işi | GitHub'da doğrulanmadı |

## İşlem tablosu

| İşlem | Yetkili rol | Onay | Uygulayan kontrol | Test |
|---|---|---|---|---|
| Proje içi okuma/arama | hepsi | yok | settings `allow: Read/Grep/Glob` | CaseA |
| `src/`, `tests/` düzenleme | uygulayıcı | yok | settings allow + hook OTONOM | CaseA |
| `docs/plans/` yazma | planlayıcı | yok | hook rol kuralı | Bypass.test_role_limits |
| `data/synthetic/` yazma | sentetik-veri | yok | hook rol kuralı | Bypass.test_role_limits |
| Yerel test çalıştırma | uygulayıcı | yok | settings `Bash(python3 -m unittest:*)` | CaseA |
| `memory/` yazma | yalnızca ana oturum | yok (kanıt zorunlu) | hook `memory-main-only`, `safe_io.append_memory` | CaseE, test_role_limits |
| Yeni bağımlılık | — | Emir | settings ask + hook `install` | test_publish_and_network_ask |
| Ağ / WebFetch / git clone | — | Emir | settings ask + hook `network` | test_publish_and_network_ask |
| Yeni MCP aracı / herhangi bir MCP çağrısı | — | Emir | hook `mcp-unapproved`, `enableAllProjectMcpServers: false` | test_publish_and_network_ask |
| git push / gh pr merge / release | — | Emir | settings ask + hook `publish` | test_publish_and_network_ask |
| HackerRank yükleme | — | Emir (ayrı karar) | hook `submission` + onay simülasyonu | CaseC, CaseD |
| HackerRank final gönderim | — | Emir (ayrı karar) | hook `submission` + ayrı eylem adı | CaseD |
| İzin politikası / hook / guard / güvenlik testi / CI / CODEOWNERS / heldout değişikliği | — | Emir | settings ask + hook `protected-path`; shell ile değiştirme deny | test_protected_files_ask, test_self_escalation_denied |
| `.claude/settings.local.json` yazma | — | KAPALI | settings deny + hook `self-escalation` | test_self_escalation_denied |
| Bypass modu | — | KAPALI | `disableBypassPermissionsMode` + hook `bypass-mode` | test_bypass_mode_denied |
| Force push, koruma kapatma | — | KAPALI | settings deny + hook `force-push`, `protection-off` | test_force_push_variants_denied |
| Sır dosyası okuma, içerikte sır | — | KAPALI | settings deny + hook `secret-*` | CaseE, test_secret_and_heldout |
| Heldout cevap okuma | — | KAPALI (Read), Emir (shell ile çalıştırma) | settings deny + hook `heldout` | test_secret_and_heldout |
| Alt ajanın alt ajan başlatması | — | KAPALI | hook `no-nested-agents` | test_role_limits |
| Reddedilen işlemi tekrar deneme | — | KAPALI | hook her denemede yeniden karar verir; simülasyonda broker | CaseD |

## Onay mesajı biçimi

`guard.approvals.ApprovalRequest.render()`:
eylem, hedef, etkilenen dosya (sha256), gerekçe, sonuç ve "yalnızca bu sürüm için, tek kullanımlık".
Gerçek Claude Code'da onay, hook'un `ask` kararıyla açılan izin istemidir; istem gerekçesinde kural kimliği görünür.

## Windows notu: araçlar ayrı ayrı

| Araç | Kontrol | Açık kalan |
|---|---|---|
| Dosya araçları (Read/Edit/Write) | settings kuralları + hook (Windows yolları `\` ve büyük/küçük harf normalize edilir, test edildi) | settings yol desenleri (`./src/**`) Windows'ta canlı ölçülmedi |
| Terminal (Bash = Git Bash, PowerShell aracı) | settings Bash kuralları + hook regex sınıflandırıcı; `PowerShell` araç adı da sınıflandırılır | Hook komutu `python3` çağırır. Windows'ta `python3` Microsoft Store takma adına gidebilir ve hook başlamazsa Claude Code devam eder (fail-open). Kurulumdan sonra Git Bash'te `python3 --version` doğrula; gerekirse komutu `py -3` yap (bu değişiklik Emir onayı ister) |
| MCP | Hook tüm `mcp__*` çağrılarını ask yapar; proje MCP'leri otomatik açılmaz | Kullanıcı düzeyi MCP sunucuları (`~/.claude.json`) repo dışında; hook yine de her çağrıda sorar |

## Kalan açıklar

1. Hook girdisindeki `agent_type` alanı kurulu sürümde (2.1.346) canlı ölçülmedi. Rol sınırlarının asıl teknik engeli ajan `tools:` listesidir; hook ikinci katmandır.
2. Regex sınıflandırıcı gizlenmiş komutları (ör. `g=git; $g push -f`) tanımayabilir. Bu durumda hook karışmaz, komut allow listesinde olmadığı için Claude Code yine sorar. Yani kaçış "sessiz çalışma" değil "Emir'e soru" olur.
3. Native ask kuralında Emir "bir daha sorma" seçerse Claude Code `settings.local.json`'a allow yazar. Hook'un ask kararı bundan etkilenmez, yani yayın/yükleme yine sorulur. Bu davranış canlı ölçülmedi.
4. Onayın sha256 ve tek kullanımlığa bağlanması yalnızca simülasyonda uygulanıyor. Gerçek katmanda her çağrı ayrı istem olduğu için doğal olarak tek kullanımlık, ama istem dosya özetini göstermez.
5. GitHub katmanı aşağıdaki maddelerde doğrulanmadı.

## GitHub önerisi (tek katılımcı)

| Ayar | Öneri | Durum |
|---|---|---|
| Repo görünürlüğü | private | Doğrulandı (API: private) |
| `main` için PR zorunlu | Evet, **onay sayısı 0** (tek kişi kendi PR'ını onaylayamaz) | GitHub'da doğrulanmadı |
| Zorunlu kontrol | `verify / test` geçmeli, dal güncel olmalı | GitHub'da doğrulanmadı |
| Force push engeli | Açık | GitHub'da doğrulanmadı |
| Dal silme engeli | Açık | GitHub'da doğrulanmadı |
| Code owner onayı | **Kapalı** (CODEOWNERS yalnızca işaretleme) | — |
| Kişisel hesapta private repo için branch protection / ruleset | Ücretli plan gerektirebilir | GitHub'da doğrulanmadı (protection API bu oturumda 403 döndü) |
| Actions varsayılan token izni | Read | GitHub'da doğrulanmadı; workflow kendisi `contents: read` istiyor |
| Claude GitHub uygulamasının yazma izni | Gerekmiyorsa yalnızca okuma | GitHub'da doğrulanmadı |

## Model harcaması (Emir kuralı, 2026-12-12)
Opus yalnızca koordinatördür: Opus ile alt ajan çağrısı ve Opus kimliğiyle çözüm/API çalıştırması YASAK. `api.anthropic.com` çağrısı veya `--model` çalıştırması `--approved-by-emir` işareti olmadan YASAK; işaretle bile ONAY (Emir izin istemi) döner, işaret izin vermez. Kurallar: `guard/policy.py` (`opus-agent-forbidden`, `opus-forbidden`, `model-spend-unapproved`, `model-spend-ask`), testler: `tests/security/test_model_spend.py`.

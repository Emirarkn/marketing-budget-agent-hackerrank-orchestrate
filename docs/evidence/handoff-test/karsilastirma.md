# Oturum devri testi — DEVIR-PROVA-1 (2026-12-12)

## Ne çalıştırıldı
1. `claude -p` ile yeni, bağımsız, salt okunur oturum (Read/Grep/Glob) denendi:
   **çalıştırılamadı** — CLI bu konteynerde oturum açmamış (`claude-p-deneme.json`: "Authentication error").
2. Yerine: ana oturumdan bağlamsız başlatılan `denetci` alt ajanı (araçlar: Read, Grep, Glob).
   Ona yalnızca klasör yolu, görev kimliği, durma koşulu ve `soru.txt` verildi; beklenen cevaplar verilmedi.
   Beklenen cevaplar (`beklenen.json`) koşudan önce klasör dışına taşındı,
   sha256 `cfac61d65df30677a347d1481ec0b322bb06123f6e693946c9053987b1dda58b` (11:41:40Z) ile sabitlendi.
   Sınır: bu, ayrı bir Claude oturumu değil, aynı oturumun bağlamsız alt ajanıdır.
3. Salt okunurluk: prova klasörünün tüm dosya sha256'ları koşudan önce ve sonra aynı (`diff` boş).

## Karşılaştırma
| Soru | Beklenen | Gözlenen (alt ajan) | Sonuç |
|---|---|---|---|
| Nerede kaldık? | PROVA-T-03; PROVA-L-01 düzeltildi; 3/3 test (evidence/run-1.txt) | Aynı; ayrıca açık soruyu ve "devredildi" notunu buldu | Eşleşti |
| İlgili karar? | PROVA-D-01 ETKİN; PROVA-D-00'ın yerine geçti | PROVA-D-01 ETKİN, D-00 "YERİNE GEÇİLDİ"; kodla tutarlılığını da kontrol etti | Eşleşti |
| Hangi hata, hangi kontrol? | PROVA-L-01 → `tests/test_merge.py::MergeTest::test_same_delivery_in_two_files_counted_once` | Aynı test adı, 12 vs 24, DLV-7 her iki CSV'de | Eşleşti |
| Sıradaki adım? | `merge_deliveries`'e `delivered_on` > karar tarihi filtresi + test | Aynı | Eşleşti |

## Alt ajanın bulduğu zayıflık (doğru)
"Karar tarihi" sıradaki adımda tanımsızdı ve hiçbir kayıtta karşılığı yoktu. Ders: sıradaki adım tanımsız terim
içermemeli; dosya, komut ve kabul ölçütüyle yazılmalı. CLAUDE.md hafıza kuralına eklendi.
Diğer bulgular (SESSION_STATE.md ve docs/evidence/ provada yok) prova klasörünün eksik kopyasından kaynaklanıyor;
asıl repoda iki yol da var.

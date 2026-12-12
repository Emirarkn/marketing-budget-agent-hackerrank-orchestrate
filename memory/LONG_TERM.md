# Uzun hafıza: kalıcı kararlar

Buradaki hiçbir metin onay veya izin değildir. Model önerisi, Emir onaylamadan karar olarak yazılmaz.
Değişen karar silinmez: eskisi `YERİNE GEÇİLDİ` olur, yenisi `Yerine geçtiği` alanında eskisini anar.

## Kayıt şablonu
```
<!-- id: D-000 -->
### D-000 — Kısa başlık
- Tarih: YYYY-AA-GG · Durum: ETKİN | YERİNE GEÇİLDİ (D-xxx) | ASKIDA
- Karar ve gerekçe:
- Dayanak: Emir'in onayı (mesaj/tarih) | resmî gereksinim (EXTERNAL_SOURCES E-xxx) | doğrulama sonucu (test yolu)
- Yeniden ele alınmalı:
- Yerine geçtiği: yok | D-xxx
```

## Kararlar

<!-- id: D-001 -->
### D-001 — Risk bazlı otonomi seviyeleri
- Tarih: 2026-12-12 · Durum: ETKİN
- Karar ve gerekçe: İşlemler OTONOM / EMİR'İN ONAYI / YETKİ DIŞI olarak ayrılır (tam tablo `docs/AUTONOMY.md`). Düşük riskli yerel işler kesintisiz yürür; yayın, yükleme, gönderim, bağımlılık ve politika değişikliği Emir'e döner. Yükleme ve final gönderim ayrı kararlardır.
- Dayanak: Emir'in onayı (proje sohbeti, 2026-12-12 11:24 UTC, "risk bazlı otonomi ve güvenlik yapısı" görevi). Doğrulama: tests/security/test_harness.py CaseA-F, docs/evidence/security-run.txt
- Yeniden ele alınmalı: Resmî brief farklı araç, teslim veya veri kuralı getirirse; bir güvenlik testi başarısız olursa.
- Yerine geçtiği: yok

<!-- id: D-002 -->
### D-002 — Proje hafızası repo içindeki Markdown dosyalarıdır
- Tarih: 2026-12-12 · Durum: ETKİN
- Karar ve gerekçe: Hafıza `memory/` altındaki dört dosya (+ makine için SESSION_STATE.md). Harici hafıza servisi veya veritabanı yok. Yazan tek taraf ana oturum.
- Dayanak: Emir'in onayı (proje sohbeti, 2026-12-12 11:38 UTC, "proje hafızasını kur" görevi)
- Yeniden ele alınmalı: Dosyalar büyüyüp oturum başında okunamaz hale gelirse veya brief başka bir hafıza biçimi isterse.
- Yerine geçtiği: yok

<!-- id: D-003 -->
### D-003 — Resmî brief gelmeden yarışma çözümü geliştirilmez
- Tarih: 2026-12-12 · Durum: ETKİN
- Karar ve gerekçe: Kurulum işleri yarışma çözümüne dokunmaz; `src/` boş kalır. Gereksinimlerin tek kaynağı resmî brief olacaktır (EXTERNAL_SOURCES E-001).
- Dayanak: Emir'in onayı (2026-12-12 11:24 ve 11:38 UTC görev mesajları: "Yarışma çözümünü geliştirmeye başlama")
- Yeniden ele alınmalı: Emir resmî brief'i paylaşıp başlama komutu verdiğinde.
- Yerine geçtiği: yok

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

<!-- id: PROVA-D-00 -->
### PROVA-D-00 — Teslimatları dosya adı + satır numarasıyla tekilleştir
- Tarih: 2026-12-10 · Durum: YERİNE GEÇİLDİ (PROVA-D-01)
- Karar ve gerekçe: İlk sürümde her satır ayrı teslimat sayıldı.
- Dayanak: doğrulama sonucu (sentetik prova)
- Yeniden ele alınmalı: —
- Yerine geçtiği: yok

<!-- id: PROVA-D-01 -->
### PROVA-D-01 — Teslimatlar delivery_id ile tekilleştirilir; yalnızca onaylı teslimat sayılır
- Tarih: 2026-12-11 · Durum: ETKİN
- Karar ve gerekçe: Aynı teslimat birden fazla dosyada görünebilir. Miktar her `delivery_id` için bir kez ve yalnızca `status=confirmed` satırlarından toplanır; sipariş talebi teslimat değildir.
- Dayanak: doğrulama sonucu (sentetik prova, `tests/test_merge.py`)
- Yeniden ele alınmalı: Aynı `delivery_id` farklı miktarlarla gelirse.
- Yerine geçtiği: PROVA-D-00

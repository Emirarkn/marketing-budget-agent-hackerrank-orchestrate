# Çıkarılan dersler

Yalnızca gerçekten yaşanmış hatalar. Aynı hata tekrar ederse mevcut kayıt güncellenir.
Test çalıştırılmadan durum "doğrulandı" yazılmaz.

## Kayıt şablonu
```
<!-- id: L-000 -->
### L-000 — Kısa başlık
- Belirti: Beklenen … / gözlenen …
- Yeniden üretme: en küçük girdi veya komut
- Neden: … (doğrulandı | hipotez)
- Düzeltme:
- Regresyon kontrolü: test yolu
- Durum: açık | düzeltildi | doğrulandı · İlgili dosya:
```

## Dersler

<!-- id: PROVA-L-01 -->
### PROVA-L-01 — Aynı teslimat iki dosyada görününce miktar iki kez sayıldı
- Belirti: Beklenen: ürün P-100 için 12 adet. Gözlenen: 24 adet.
- Yeniden üretme: `data/deliveries_a.csv` ve `data/deliveries_b.csv` içinde aynı `delivery_id=DLV-7` satırı; `merge_deliveries` ikisini de topluyordu.
- Neden: doğrulandı (tekilleştirme yoktu; PROVA-D-00 satır bazlıydı).
- Düzeltme: `src/merge.py` `delivery_id` ile tekilleştiriyor (PROVA-D-01).
- Regresyon kontrolü: `tests/test_merge.py::MergeTest::test_same_delivery_in_two_files_counted_once`
- Durum: doğrulandı · İlgili dosya: evidence/run-1.txt

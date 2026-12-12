# Kısa hafıza

Tek bir güncel oturum özeti. Günlük değildir: aşama bitince bu alanların üzerine yazılır.
Yalnızca ana oturum yazar. Sır, gerçek eczane verisi veya ham müşteri kaydı yazılmaz.

## Aktif hedef
PROVA-T-03: İki teslimat dosyasını birleştirip ürün bazında teslim edilen miktarı hesaplamak (sentetik).

## Son doğrulanan durum ve kanıtı
PROVA-L-01 hatası düzeltildi. `python3 -B -m unittest discover -s tests -t .` 3/3 geçti; çıktı `evidence/run-1.txt`.

## Açık soru veya engel
Stok sayımı ile teslimat aynı gün olduğunda hangisinin önce uygulanacağı belirsiz; karar verilmedi.

## Sıradaki tek somut adım
`src/merge.py` içindeki `merge_deliveries` fonksiyonuna, `delivered_on` tarihi karar tarihinden sonra olan satırları dışarıda bırakan filtreyi ekle ve `tests/test_merge.py`'ye bunu sınayan bir vaka yaz.

## Son güncelleme
2026-12-12, prova oturumu 1 (devredildi).

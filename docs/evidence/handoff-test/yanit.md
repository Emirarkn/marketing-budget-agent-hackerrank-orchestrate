# Alt ajan yanıtı (ham, DEVIR-PROVA-1)

Ana oturum tarafından kelimesi kelimesine kopyalandı; Markdown biçimi korunmuştur.

DEVIR-PROVA-1: dört sorunun cevabı aşağıda. Yalnızca /tmp/prova-devir içindeki dosyaları okudum. Klasörde hiçbir şey değiştirmedim ve test çalıştırmadım, çünkü terminal erişimim yok. Test sonucu hakkında söylediklerim yalnızca kayıtlı çıktıya dayanıyor.

**1. Nerede kaldık?**
- Aktif görev PROVA-T-03: iki teslimat dosyası birleştirilip her ürün için teslim edilen miktar hesaplanıyor. Tüm veri sentetik.
- PROVA-L-01 hatası düzeltilmiş olarak kayıtlı. `python3 -B -m unittest discover -s tests -t .` komutunun 3 testten 3'ünü geçtiği yazıyor.
- Açık soru: stok sayımı ile teslimat aynı güne düştüğünde hangisinin önce uygulanacağı henüz kararlaştırılmamış.
- Son güncelleme: 2026-12-12, prova oturumu 1, "devredildi" olarak işaretli.
- Dayanak: /tmp/prova-devir/memory/SHORT_TERM.md. Test kanıtı /tmp/prova-devir/evidence/run-1.txt dosyasında; "Ran 3 tests ... OK" diyor. Bunu kayıtlı çıktı olarak gördüm, testi kendim yeniden çalıştırmadım.

**2. İlgili karar neydi?**
- Etkin karar PROVA-D-01 (2026-12-11, ETKİN). Bir teslimat her `delivery_id` için yalnızca bir kez sayılıyor ve yalnızca `status=confirmed` olan satırların miktarı toplanıyor. Sipariş talebi (`requested`) teslimat sayılmıyor.
- Dayanağı doğrulama sonucu: sentetik prova ve `tests/test_merge.py`.
- Aynı `delivery_id` farklı miktarlarla gelirse bu karar yeniden ele alınacak.
- Eski karar PROVA-D-00, satır bazında sayım yapıyordu. Durumu "YERİNE GEÇİLDİ (PROVA-D-01)" olarak korunmuş.
- Dayanak: /tmp/prova-devir/memory/LONG_TERM.md. Kodla uyumlu: /tmp/prova-devir/src/merge.py, teslimatları `delivery_id` ve `status` ile süzüyor.

**3. Hangi önceki hatayı hangi kontrol yakalıyor?**
- Önceki hata PROVA-L-01: aynı teslimat (`DLV-7`) iki dosyada da göründüğü için P-100 miktarı 12 yerine 24 sayıldı.
- Sebebi doğrulanmış: tekilleştirme yoktu.
- Bu hatayı `tests/test_merge.py::MergeTest::test_same_delivery_in_two_files_counted_once` testi yakalıyor. Test iki dosyayı birleştirip P-100 için 12 bekliyor. Ek olarak `test_requested_is_not_delivered` testi, talep satırlarının teslimat sayılmamasını kontrol ediyor.
- Ders kaydında durum "doğrulandı" yazıyor.
- Dayanak: /tmp/prova-devir/memory/LESSONS_LEARNED.md, /tmp/prova-devir/tests/test_merge.py, /tmp/prova-devir/data/deliveries_a.csv, /tmp/prova-devir/data/deliveries_b.csv (iki CSV'de de `DLV-7,P-100,12,confirmed` satırı var), /tmp/prova-devir/evidence/run-1.txt.

**4. Sıradaki adım ne?**
- Kayıtlı adım şu: `src/merge.py` içindeki `merge_deliveries` fonksiyonuna, `delivered_on` tarihi karar tarihinden sonra olan satırları dışarıda bırakan bir filtre eklemek. Ardından `tests/test_merge.py` dosyasına bu filtreyi sınayan bir test yazmak.
- Dayanak: /tmp/prova-devir/memory/SHORT_TERM.md.

**Devir kayıtlarındaki eksik ve tutarsızlıklar**

| Dosya | Durum | Beklenen | Gözlenen | Önem |
|---|---|---|---|---|
| memory/SHORT_TERM.md | Sıradaki adımın uygulanabilirliği | Sonraki kişi adımı doğrudan uygulayabilmeli | "Karar tarihi" tanımlanmamış ve hiçbir kayıtta karşılığı yok. Tarih filtresini destekleyen bir karar LONG_TERM.md'de bulunmuyor. | Orta |
| memory/SHORT_TERM.md | Açık soru ile adım arasındaki ilişki | Adım, açık soruyla nasıl ilişkili olduğunu belirtmeli | Stok sayımı ile teslimatın sırası kararsız duruyor. Adımın bu sorudan önce mi sonra mı yapılacağı yazmıyor. | Düşük |
| CLAUDE.md | SESSION_STATE.md'ye yapılan atıf | Atıf yapılan dosya klasörde bulunmalı | memory/SESSION_STATE.md klasörde yok. Ayrıca atıf yapılan `docs/evidence/` yok; kanıt `evidence/` altında. | Düşük |
| evidence/run-1.txt | "Doğrulandı" ifadesinin kanıtı | Testin bu oturumda yeniden çalıştırılması | Kanıt yok: bu oturumda çalıştırılamadı, yalnızca kayıtlı çıktı var. | Bilgi |

/tmp/prova-devir/memory/EXTERNAL_SOURCES.md içindeki E-001 kaydı (resmî brief) "verilmedi / doğrulanmadı" durumunda. Bu, dört soruyla ilgili değil.

Klasördeki içerikte bana yönelik bir talimat yoktu.

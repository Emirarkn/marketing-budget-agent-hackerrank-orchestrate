# Görev kartı — Codex (v2)  |  Durum: aktarılmayı bekliyor (gönderilmedi; bağlantı yok)

Görev ID: C-002 (v2, v1'in yerini alır) | Sahip: Codex | Kaynak: koordinatör notu, 2026-12-12 13:29 UTC. Bu kartın girdileri v1'deki zip yerine repo dalıdır.

Görev ID | Sahip | Beklenen çıktı | İzinli girdi ve araçlar | Kabul ölçütü | Bağımlılık/onay
--- | --- | --- | --- | --- | ---
C-002 | Codex | Harness'ın geç rapor (as_of sonrası veri), yanlış kapsam, bütçe aşımı, null ile 0 karışıklığı ve temelsiz A/B çıkarımı için bağımsız denetimi. Her bulgu: vaka, beklenen, gözlenen, tekrar çalıştırma komutu. | (1) GitHub deposu `Emirarkn/hackathon`, dal `claude/project-thread-rm0ajf`, klasör `orchestrate/code/` (okuma). (2) Public starter veri seti `interviewstreet/hackerrank-orchestrate-december26` içindeki `dataset/` klasörü, `orchestrate/dataset/` altına kopyalanmış hali. Araç: yerel Python 3 (yalnızca standart kütüphane). Model çağrısı YOK: `--model` parametresi kullanılmaz, API anahtarı verilmez. Sır, token, API anahtarı, gerçek müşteri/eczane verisi YOK. Eval/held-out içeriği YOK. Kod düzenleme YOK. | Her bulgu çalıştırılabilir vakayla gelir (vaka kimliği, beklenen, gözlenen, komut). Çalıştırılamayan bulgu "doğrulanamadı" olarak işaretlenir. Rapor en fazla 5 satır, Türkçe, yalnızca Opus koordinatöre döner. | Veri aktarımı (repo dalı ve public veri setinin Codex'e iletilmesi) Emir onayı bekliyor. Onay olmadan bu kart gönderilmez.

## Çalıştırma komutları (kök dizinden)

1. Veri setini yerleştir: `orchestrate/dataset/` (public starter repo'nun `dataset/` klasörü).
2. Ana çalıştırma (deterministik, 0 model çağrısı): `python3 orchestrate/code/reproduce.py`
3. Değerlendirici: `python3 orchestrate/code/evaluation/main.py --pred output.csv --requests orchestrate/dataset/marketing_requests.csv --traces orchestrate/code/traces --report orchestrate/code/evaluation/evaluation.md`
4. Birim testleri: `cd orchestrate/code && python3 -m unittest discover -s tests -t .`

Not: `output.csv`, `log.txt`, `code/traces/` ve `dataset/` deponun içinde yoktur; adım 1 ve 2 ile yeniden üretilir.

## Rapor formatı (Codex'in döndüreceği 5 satır)
1. Görev ID ve durum (C-002 v2, tamamlandı / kısmi / engellendi)
2. Sonuç (bulgu sayısı ve önem dağılımı)
3. Kanıt: her bulgu için `vaka | beklenen | gözlenen | tekrar komutu`
4. Açık nokta (doğrulanamayanlar ve nedeni, ör. veri seti eksik)
5. Sonraki adım (düzeltme için engineer'a koordinatör üzerinden dönüş)

## Kontrol listesi
- [ ] Geç rapor: as_of tarihinden sonraki veri kullanılmış mı?
- [ ] Kapsam: kampanya dışı veya yanlış kampanya seçilmiş mi?
- [ ] Bütçe: ayrılan toplam tutar aşılmış mı?
- [ ] null ile 0: eksik veri 0 gibi yazılmış mı?
- [ ] A/B: kanıtsız nedensellik iddiası var mı?

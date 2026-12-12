# Görev kartı — Codex  |  Durum: aktarılmayı bekliyor (gönderilmedi; bağlantı yok)

Görev ID: C-002 | Sahip: Codex | Kaynak: koordinatör notu, T-OPS-2 (Haiku 5.5, 2026-12-12 16:21 +03)

Görev ID | Sahip | Beklenen çıktı | İzinli girdi ve araçlar | Kabul ölçütü | Bağımlılık/onay
--- | --- | --- | --- | --- | ---
C-002 | Codex | Harness'ın geç rapor (as_of sonrası veri), yanlış kapsam, bütçe aşımı, null ile 0 karışıklığı ve temelsiz A/B çıkarımı için bağımsız denetimi. Her bulgu için: vaka, beklenen sonuç, gözlenen sonuç, tekrar çalıştırma komutu. | Girdi 1: `/mnt/project-files/orchestrate/build/` içindeki en yeni `code-build*.zip` (şu an `code-build4.zip`, 2026-12-12 13:06). Girdi 2: public starter repo veri seti (`github.com/interviewstreet/hackerrank-orchestrate-december26`). Araç: salt okuma; kod düzenleme YOK, kod çalıştırma yalnızca yerel tekrar komutu için. Sır, token, API anahtarı YOK. Gerçek müşteri/eczane verisi YOK. | Her bulgu çalıştırılabilir vakayla gelir. Çalıştırılamayan bulgu "doğrulanamadı" olarak işaretlenir. Rapor en fazla 5 satır, Türkçe, yalnızca Opus koordinatöre döner. | Veri aktarımı kapsamı (zip ve public dataset'in Codex'e iletilmesi) Emir onayı bekliyor. Onay olmadan bu kart gönderilmez. Eval/held-out cevapları bu karta EKLENMEZ.

## Rapor formatı (Codex'in döndüreceği 5 satır)
1. Görev ID ve durum (C-002, tamamlandı / kısmi / engellendi)
2. Sonuç (bulgu sayısı ve önem dağılımı)
3. Kanıt: her bulgu için vaka | beklenen | gözlenen | komut
4. Açık nokta (doğrulanamayanlar ve nedeni)
5. Sonraki adım (ör. düzeltme için engineer'a koordinatör üzerinden dönüş)

## Bulgu tablosu şablonu
`vaka | beklenen | gözlenen | önem | tekrar çalıştırma komutu`

## Kontrol listesi
- [ ] Geç rapor: as_of tarihinden sonraki veri kullanılmış mı?
- [ ] Kapsam: 30 kampanya dışı veya yanlış kampanya seçilmiş mi?
- [ ] Bütçe: ayrılan toplam tutar aşılmış mı?
- [ ] null ile 0: eksik veri 0 gibi yazılmış mı?
- [ ] A/B: kanıtsız nedensellik iddiası var mı?

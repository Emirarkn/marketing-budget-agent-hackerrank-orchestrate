# Görev kartı — ChatGPT  |  Durum: aktarılmayı bekliyor (gönderilmedi; bağlantı yok)

Görev ID: G-002 | Sahip: ChatGPT | Kaynak: koordinatör notu, T-OPS-2 (Haiku 5.5, 2026-12-12 16:21 +03)

Görev ID | Sahip | Beklenen çıktı | İzinli girdi ve araçlar | Kabul ölçütü | Bağımlılık/onay
--- | --- | --- | --- | --- | ---
G-002 | ChatGPT | Seçilmiş kreatif önerilerin ve müşteri gerekçelerinin kanıttan çıkıp çıkmadığının incelemesi. Çıktı: kaynakla desteklenmeyen iddiaların kısa listesi. | Girdi: yalnızca Emir'in onayladığı sentetik kreatif öneri ve gerekçe metni, ilgili sentetik kanıt özeti. Araç: yok. Sır, token, gerçek müşteri verisi YOK. Eval/held-out içeriği YOK. | Her eleştiri özetteki somut bir cümleye dayanır. Dayanaksız iddia "varsayım" etiketiyle yazılır. Rapor en fazla 5 satır, Türkçe, yalnızca Opus koordinatöre döner. | Veri paylaşımı kapsamı Emir onayı bekliyor. Onay olmadan bu kart gönderilmez.

## Rapor formatı (ChatGPT'nin döndüreceği 5 satır)
1. Görev ID ve durum (G-002, tamamlandı / kısmi / engellendi)
2. Sonuç (desteklenmeyen iddia sayısı)
3. Kanıt: her iddia için iddia | özetteki ilgili cümle | "desteklenmiyor" veya "varsayım"
4. Açık nokta (kanıt eksikliği nedeniyle karar verilemeyen maddeler)
5. Sonraki adım (ör. kanıt eklenmesi için koordinatöre dönüş)

## Kontrol listesi
- [ ] Her kreatif önerinin dayandığı kanıt satırı var mı?
- [ ] Müşteri gerekçesi kanıtla tutarlı mı?
- [ ] Kanıtsız sayısal iddia var mı (yüzde, artış, kazanç)?

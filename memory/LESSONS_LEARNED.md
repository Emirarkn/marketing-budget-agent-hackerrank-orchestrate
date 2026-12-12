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

<!-- id: L-001 -->
### L-001 — Alt süreçte yeniden yazılan modül eski bytecode ile çalıştı
- Belirti: Beklenen: `src/calc.py` düzeltildikten sonra test geçmeli. Gözlenen: güvenlik harness'ı CaseA ilk koşuda `AssertionError: 1 != 0`.
- Yeniden üretme: Bir modülü `python3 -c 'import calc'` ile içe aktar, aynı saniye içinde aynı boyutta değiştir (`a - b` → `a + b`), tekrar içe aktar: eski sonuç (-1) döner.
- Neden: doğrulandı. `__pycache__` kaydı kaynak dosyanın saniye çözünürlüklü mtime ve boyutuyla doğrulanır; ikisi de aynı kaldığı için eski .pyc kullanıldı. Not: `-B` yalnızca .pyc yazmayı engeller, var olanı okumayı engellemez; düzeltme her koşuda `-B` kullanılmasıyla çalışır.
- Düzeltme: `tests/security/test_harness.py` CaseA alt süreci `python -B` ile çalıştırıyor.
- Regresyon kontrolü: `tests/security/test_harness.py::CaseA`
- Durum: doğrulandı (2026-12-12: CaseA ve tam paket geçti; yeniden üretme komutu elle çalıştırıldı) · İlgili dosya: docs/evidence/security-run.txt

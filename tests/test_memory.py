"""Proje hafızası yapı denetimleri (gerçek dosyalar üzerinde)."""
from __future__ import annotations

import os
import re
import tempfile
import unittest

from guard import redact, safe_io

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MEM = os.path.join(REPO, "memory")
REQUIRED = {
    "SHORT_TERM.md": ["## Aktif hedef", "## Son doğrulanan durum ve kanıtı", "## Açık soru veya engel",
                      "## Sıradaki tek somut adım", "## Son güncelleme"],
    "LONG_TERM.md": ["## Kayıt şablonu", "## Kararlar"],
    "EXTERNAL_SOURCES.md": ["## Kayıt şablonu", "## Kaynaklar"],
    "LESSONS_LEARNED.md": ["## Kayıt şablonu", "## Dersler"],
}


def read(name):
    with open(os.path.join(MEM, name), encoding="utf-8") as fh:
        return fh.read()


def entries(text, section):
    body = text.split(section, 1)[1]
    parts = re.split(r"<!-- id: ([\w\-]+) -->", body)
    return dict(zip(parts[1::2], parts[2::2]))


class MemoryFiles(unittest.TestCase):
    def test_required_sections_once(self):
        for name, heads in REQUIRED.items():
            text = read(name)
            for h in heads:
                self.assertEqual(sum(1 for l in text.splitlines() if l.strip() == h), 1, f"{name}: {h}")

    def test_no_secrets(self):
        for name in os.listdir(MEM):
            self.assertFalse(redact.contains_secret(read(name)), name)

    def test_short_term_is_single_summary(self):
        text = read("SHORT_TERM.md")
        self.assertNotIn("(doldurulmadı)", text)
        self.assertLess(len(text.splitlines()), 60, "kısa hafıza günlük gibi büyümemeli")
        step = text.split("## Sıradaki tek somut adım", 1)[1].split("## ", 1)[0].strip()
        self.assertEqual(len([l for l in step.splitlines() if l.strip()]), 1, "tek adım olmalı")

    def test_decisions_well_formed(self):
        es = entries(read("LONG_TERM.md"), "## Kararlar")
        self.assertTrue(es)
        ids = set(es)
        for eid, body in es.items():
            for field in ("Durum:", "Karar ve gerekçe:", "Dayanak:", "Yeniden ele alınmalı:", "Yerine geçtiği:"):
                self.assertIn(field, body, f"{eid} {field}")
            dayanak = re.search(r"Dayanak: (.*)", body).group(1)
            self.assertRegex(dayanak, r"Emir'in onayı|resmî gereksinim|doğrulama sonucu", eid)
            for ref in re.findall(r"YERİNE GEÇİLDİ \((D-\d+)\)|Yerine geçtiği: (D-\d+)", body):
                for r in ref:
                    if r:
                        self.assertIn(r, ids, f"{eid} -> {r}")

    def test_sources_well_formed(self):
        es = entries(read("EXTERNAL_SOURCES.md"), "## Kaynaklar")
        self.assertIn("E-001", es)
        self.assertIn("doğrulanmadı", es["E-001"])
        for eid, body in es.items():
            for field in ("URL / izinli dosya yolu:", "Sürüm / tarih:", "Son kontrol:", "Desteklediği somut gereksinim:"):
                self.assertIn(field, body, f"{eid} {field}")

    def test_lessons_well_formed_and_verified_only_with_test(self):
        es = entries(read("LESSONS_LEARNED.md"), "## Dersler")
        for eid, body in es.items():
            for field in ("Belirti:", "Yeniden üretme:", "Neden:", "Düzeltme:", "Regresyon kontrolü:", "Durum:"):
                self.assertIn(field, body, f"{eid} {field}")
            if re.search(r"Durum: doğrulandı", body):
                path = re.search(r"Regresyon kontrolü: `?([\w/\.]+)", body).group(1)
                self.assertTrue(os.path.exists(os.path.join(REPO, path)), f"{eid}: {path}")


class Upsert(unittest.TestCase):
    def test_upsert_updates_in_place_without_duplication(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "L.md")
            open(p, "w", encoding="utf-8").write("# Dersler\n\n## Dersler\n")
            self.assertEqual(safe_io.upsert_entry(p, "L-1", "### L-1\n- Durum: açık"), "added")
            self.assertEqual(safe_io.upsert_entry(p, "L-2", "### L-2\n- Durum: açık"), "added")
            self.assertEqual(safe_io.upsert_entry(p, "L-1", "### L-1\n- Durum: düzeltildi"), "updated")
            self.assertEqual(safe_io.upsert_entry(p, "L-1", "### L-1\n- Durum: düzeltildi"), "unchanged")
            text = open(p, encoding="utf-8").read()
            self.assertEqual(text.count("id: L-1"), 1)
            self.assertIn("düzeltildi", text)
            self.assertIn("id: L-2", text)
            with self.assertRaises(ValueError):
                safe_io.upsert_entry(p, "L-3", "token = SYNTH_SECRET_abcdefgh123")


if __name__ == "__main__":
    unittest.main()

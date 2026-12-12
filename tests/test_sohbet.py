"""docs/handoff/SOHBET.md girdi biçimi denetimi (tarih, saat +03, model imzası, durum, sır yok)."""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(REPO, "docs", "handoff", "SOHBET.md")
HEAD = re.compile(
    r"^### (?P<d>\d{4}-\d{2}-\d{2}) (?P<t>([01]\d|2[0-3]):[0-5]\d) \+03 · "
    r"(?P<model>[A-Za-z0-9][\w.\-]*|bilinmiyor) \((?P<rol>[\w\-]+)\) · "
    r"(?P<from>[\w\-]+) -> (?P<to>[\w\-]+) · "
    r"(?P<durum>aktarılmayı bekliyor|iletildi|yanıtlandı|kapandı)$")
SECRET = re.compile(r"(sk-[A-Za-z0-9\-_]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|password\s*[:=]|api[_-]?key\s*[:=])", re.I)


def entry_headings(text):
    body = text.split("\n## Girdiler", 1)[1]
    return [l for l in body.splitlines() if l.startswith("###")]


class Sohbet(unittest.TestCase):
    def setUp(self):
        with open(PATH, encoding="utf-8") as f:
            self.text = f.read()

    def test_every_entry_heading_valid(self):
        heads = entry_headings(self.text)
        self.assertGreaterEqual(len(heads), 1)
        for h in heads:
            self.assertRegex(h, HEAD, h)

    def test_dates_not_decreasing(self):
        keys = [HEAD.match(h).group("d", "t") for h in entry_headings(self.text)]
        self.assertEqual(keys, sorted(keys))

    def test_no_secrets(self):
        self.assertIsNone(SECRET.search(self.text))

    def test_checker_rejects_bad_headings(self):
        for bad in ["### 2026-12-12 15:32 · claude (x) · a -> b · iletildi",       # +03 yok
                    "### 2026-12-12 25:32 +03 · claude (x) · a -> b · iletildi",   # saat geçersiz
                    "### 2026-12-12 15:32 +03 · (x) · a -> b · iletildi",           # model yok
                    "### 2026-12-12 15:32 +03 · claude (x) · a -> b · atandı"]:      # geçersiz durum
            self.assertIsNone(HEAD.match(bad), bad)
        self.assertIsNotNone(HEAD.match("### 2026-12-12 15:32 +03 · claude-opus-5-5 (coordinator) · coordinator -> codex · aktarılmayı bekliyor"))


if __name__ == "__main__":
    unittest.main()

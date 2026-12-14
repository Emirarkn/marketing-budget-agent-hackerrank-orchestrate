from tests._data import require_dataset
require_dataset()
import csv, os, unittest
from agent.tools import Tools, DATASET
from agent.comparisons import brief_terms


class BriefIndex(unittest.TestCase):
    def test_all_30_campaigns_resolve(self):
        t = Tools()
        ids = {r["campaign_id"] for r in csv.DictReader(open(os.path.join(DATASET, "marketing_requests.csv"), encoding="utf-8"))}
        self.assertEqual(len(ids), 30)
        for cid in sorted(ids):
            txt = t.get_brief(cid)
            self.assertIn(cid, txt)
            bt = brief_terms(txt)
            self.assertIsNotNone(bt["total"], cid)
            self.assertIsNotNone(bt["testing_allowance"], cid)
            self.assertLessEqual(bt["testing_allowance"], bt["total"], cid)

    def test_missing_brief_fails_loudly(self):
        with self.assertRaises(KeyError):
            Tools().get_brief("campaign_99")


if __name__ == "__main__":
    unittest.main()

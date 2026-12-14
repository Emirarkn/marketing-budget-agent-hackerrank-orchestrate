from tests._data import require_dataset
require_dataset()
import csv, json, os, re, subprocess, sys, tempfile, unittest

CODE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATASET = os.environ.get("ORCH_DATASET") or os.path.abspath(os.path.join(CODE, "..", "dataset"))
NAMED = {"case_55": "ad_46", "case_109": "ad_58", "case_119": "ad_54", "case_124": "ad_113", "case_168": "ad_28",
         "case_172": "ad_75", "case_281": "ad_135", "case_482": "ad_102", "case_571": "ad_21", "case_578": "ad_107"}


class AbTarget(unittest.TestCase):
    def test_test_targets_the_ad_the_question_names(self):
        tmp = tempfile.mkdtemp()
        out = os.path.join(tmp, "o.csv")
        subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--out", out, "--traces", os.path.join(tmp, "t"), "--no-cache"],
                       check=True, capture_output=True, env=dict(os.environ, ORCH_DATASET=DATASET))
        rows = {r["case_id"]: r for r in csv.DictReader(open(out, encoding="utf-8"))}
        req = {r["case_id"]: r for r in csv.DictReader(open(os.path.join(DATASET, "marketing_requests.csv"), encoding="utf-8"))}
        for cid, ad in NAMED.items():
            cmp_ = [c for c in json.loads(rows[cid]["comparisons_json"]) if c["status"] == "proposed"]
            self.assertEqual(len(cmp_), 1, cid)
            self.assertIn(ad, cmp_[0]["arms"][0], cid)
            self.assertEqual({c["ad_variant_id"] for c in json.loads(rows[cid]["creative_recommendations_json"])}, {ad}, cid)
        pending = 0
        for cid, r in req.items():
            m = re.search(r"follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero", r["question"])
            if not m or cid in NAMED:
                continue
            pending += 1
            self.assertFalse([c for c in json.loads(rows[cid]["comparisons_json"]) if c["status"] == "proposed"], cid)
            self.assertEqual(json.loads(rows[cid]["creative_recommendations_json"]), [], cid)  # no creative test while the named ad is pending
        self.assertEqual(pending, 10)


if __name__ == "__main__":
    unittest.main()

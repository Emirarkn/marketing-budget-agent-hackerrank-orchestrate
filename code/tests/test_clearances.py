from tests._data import DS
"""Visual clearance verdicts (frames read by a model session, applied by code): case_127 and case_246."""
import csv, json, os, subprocess, sys, tempfile, unittest

CODE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


HAVE = os.path.exists(os.path.join(DS, "marketing_requests.csv")) and os.path.exists(os.path.join(CODE, "clearances", "visual_clearances.jsonl"))


class Clearances(unittest.TestCase):
    @unittest.skipUnless(HAVE, "needs the dataset and a recorded clearances/visual_clearances.jsonl (not shipped)")
    def test_uncleared_footage_is_not_funded(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "o.csv")
        r = subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--only", "case_127,case_246", "--out", out, "--traces", os.path.join(d, "t")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, encoding="utf-8") as f:
            rows = {x["case_id"]: x for x in csv.DictReader(f)}
        self.assertEqual([a["ad_variant_id"] for a in json.loads(rows["case_127"]["allocations_json"])], ["ad_196"])
        self.assertEqual([a["ad_variant_id"] for a in json.loads(rows["case_246"]["allocations_json"])], ["ad_206"])
        self.assertIn("not cleared by the signed handoff", rows["case_127"]["rationale"])

    def test_bad_verdict_line_is_rejected(self):
        from agent import clearances
        p = os.path.join(tempfile.mkdtemp(), "v.jsonl")
        open(p, "w").write('{"case_id":"case_1","ad_id":"ad_1","cleared":"no","evidence":"x"}\n')
        with self.assertRaises(ValueError):
            clearances.load(p)


if __name__ == "__main__":
    unittest.main()

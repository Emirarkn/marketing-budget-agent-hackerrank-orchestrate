import json, os, subprocess, sys, tempfile, unittest, csv
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "..")
sys.path.insert(0, CODE)
from agent.tools import DATASET


class Annotations(unittest.TestCase):
    def test_three_hand_written(self):
        with tempfile.TemporaryDirectory() as td:
            out, tr = os.path.join(td, "o.csv"), os.path.join(td, "tr")
            p = subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--cases", "sample", "--only", "case_01,case_12,case_03",
                                "--annotations", os.path.join(HERE, "fixtures", "annotations_3.jsonl"), "--out", out, "--traces", tr],
                               capture_output=True, text=True, env=dict(os.environ, ORCH_DATASET=DATASET))
            self.assertEqual(p.returncode, 0, p.stderr)
            rows = {r["case_id"]: r for r in csv.DictReader(open(out, newline="", encoding="utf-8"))}
            self.assertIn("Seattle's best opening moment", rows["case_01"]["rationale"])
            self.assertEqual(json.loads(rows["case_01"]["creative_recommendations_json"])[0]["source_id"], "video-segment_02")
            self.assertTrue(rows["case_12"]["rationale"].startswith("Fund ad_53 in both"))
            self.assertNotIn("$999", rows["case_03"]["rationale"])      # rejected: falls back to the template
            t3 = json.load(open(os.path.join(tr, "case_03.json")))["annotation"]
            self.assertFalse(t3["used"])
            self.assertIn("999", " ".join(t3["errors"]))
            self.assertTrue(json.load(open(os.path.join(tr, "case_01.json")))["annotation"]["used"])
            s = json.load(open(os.path.join(CODE, "run_summary.json")))["annotations"]
            self.assertEqual((s["used"], s["rejected"], s["missing"]), (2, 1, 0))

    def test_model_and_annotations_are_exclusive(self):
        p = subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--annotations", "x.jsonl", "--model", "claude-sonnet-5-5", "--approved-by-emir"], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()

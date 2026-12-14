from tests._data import require_dataset
require_dataset()
"""Named acceptance test: the official Starbucks worked sample (case_01) and the rules listed in the brief.
Runs the real entry point (main.py) with model calls off; needs the dataset (../dataset or ORCH_DATASET)."""
import csv, json, os, subprocess, sys, tempfile, unittest

CODE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def run(cases, ids):
    d = tempfile.mkdtemp()
    out = os.path.join(d, "o.csv")
    r = subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--cases", cases, "--only", ",".join(ids), "--out", out,
                        "--traces", os.path.join(d, "t")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return {x["case_id"]: x for x in csv.DictReader(open(out, encoding="utf-8"))}


def J(row, k):
    return json.loads(row[k])


class Case01(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run("sample", ["case_01", "case_636", "case_637"])
        cls.c1 = cls.r["case_01"]

    def test_budget_equation_55_110_15(self):
        amounts = {a["ad_variant_id"] + "@" + a["scope"]["scope_id"]: a["allocation_usd"] for a in J(self.c1, "allocations_json")}
        self.assertEqual(amounts, {"ad_12@scope_110": 55, "ad_13@scope_29": 110})
        self.assertEqual(float(self.c1["unallocated_budget_usd"]), 15)
        self.assertEqual(sum(amounts.values()) + float(self.c1["unallocated_budget_usd"]), 180)

    def test_a_boston_video_excluded_for_12_over_10(self):
        m = {(x["ad_variant_id"], x["scope"]["scope_id"]): x for x in J(self.c1, "decision_metrics_json")}
        s = m[("ad_13", "scope_110")]["secondary"]
        self.assertEqual((s["value"], s["limit"], s["meets_limit"]), (12, 10, False))
        self.assertNotIn("ad_13@scope_110", [a["ad_variant_id"] + "@" + a["scope"]["scope_id"] for a in J(self.c1, "allocations_json")])
        self.assertIn("ad_13 in Boston fails: 12% seven day uninstall rate", self.c1["rationale"])
        self.assertIn("against the 10% limit", self.c1["rationale"])

    def test_b_seattle_text_secondary_stays_null_pending(self):
        m = {(x["ad_variant_id"], x["scope"]["scope_id"]): x for x in J(self.c1, "decision_metrics_json")}
        s = m[("ad_12", "scope_29")]["secondary"]
        self.assertIsNone(s["value"])
        self.assertIsNone(s["meets_limit"])
        self.assertEqual(s["status"], "pending")
        self.assertIn("secondary-report_04 is pending", self.c1["rationale"])

    def test_c_creative_proposes_0003_0004_video_opening_with_segment_evidence(self):
        c = J(self.c1, "creative_recommendations_json")
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]["ad_variant_id"], c[0]["element"], c[0]["reference"]), ("ad_13", "video opening", "00:03–00:04"))
        self.assertEqual(c[0]["source_id"], "video-segment_02")
        self.assertIn("video-segment_02", [e["source_id"] for e in J(self.c1, "evidence_refs_json")])
        p = [x for x in J(self.c1, "comparisons_json") if x["status"] == "proposed"]
        self.assertEqual(len(p), 1)
        self.assertIsNone(p[0]["comparison_id"])
        # the on-screen "phone shot" wording needs reading the frame: added only by the annotation/model layer, not by code

    def test_e_proposed_test_cost_is_computed_and_not_subtracted_from_unallocated(self):
        for cid, avail, fits in (("case_636", 60, True), ("case_637", 30, False)):
            row = self.r[cid]
            t = [x for x in J(row, "comparisons_json") if x["status"] == "proposed"][0]
            self.assertEqual((t["estimated_cost_usd"], t["available_for_test_usd"], t["fits_budget"]), (50, avail, fits))
            rollout = sum(a["allocation_usd"] for a in J(row, "allocations_json"))
            self.assertEqual(float(row["unallocated_budget_usd"]), avail)  # = budget - rollout; the test cost is not taken out
            self.assertEqual(t["available_for_test_usd"], float(row["unallocated_budget_usd"]))
            self.assertGreaterEqual(rollout, 0)


class MultiElementAndFee(unittest.TestCase):
    def test_d_multi_element_ab_is_framed_at_whole_ad_level(self):
        r = run("scored", ["case_77"])["case_77"]
        a = [x for x in J(r, "comparisons_json") if x["status"] == "analyzed"][0]
        self.assertEqual(a["varied"], ["copy", "CTA"])
        self.assertIn("supports only the full ads, not any one element", a["finding"])
        self.assertNotIn("Only the recorded change", a["finding"])

    def test_e_setup_fee_is_added_once(self):
        r = run("scored", ["case_121"])["case_121"]  # $27 media per arm plus a one-time $6 setup fee
        t = [x for x in J(r, "comparisons_json") if x["status"] == "proposed"][0]
        self.assertEqual(t["estimated_cost_usd"], 60)
        self.assertTrue(t["fits_budget"])


if __name__ == "__main__":
    unittest.main()

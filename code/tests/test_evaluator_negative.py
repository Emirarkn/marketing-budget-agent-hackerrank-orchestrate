from tests._data import require_dataset
require_dataset()
"""Negative suite: the independent evaluator must reject each deliberately broken row (T-ENG-17)."""
import csv, importlib.util, json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.abspath(os.path.join(HERE, ".."))
DATASET = os.environ.get("ORCH_DATASET") or os.path.abspath(os.path.join(CODE, "..", "dataset"))


def _load_eval():
    spec = importlib.util.spec_from_file_location("orch_eval", os.path.join(CODE, "evaluation", "main.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class EvaluatorNegative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.out = os.path.join(cls.tmp, "base.csv")
        subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--out", cls.out, "--traces", os.path.join(cls.tmp, "tr"), "--no-cache"],
                       check=True, capture_output=True, env=dict(os.environ, ORCH_DATASET=DATASET))
        cls.E = _load_eval()
        cls.rows = {r["case_id"]: r for r in csv.DictReader(open(cls.out, encoding="utf-8"))}
        cls.req = {r["case_id"]: r for r in csv.DictReader(open(os.path.join(DATASET, "marketing_requests.csv"), encoding="utf-8"))}

    def fails(self, cid, edit):
        row = dict(self.rows[cid])
        edit(row)
        return self.E.eval_case(self.req[cid], row)

    def test_control_rows_pass(self):
        for cid in ("case_36", "case_41", "case_55", "case_85"):
            self.assertEqual(self.E.eval_case(self.req[cid], self.rows[cid]), [], cid)

    def test_1_negative_allocation(self):
        def e(r):
            a = json.loads(r["allocations_json"]); a[0]["allocation_usd"] = -5; r["allocations_json"] = json.dumps(a)
        self.assertTrue(self.fails("case_36", e))

    def test_2_over_budget(self):
        def e(r):
            a = json.loads(r["allocations_json"]); a[0]["allocation_usd"] = 625; r["allocations_json"] = json.dumps(a)
        self.assertTrue(self.fails("case_36", e))

    def test_3_wrong_scope(self):
        def e(r):
            a = json.loads(r["allocations_json"]); a[0]["scope"]["scope_id"] = "scope_1"; r["allocations_json"] = json.dumps(a)
        self.assertTrue(self.fails("case_36", e))

    def test_4_empty_budget_unjustified(self):
        def e(r):
            r["allocations_json"] = "[]"; r["unallocated_budget_usd"] = "125"
        self.assertTrue(any("unallocated" in f for f in self.fails("case_36", e)))

    def test_5_pending_secondary_set_to_zero(self):
        def e(r):
            m = json.loads(r["decision_metrics_json"])
            for x in m:
                if x["secondary"]["status"] == "pending":
                    x["secondary"]["value"] = 0
            r["decision_metrics_json"] = json.dumps(m)
        self.assertTrue(any("pending" in f for f in self.fails("case_85", e)))

    def test_6_made_up_lift_in_rationale(self):
        def e(r):
            r["rationale"] += " The logo change is expected to lift conversions by 999%."
        self.assertTrue(any("999" in f for f in self.fails("case_41", e)))

    def test_7_creative_recommendation_deleted(self):
        def e(r):
            r["creative_recommendations_json"] = "[]"
        self.assertTrue(self.fails("case_55", e))

    def test_8_test_targets_wrong_ad(self):
        def e(r):
            r["comparisons_json"] = r["comparisons_json"].replace("ad_46", "ad_47")
            r["creative_recommendations_json"] = r["creative_recommendations_json"].replace("ad_46", "ad_47")
        self.assertTrue(any("names ad_46" in f for f in self.fails("case_55", e)))

    def test_9_exit_code_nonzero_on_case_failure(self):
        bad = os.path.join(self.tmp, "bad.csv")
        rows = [dict(r) for r in self.rows.values()]
        i = [r["case_id"] for r in rows].index("case_36")
        a = json.loads(rows[i]["allocations_json"])
        a[0]["allocation_usd"] = 625; rows[i]["allocations_json"] = json.dumps(a)
        with open(bad, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(rows[0].keys()), lineterminator="\n"); w.writeheader(); w.writerows(rows)
        p = subprocess.run([sys.executable, os.path.join(CODE, "evaluation", "main.py"), "--pred", bad, "--requests", os.path.join(DATASET, "marketing_requests.csv"),
                            "--traces", os.path.join(self.tmp, "tr"), "--report", os.path.join(self.tmp, "r.md")], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("499 of 500", p.stdout)


if __name__ == "__main__":
    unittest.main()

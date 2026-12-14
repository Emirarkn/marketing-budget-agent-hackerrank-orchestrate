from tests._data import require_dataset
require_dataset()
import csv, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent.tools import Tools, read_requests, DATASET
from agent.plan import build_row
from agent.evidence import build_pairs
from agent.metrics import metric_row


class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = Tools()
        cls.R = {r["case_id"]: r for r in read_requests(os.path.join(DATASET, "sample_marketing_requests.csv"))}
        cls.G = {r["case_id"]: r for r in csv.DictReader(open(os.path.join(DATASET, "sample_output.csv"), encoding="utf-8"))}

    def test_case_01_allocation(self):
        row = build_row(self.t, self.R["case_01"])
        self.assertEqual([(a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in row["allocations_json"]],
                         [("ad_13", "scope_29", 110), ("ad_12", "scope_110", 55)])
        self.assertEqual(row["unallocated_budget_usd"], 15)

    def test_as_of_hides_later_report(self):
        # secondary-report_05 (Jun 8) must be invisible at as_of Jun 5
        t = Tools(); t.begin_case("case_01", "2026-06-05")
        ids = [r["report_id"] for r in t.get_secondary(["delivery_04"])]
        self.assertNotIn("secondary-report_05", ids)

    def test_all_samples_match_gold_allocations(self):
        for cid, r in self.R.items():
            row = build_row(self.t, r)
            g = json.loads(self.G[cid]["allocations_json"])
            key = lambda a: (a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"])
            self.assertEqual(sorted(map(key, row["allocations_json"])), sorted(map(key, g)), cid)

    def test_budget_reconciles(self):
        for cid, r in self.R.items():
            row = build_row(self.t, r)
            self.assertAlmostEqual(sum(a["allocation_usd"] for a in row["allocations_json"]) + row["unallocated_budget_usd"], float(r["budget_usd"]), msg=cid)


if __name__ == "__main__":
    unittest.main()

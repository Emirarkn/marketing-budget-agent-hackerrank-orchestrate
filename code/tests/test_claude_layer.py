from tests._data import require_dataset
require_dataset()
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agent import claude_layer as CL
from agent.llm import Client
from agent.tools import Tools, read_requests, DATASET
from agent.plan import build_row, apply_llm


def fake(script):
    it = iter(script)
    def tr(body):
        return {"content": next(it), "stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5}}
    return tr


def use(i, name, inp):
    return {"type": "tool_use", "id": "t%d" % i, "name": name, "input": inp}


class T(unittest.TestCase):
    def setUp(self):
        self.t = Tools()
        self.r = read_requests(os.path.join(DATASET, "sample_marketing_requests.csv"))[0]
        self.ctx = {}
        self.row = build_row(self.t, self.r, self.ctx)
        self.facts, self.brief = CL.make_facts(self.row, self.ctx, "")
        self.t.begin_case(self.r["case_id"], self.r["as_of"])

    def run_script(self, script):
        c = Client(transport=fake(script))
        return CL.run_case(c, self.t, self.facts, self.brief)

    def test_invalid_then_valid(self):
        bad = {"rationale": "Fund $999 on ad_999.", "intent": {"creative": True, "new_test": True, "analyze_completed": True}, "creative": None}
        good = dict(bad, rationale="Fund ad_12 in Boston for $55.")
        res = self.run_script([[use(1, "submit_result", bad)], [use(2, "submit_result", good)]])
        self.assertTrue(res["ok"]); self.assertEqual(len(res["errors"]), 1); self.assertIn("ad_999", res["errors"][0])

    def test_two_failures_fall_back(self):
        bad = {"rationale": "$999", "intent": {}, "creative": None}
        res = self.run_script([[use(1, "submit_result", bad)], [use(2, "submit_result", bad)]])
        self.assertFalse(res["ok"])

    def test_tool_guards_and_frame(self):
        sb = CL.Sandbox(self.t, self.facts)
        self.assertTrue(sb.run("get_ad_details", {"ad_id": "ad_1"})[1])
        ad = [a for a in self.facts["allowed_ad_ids"] if self.t.get_ad(a)["media_path"]][0]
        self.assertTrue(sb.run("view_media", {"ad_id": "ad_12"})[1])
        c, err = sb.run("view_media", {"ad_id": ad, "t_ms": 3000})
        self.assertFalse(err); self.assertEqual(c[0]["type"], "image")

    def test_allocations_untouched(self):
        before = json.dumps([self.row["allocations_json"], self.row["decision_metrics_json"]])
        apply_llm(self.row, self.ctx, {"rationale": "x ad_12", "creative": None})
        self.assertEqual(before, json.dumps([self.row["allocations_json"], self.row["decision_metrics_json"]]))


if __name__ == "__main__":
    unittest.main()

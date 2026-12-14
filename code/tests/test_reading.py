"""Model reader, condition reader, strict mode and consistency flags, all with a fake transport: no API call, no dataset."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agent import reading as RD, conditions as COND, parse_request as P, consistency as CS
from agent.llm import Client

Q = "Put $120 across ad_09 and ad_11. Count $22 per qualifying unit for ad_09 and $25 for ad_11. Draft a follow-up test of the opening line."
GOOD = {"wants_creative": True, "wants_new_test": True, "test_related": True,
        "contributions": [{"ad_id": "ad_09", "usd": 22}, {"ad_id": "ad_11", "usd": 25}], "min_outcomes": 0, "alternatives": False,
        "shared_cap": None, "zero_count_ad": None, "draft_question": None, "per_arm_usd": None, "setup_fee_usd": None}


def fake(*replies):
    it = iter(replies)

    def transport(body):
        return {"content": [{"type": "tool_use", "id": "t", "name": body["tools"][0]["name"], "input": next(it)}], "usage": {}}
    return Client(model="claude-haiku-5-5", transport=transport)


class Reading(unittest.TestCase):
    def tearDown(self):
        P.READINGS.clear(); P.STRICT = False; COND.READINGS.clear()

    def test_valid_reading_is_accepted(self):
        self.assertEqual(RD.validate(GOOD, Q), [])

    def test_invented_numbers_and_ads_are_rejected(self):
        bad = dict(GOOD, contributions=[{"ad_id": "ad_77", "usd": 22}], min_outcomes=99)
        e = " ".join(RD.validate(bad, Q))
        self.assertIn("ad_77", e); self.assertIn("min_outcomes", e)

    def test_retry_then_accept(self):
        bad = dict(GOOD, contributions=[{"ad_id": "ad_09", "usd": 31}])
        r, src, errs = RD.read_question(fake(bad, GOOD), {"case_id": "c", "question": Q, "as_of": "2026-01-01"})
        self.assertEqual((src, errs), ("model", []))

    def test_two_failures_fall_back_visibly(self):
        bad = dict(GOOD, min_outcomes=99)
        r, src, errs = RD.read_question(fake(bad, bad), {"case_id": "c", "question": Q, "as_of": "2026-01-01"})
        self.assertEqual(src, "regex_fallback"); self.assertTrue(errs)

    def test_registered_reading_decides_and_strict_refuses_without_one(self):
        P.READINGS[Q] = dict(GOOD, wants_creative=False, wants_new_test=False)
        self.assertFalse(P.wants_test(Q)); self.assertEqual(P.contributions(Q), {"ad_09": 22.0, "ad_11": 25.0})
        P.STRICT = True
        with self.assertRaises(LookupError):
            P.wants_test("some other question")

    def test_disagreements_are_listed_not_resolved(self):
        d = RD.disagreements(dict(GOOD, wants_creative=False), P.regex_reading(Q, "2026-01-01"))
        self.assertIn("wants_creative", d)


class Conditions(unittest.TestCase):
    def tearDown(self):
        COND.READINGS.clear()

    ad = {"cta": "Install Now", "media_path": ""}

    def test_check_against_ad_data(self):
        self.assertEqual(COND.check({"required_cta": "Install Now", "media_required": "none", "other_conditions": []}, self.ad), "pass")
        self.assertEqual(COND.check({"required_cta": "Book Now", "media_required": None, "other_conditions": []}, self.ad), "fail")
        self.assertEqual(COND.check({"required_cta": None, "media_required": "video", "other_conditions": []}, self.ad), "fail")
        self.assertEqual(COND.check({"required_cta": None, "media_required": None, "other_conditions": ["eight images"]}, self.ad), "unverifiable")

    def test_validation_requires_verbatim_cta(self):
        self.assertTrue(COND.validate({"required_cta": "Buy", "media_required": None, "other_conditions": []}, "Show Install Now"))

    def test_no_reading_means_prefix_rule_and_a_passing_reading_clears(self):
        from agent import allocate as A
        reason = A.CROSS_CHECK + " against the sign-off. Show Install Now and no media."
        l = {"reason": reason, "ad_id": "ad_1"}
        A.AD_LOOKUP = lambda i: dict(self.ad)
        try:
            self.assertTrue(A._uncleared(l))
            COND.READINGS[reason] = {"required_cta": "Install Now", "media_required": "none", "other_conditions": []}
            self.assertFalse(A._uncleared(l))
            COND.READINGS[reason] = {"required_cta": "Book Now", "media_required": None, "other_conditions": []}
            self.assertTrue(A._uncleared(l))
        finally:
            A.AD_LOOKUP = None


class Consistency(unittest.TestCase):
    row = {"creative_recommendations_json": [], "comparisons_json": []}

    def test_flags_missing_fields_and_changes_nothing(self):
        f = CS.flags(self.row, {"model": GOOD, "regex": None})
        self.assertEqual(len(f), 2)
        self.assertEqual(self.row, {"creative_recommendations_json": [], "comparisons_json": []})

    def test_no_flag_when_not_requested(self):
        self.assertEqual(CS.flags(self.row, {"model": dict(GOOD, wants_creative=False, wants_new_test=False)}), [])


if __name__ == "__main__":
    unittest.main()

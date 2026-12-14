import json, os, subprocess, sys, tempfile, unittest, csv
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "..")
sys.path.insert(0, CODE)
from agent.tools import DATASET


class Annotations(unittest.TestCase):
    def test_model_and_annotations_are_exclusive(self):
        p = subprocess.run([sys.executable, os.path.join(CODE, "main.py"), "--annotations", "x.jsonl", "--model", "claude-sonnet-5-5", "--approved"], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()


class StyleRules(unittest.TestCase):
    PACK = {"facts": {"funded": [{"ad_variant_id": "ad_135", "scope": {"scope_id": "scope_900"}, "allocation_usd": 125}]}}

    def test_jargon_is_rejected(self):
        from agent import annotations as AN
        for bad in ("The pack's rationale labels it a zero cap.", "Per the code, fund ad_135.", "This is a zero-cap scope."):
            self.assertTrue(AN.style_errors(self.PACK, bad), bad)

    def test_funded_placement_cannot_be_called_unbookable(self):
        from agent import annotations as AN
        self.assertTrue(AN.style_errors(self.PACK, "Fund ad_135. scope_900 is not bookable."))
        self.assertFalse(AN.style_errors(self.PACK, "Fund ad_135 in scope_900. scope_901 is not bookable."))
        self.assertFalse(AN.style_errors(self.PACK, "scope_900 has no recorded spending cap, so the signed limit sets $125."))

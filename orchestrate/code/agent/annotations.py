"""Merge offline annotations (JSONL written by a Claude Code session, no API) after the same code validation as the API layer."""
import json

from . import claude_layer as CL


def load(path):
    recs, dup = {}, 0
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                cid = r["case_id"]
            except (ValueError, KeyError, TypeError):
                recs["__bad_line_%d" % n] = {"__error": "line %d is not a JSON object with case_id" % n}
                continue
            dup += cid in recs
            recs[cid] = r
    return recs, dup


def check(pack, seen, rec):
    """Returns result dict like claude_layer.run_case: ok, rationale, creative, intent, seen_segments, errors."""
    cr = rec.get("creative_recommendations")
    if cr is None:
        cr = []
    errs = []
    if not isinstance(cr, list) or len(cr) > 1:
        errs.append("creative_recommendations must be a list with at most one item")
        cr = []
    res = {"rationale": rec.get("rationale"), "creative": cr[0] if cr else None}
    facts = pack["facts"]
    allowed = set(facts["allowed_source_ids"])
    errs += CL.validate(res, json.dumps(pack, ensure_ascii=False), allowed, facts["creative_recommendation_expected"], set(facts["allowed_ad_ids"]))
    bad = sorted(set(rec.get("source_ids") or []) - allowed)
    if bad:
        errs.append("source_ids not in pack: %s" % ", ".join(bad))
    ok = not errs
    return {"ok": ok, "rationale": res["rationale"] if ok else None, "creative": res["creative"] if ok else None,
            "intent": rec.get("intent"), "seen_segments": seen, "errors": ["annotation: " + e for e in errs],
            "calls": 0, "from_cache": False, "annotator": rec.get("annotator")}

"""Visual clearance verdicts: a signed handoff can clear a unit only if the footage that actually played shows what the
sign-off requires ("Apply the limit to the footage that actually played in this placement"). Reading frames is a vision job done
offline by a Claude Code session; code only loads, validates and applies the recorded verdicts. No API call.

File: code/clearances/visual_clearances.jsonl, one JSON object per line:
  {"case_id": "case_127", "ad_id": "ad_197", "cleared": false, "evidence": "...", "frames": ["video-segment_534 @ 9.0s"], "verifier": "model id"}
"""
import json
import os

DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "clearances", "visual_clearances.jsonl")
_cache = {}


def load(path=None):
    path = os.path.abspath(path or DEFAULT)
    if path in _cache:
        return _cache[path]
    out = {}
    if os.path.exists(path):
        for n, line in enumerate(open(path, encoding="utf-8"), 1):
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if not isinstance(r.get("cleared"), bool) or not r.get("evidence") or not r.get("case_id") or not r.get("ad_id"):
                raise ValueError("%s line %d: needs case_id, ad_id, cleared (bool) and evidence" % (path, n))
            out.setdefault(r["case_id"], {})[r["ad_id"]] = r
    _cache[path] = out
    return out


def not_cleared(case_id, candidate_ad_ids, path=None):
    """{ad_id: evidence} for ads recorded as not cleared. Verdicts for ads that are not candidates of the case are ignored."""
    v = load(path).get(case_id, {})
    return {ad: r["evidence"] for ad, r in v.items() if r["cleared"] is False and ad in candidate_ad_ids}

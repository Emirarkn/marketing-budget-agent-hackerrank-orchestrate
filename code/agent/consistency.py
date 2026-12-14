"""Output-vs-request check: flags rows where a reader (model or regex) says the request asks for a creative recommendation or a
new test but the row has none. It DECIDES NOTHING and changes no output; it lists rows for review. The ambiguous case is biased
toward the cheaper error: a flagged row is a candidate for ADDING the missing field, never for removing one.
Limit: it relies on the two readers, so a request both readers misread is not flagged (the labeling protocol in docs/ is the fix)."""
import json


def _has(v):
    if isinstance(v, str):
        v = json.loads(v or "[]")
    return bool(v)


def flags(row, readings):
    """readings: {'model': reading|None, 'regex': reading}. Returns a list of short flag strings."""
    out = []
    creative = _has(row["creative_recommendations_json"])
    comps = row["comparisons_json"]
    comps = json.loads(comps) if isinstance(comps, str) else comps
    for name, r in readings.items():
        if not r:
            continue
        if r["wants_creative"] and not creative:
            out.append("%s reader: creative requested, creative_recommendations is empty" % name)
        if r["wants_new_test"] and not comps:
            out.append("%s reader: new test requested, comparisons is empty" % name)
    return sorted(set(out))

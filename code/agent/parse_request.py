"""Structured asks in the free-text question.

Two readers produce the same fields (see agent/reading.py): `regex` (the functions `_rx_*` below, the original reader tuned on the
37 samples) and `model` (Claude reads the question, code validates every extracted value against the text). The public functions
return the registered model reading for a question when there is one; with STRICT set and no reading registered they refuse
instead of silently using the regex."""
import re

READINGS = {}      # question text -> validated reading (agent/reading.py)
STRICT = False     # True with --intent model: no registered reading means an error, not a regex guess


def _reading(q):
    r = READINGS.get(q)
    if r is None and STRICT:
        raise LookupError("no validated model reading registered for this question (--intent model)")
    return r

TEST_RE = re.compile(r"(\b(propose|draft|sketch|specify|recommend|design|write|suggest)\b[^.]{0,60}\b(test|experiment|a/b|follow-up|testable|comparison)\b"
                     r"|\b(controlled test|future test|follow-up|a/b test|experiment|testable sentence|test the (?:sentence|line|opening|copy|message|delivery|second)|two-arm"
                     r"|how would you test|recommend a comparison)\b)", re.I)
CREATIVE_RE = re.compile(r"\b(opening|timestamp|creative|copy|headline|brief|edit|video|image|wording|sentence)\b", re.I)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _rx_wants_test(q):
    return bool(TEST_RE.search(q))


def _rx_wants_creative(q):
    return bool(CREATIVE_RE.search(q)) and _rx_wants_test(q)


def _rx_test_prices(q):
    """Return dict: per_arm (float|None), fee (float|None), arms mentioned."""
    out = {"per_arm": None, "fee": None}
    m = re.search(r"\$(\d+(?:\.\d+)?)\s*(?:of media\s*)?(?:for|per|in media for)?\s*(?:each|every)\s+arm", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)\s*(?:of media\s*)?per arm", q, re.I) \
        or re.search(r"(?:each|every) arm[^.$]{0,40}\$(\d+(?:\.\d+)?)", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)[^.$]{0,30}(?:for )?each arm", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)[- ]per[- ]arm", q, re.I)
    if m:
        out["per_arm"] = float(m.group(1))
    f = re.search(r"(?:one-time|setup|set-up|production|fee)[^.$]{0,30}\$(\d+(?:\.\d+)?)", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)\s*(?:one-time|setup|set-up|production|fee)", q, re.I)
    if f:
        out["fee"] = float(f.group(1))
    return out


def fmt_date(iso):
    y, m, d = iso.split("-")
    return "%s %d" % (MONTHS[int(m) - 1], int(d))


# ---- structured facts embedded in the question text (templates are stable; a model cross-check is planned)
def _rx_contributions(q):
    """{ad_id: USD per qualifying unit} from sentences like '$22 per qualifying unit for ad_09 and $25 for ad_11'."""
    out = {}
    for m in re.finditer(r"\$(\d+(?:\.\d+)?)(?: per qualifying (?:unit|order|outcome))? for (ad_\d+)", q):
        out[m.group(2)] = float(m.group(1))
    return out


def _rx_min_outcomes(q):
    m = re.search(r"at least (\d+) confirmed outcomes? before funding", q, re.I)
    return int(m.group(1)) if m else 0


def _rx_shared_caps(q, as_of):
    """[(ad_ids, cap_usd)] — latest cap published/effective on or before as_of."""
    m = re.search(r"shared cap covers (ad_\d+) and (ad_\d+) together", q, re.I)
    if not m:
        return []
    vals = []
    for d in re.finditer(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$(\d+(?:\.\d+)?)", q, re.I):
        if d.group(1) <= as_of:
            vals.append((d.group(1), float(d.group(2))))
    if not vals:
        return []
    return [({m.group(1), m.group(2)}, sorted(vals)[-1][1])]


def _rx_alternatives(q):
    return bool(re.search(r"full-budget alternatives?|use at most one", q, re.I))


def _rx_zero_count_condition(q):
    """'Recommend a follow-up creative test for ad_N only if the current cohort has a settled count of zero.'"""
    m = re.search(r"follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero", q, re.I)
    return m.group(1) if m else None


def _rx_draft_question(q):
    m = re.search(r"draft creative question is [\u2018'\"]([^\u2019'\"]+)[\u2019'\"]", q, re.I)
    return m.group(1) if m else None


def reason_contribution(reason):
    m = re.search(r"[Cc]ontribution is \$(\d+(?:\.\d+)?) per qualifying", reason or "")
    return float(m.group(1)) if m else None


def reason_indivisible(reason):
    return bool(re.search(r"indivisible|No partial placement", reason or "", re.I))


def reason_test_terms(reason):
    """media per arm and one-time setup stated in a signed limit's reason."""
    out = {}
    m = re.search(r"media (?:floor )?is \$(\d+(?:\.\d+)?) (?:per|for each) arm|agreed media floor is \$(\d+(?:\.\d+)?) for each arm", reason or "", re.I)
    if m:
        out["per_arm"] = float(m.group(1) or m.group(2))
    m = re.search(r"(?:setup|set-up)[^$.]{0,30}\$(\d+(?:\.\d+)?)|\$(\d+(?:\.\d+)?) once", reason or "", re.I)
    if m:
        out["fee"] = float(m.group(1) or m.group(2))
    return out


# ---- public readers: model reading when registered, regex otherwise
def wants_test(q):
    r = _reading(q)
    return _rx_wants_test(q) if r is None else bool(r["wants_new_test"])


def wants_creative(q):
    r = _reading(q)
    return _rx_wants_creative(q) if r is None else bool(r["wants_creative"])


def test_related(q):
    """The question talks about tests, trials or results at all (used only to decide whether a signed test plan applies)."""
    r = _reading(q)
    return bool(re.search(r"\b(test|experiment|A/B|trial|arms|result)\b", q, re.I)) if r is None else bool(r["test_related"])


def test_prices(q):
    r = _reading(q)
    return _rx_test_prices(q) if r is None else {"per_arm": r["per_arm_usd"], "fee": r["setup_fee_usd"]}


def contributions(q):
    r = _reading(q)
    return _rx_contributions(q) if r is None else {c["ad_id"]: float(c["usd"]) for c in r["contributions"]}


def min_outcomes(q):
    r = _reading(q)
    return _rx_min_outcomes(q) if r is None else int(r["min_outcomes"] or 0)


def shared_caps(q, as_of):
    r = _reading(q)
    if r is None:
        return _rx_shared_caps(q, as_of)
    sc = r.get("shared_cap")
    if not sc or len(sc["ad_ids"]) != 2:
        return []
    vals = sorted((c["date"], float(c["usd"])) for c in sc["caps"] if c["date"] <= as_of)
    return [(set(sc["ad_ids"]), vals[-1][1])] if vals else []


def alternatives(q):
    r = _reading(q)
    return _rx_alternatives(q) if r is None else bool(r["alternatives"])


def zero_count_condition(q):
    r = _reading(q)
    return _rx_zero_count_condition(q) if r is None else (r["zero_count_ad"] or None)


def draft_question(q):
    r = _reading(q)
    return _rx_draft_question(q) if r is None else (r["draft_question"] or None)


def regex_reading(q, as_of):
    """The regex reader's output in the same shape as a model reading (for comparison and as a visible fallback)."""
    tp = _rx_test_prices(q)
    sc = _rx_shared_caps(q, "9999-12-31")
    caps = []
    if sc:
        for d in re.finditer(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$(\d+(?:\.\d+)?)", q, re.I):
            caps.append({"date": d.group(1), "usd": float(d.group(2))})
    return {"wants_creative": bool(_rx_wants_creative(q)), "wants_new_test": bool(_rx_wants_test(q) or _rx_draft_question(q)),
            "test_related": bool(re.search(r"\b(test|experiment|A/B|trial|arms|result)\b", q, re.I)),
            "contributions": [{"ad_id": k, "usd": v} for k, v in _rx_contributions(q).items()],
            "min_outcomes": _rx_min_outcomes(q), "alternatives": bool(_rx_alternatives(q)),
            "shared_cap": {"ad_ids": sorted(sc[0][0]), "caps": caps} if sc else None,
            "zero_count_ad": _rx_zero_count_condition(q), "draft_question": _rx_draft_question(q),
            "per_arm_usd": tp["per_arm"], "setup_fee_usd": tp["fee"]}

"""Pull structured asks out of the free-text question. Regex only; no model."""
import re

TEST_RE = re.compile(r"(\b(propose|draft|sketch|specify|recommend|design|write|suggest)\b[^.]{0,60}\b(test|experiment|a/b|follow-up|testable|comparison)\b"
                     r"|\b(controlled test|future test|follow-up|a/b test|experiment|testable sentence|test the (?:sentence|line|opening|copy|message|delivery|second)|two-arm"
                     r"|how would you test|recommend a comparison)\b)", re.I)
CREATIVE_RE = re.compile(r"\b(opening|timestamp|creative|copy|headline|brief|edit|video|image|wording|sentence)\b", re.I)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def wants_test(q):
    return bool(TEST_RE.search(q))


def wants_creative(q):
    return bool(CREATIVE_RE.search(q)) and wants_test(q)


def test_prices(q):
    """Return dict: per_arm (float|None), fee (float|None), arms mentioned."""
    out = {"per_arm": None, "fee": None}
    m = re.search(r"\$(\d+(?:\.\d+)?)\s*(?:of media\s*)?(?:for|per|in media for)?\s*(?:each|every)\s+arm", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)\s*(?:of media\s*)?per arm", q, re.I) \
        or re.search(r"(?:each|every) arm[^.$]{0,40}\$(\d+(?:\.\d+)?)", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)[^.$]{0,30}(?:for )?each arm", q, re.I) \
        or re.search(r"\$(\d+(?:\.\d+)?)[- ]per[- ]arm", q, re.I)
    if m:
        out["per_arm"] = float(m.group(1))
    f = re.search(r"\$(\d+(?:\.\d+)?)[^.$]{0,30}(?:one-time|setup|set-up|production|fee)", q, re.I) \
        or re.search(r"(?:one-time|setup|set-up|production|fee)[^.$]{0,30}\$(\d+(?:\.\d+)?)", q, re.I)
    if f:
        out["fee"] = float(f.group(1))
    return out


def fmt_date(iso):
    y, m, d = iso.split("-")
    return "%s %d" % (MONTHS[int(m) - 1], int(d))


# ---- structured facts embedded in the question text (templates are stable; a model cross-check is planned)
def contributions(q):
    """{ad_id: USD per qualifying unit} from sentences like '$22 per qualifying unit for ad_09 and $25 for ad_11'."""
    out = {}
    for m in re.finditer(r"\$(\d+(?:\.\d+)?)(?: per qualifying (?:unit|order|outcome))? for (ad_\d+)", q):
        out[m.group(2)] = float(m.group(1))
    return out


def min_outcomes(q):
    m = re.search(r"at least (\d+) confirmed outcomes? before funding", q, re.I)
    return int(m.group(1)) if m else 0


def shared_caps(q, as_of):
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


def alternatives(q):
    return bool(re.search(r"full-budget alternatives?|use at most one", q, re.I))


def zero_count_condition(q):
    """'Recommend a follow-up creative test for ad_N only if the current cohort has a settled count of zero.'"""
    m = re.search(r"follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero", q, re.I)
    return m.group(1) if m else None


def draft_question(q):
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

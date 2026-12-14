"""Eligibility, caps, ranking, fill. Pure functions, no I/O."""
import math
import re
from . import parse_request as P

CROSS_CHECK = "Cross-check this unit"
AD_LOOKUP = None  # callable ad_id -> ads row; set by plan.build_row so a registered conditions reading can be checked against the ad
_REQ = re.compile(r"requires the shipped creative to use (.+?)\.(?:\s|$)")
_GENERIC = {"a", "an", "the", "and", "or", "with", "no", "of", "to", "for", "in", "on", "only", "creative", "wording", "copy",
            "visual", "message", "video", "still", "text", "proof", "focused", "based"}


def _stem(w):
    for suf in ("ing", "ed", "es", "s", "e"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _words(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower())]


def required_creative(question):
    m = _REQ.search(question or "")
    return m.group(1) if m else None


def creative_mismatch(pairs, req):
    """Ad ids whose copy, CTA and media name clearly fit the question's required creative worse than a sibling ad.
    Text evidence only; a tie or weak match returns nothing (no filter), so visual-only requirements stay with the model/annotation layer."""
    need = required_creative(req["question"])
    if not need:
        return set()
    toks = {w for w in _words(need) if w not in {_stem(g) for g in _GENERIC}}
    ads = {}
    for p in pairs:
        a = p.get("ad")
        if a and a["ad_source"] == "campaign" and a["campaign_id"] == req["campaign_id"] and p["scope"]["eligible"] == 1:
            have = set(_words(" ".join([a["ad_copy"] or "", a["cta"] or "", (a["media_path"] or "").rsplit("/", 1)[-1].rsplit(".", 1)[0]])))
            ads[a["ad_id"]] = len(toks & have)
    if len(ads) < 2:
        return set()
    top = max(ads.values())
    if top < 2:
        return set()
    return {ad for ad, n in ads.items() if n < top}


def _uncleared(l):
    """A flagged unit is cleared only if a registered conditions reading (agent/conditions.py) passes against the ad's own data.
    Without a reading the old prefix rule applies (flagged = not cleared), and that is the known limit in docs/KNOWN_LIMITS.md."""
    reason = l["reason"] or ""
    if not reason.startswith(CROSS_CHECK):
        return False
    from . import conditions as COND
    ad = AD_LOOKUP(l["ad_id"]) if AD_LOOKUP else None
    verdict = COND.cleared(reason, ad) if ad else None
    return True if verdict is None else not verdict


def context(req, limits):
    """Facts from the question text and the signed limit rows that change the decision."""
    q = req["question"]
    ctx = {"min_outcomes": P.min_outcomes(q), "shared": P.shared_caps(q, req["as_of"]),
           "alternatives": P.alternatives(q), "contrib": P.contributions(q)}
    eff = {}
    for l in limits:  # latest effective row per (scope, ad); ties by reported_on then id
        k = (l["scope_id"], l["ad_id"])
        if k not in eff or (l["effective_on"], l["reported_on"], l["limit_id"]) > (eff[k]["effective_on"], eff[k]["reported_on"], eff[k]["limit_id"]):
            eff[k] = l
    ctx["limits"] = eff
    # a unit whose in-force sign-off row only says "cross-check this unit" is not cleared to book
    ctx["uncleared"] = {k for k, l in eff.items() if _uncleared(l)}
    for (s, ad), l in eff.items():
        c = P.reason_contribution(l["reason"])
        if c is not None and ad not in ctx["contrib"]:
            ctx["contrib"][ad] = c
    return ctx


def unit_value(p, req, ctx):
    """USD contribution per qualifying outcome before incentive (net_value objective)."""
    v = ctx["contrib"].get(p["ad_id"])
    if v is None and req["outcome_value_usd"] not in ("", None):
        v = float(req["outcome_value_usd"])
    return v


def net(p, req, ctx):
    v = unit_value(p, req, ctx)
    if v is None or p["outcomes"] is None:
        return None
    inc = float(req["incentive_cost_usd"] or 0)
    l = ctx["limits"].get((p["scope_id"], p["ad_id"]))
    if ctx["alternatives"] and l and P.reason_indivisible(l["reason"]) is False and l["max_spend_usd"]:
        pass
    if ctx["alternatives"] and l and l["max_spend_usd"] and p["spend"]:
        # project whole outcomes at the reservation price, then subtract the price
        price = l["max_spend_usd"]
        proj = math.floor(price * p["outcomes"] / p["spend"] + 1e-9)
        return proj * (v - inc) - price
    return p["outcomes"] * (v - inc) - p["spend"]


def scope_budget(p, ctx):
    """Scope-level ceiling. A NULL scope cap means no scope-level ceiling: then only a signed in-force ad limit can authorise
    spend (no signed ceiling at all = nothing authorised). Interpretation: the spec does not define NULL; no sample has one."""
    cap = p["scope"]["max_spend_usd"]
    if cap is not None:
        return cap
    l = ctx["limits"].get((p["scope_id"], p["ad_id"]))
    return float("inf") if l is not None and l["max_spend_usd"] else 0


def qualifies(p, req, ctx):
    ok = (p["scope"]["eligible"] == 1 and scope_budget(p, ctx) > 0
          and p["ad"] is not None and p["ad"]["ad_source"] == "campaign"
          and p["ad"]["campaign_id"] == req["campaign_id"]
          and p["out_status"] == "confirmed" and p["outcomes"] and p["outcomes"] > 0
          and p["outcomes"] >= ctx["min_outcomes"]
          and p["sec_status"] == "confirmed" and p["meets"] is True
          and (p["scope_id"], p["ad_id"]) not in ctx["uncleared"]
          and p["ad_id"] not in req.get("_creative_bad", ())
          and p["ad_id"] not in req.get("_visual_bad", ()))
    if ok and req["objective"] == "net_value":
        n = net(p, req, ctx)
        ok = n is not None and n > 0
    return ok


def rank_key(req, ctx):
    obj = req["objective"]
    if obj == "cost_per_outcome":
        return lambda p: (p["spend"] / p["outcomes"], p["ad_id"], p["scope_id"])
    if obj == "net_value":
        if ctx["alternatives"]:
            return lambda p: (-net(p, req, ctx), p["ad_id"], p["scope_id"])
        return lambda p: (-net(p, req, ctx) / p["spend"], p["ad_id"], p["scope_id"])
    def proj(p):
        l = ctx["limits"].get((p["scope_id"], p["ad_id"]))
        if l is not None and P.reason_indivisible(l["reason"]) and l["max_spend_usd"] and p["spend"]:
            return math.floor(l["max_spend_usd"] * p["outcomes"] / p["spend"] + 1e-9)  # whole block at its signed amount, rounded down
        return p["outcomes"]
    return lambda p: (-proj(p), p["spend"] / max(p["outcomes"], 1), p["ad_id"], p["scope_id"])


def allocate(pairs, limits, req):
    ctx = context(req, limits)
    left = float(req["budget_usd"])
    scope_left = {}
    group_left = [[set(ads), cap] for ads, cap in ctx["shared"]]
    out = []
    cands = sorted([p for p in pairs if qualifies(p, req, ctx)], key=rank_key(req, ctx))
    for p in cands:
        s = p["scope_id"]
        if ctx["alternatives"] and out:
            break
        sl = scope_left.setdefault(s, scope_budget(p, ctx))
        l = ctx["limits"].get((s, p["ad_id"]))
        cap = min(left, sl)
        if l is not None and l["max_spend_usd"] is not None:
            cap = min(cap, l["max_spend_usd"])
        for g in group_left:
            if p["ad_id"] in g[0]:
                cap = min(cap, g[1])
        amt = math.floor(cap + 1e-9)
        if l is not None and P.reason_indivisible(l["reason"]):
            block = l["max_spend_usd"]
            if block is None or amt < block - 1e-9:
                continue
            amt = int(block)
        if amt <= 0:
            continue
        out.append({"ad_variant_id": p["ad_id"], "scope": {"scope_id": s}, "allocation_usd": amt, "_pair": p})
        left -= amt
        scope_left[s] -= amt
        for g in group_left:
            if p["ad_id"] in g[0]:
                g[1] -= amt
    return out, left


def why_not(p, req, ctx):
    """One short reason a limit-passing pair was not funded, or None."""
    if p["meets"] is not True or p["out_status"] != "confirmed":
        return None
    if (p["scope_id"], p["ad_id"]) in ctx["uncleared"]:
        return "its sign-off row is only a cross-check flag against the signed conditions, so the unit is not cleared to book"
    if p["ad_id"] in req.get("_visual_bad", ()):
        return "the footage that played is not cleared by the signed handoff (%s)" % req["_visual_bad"][p["ad_id"]]
    if p["ad_id"] in req.get("_creative_bad", ()):
        return "its copy and media do not match the required creative (%s)" % required_creative(req["question"])
    if p["outcomes"] is not None and p["outcomes"] < ctx["min_outcomes"]:
        return "only %d confirmed outcomes, below the required %d" % (p["outcomes"], ctx["min_outcomes"])
    if req["objective"] == "net_value":
        n = net(p, req, ctx)
        if n is None:
            return "no signed contribution value"
        if n <= 0:
            return "net value %.2f is not positive" % n
    return None

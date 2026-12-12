"""Eligibility, caps, ranking, fill. Pure functions, no I/O."""
import math
from . import parse_request as P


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


def qualifies(p, req, ctx):
    ok = (p["scope"]["eligible"] == 1 and (p["scope"]["max_spend_usd"] or 0) > 0
          and p["ad"] is not None and p["ad"]["ad_source"] == "campaign"
          and p["ad"]["campaign_id"] == req["campaign_id"]
          and p["out_status"] == "confirmed" and p["outcomes"] and p["outcomes"] > 0
          and p["outcomes"] >= ctx["min_outcomes"]
          and p["sec_status"] == "confirmed" and p["meets"] is True)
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
    return lambda p: (-p["outcomes"], p["spend"] / max(p["outcomes"], 1), p["ad_id"], p["scope_id"])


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
        sl = scope_left.setdefault(s, p["scope"]["max_spend_usd"])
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
    if p["outcomes"] is not None and p["outcomes"] < ctx["min_outcomes"]:
        return "only %d confirmed outcomes, below the required %d" % (p["outcomes"], ctx["min_outcomes"])
    if req["objective"] == "net_value":
        n = net(p, req, ctx)
        if n is None:
            return "no signed contribution value"
        if n <= 0:
            return "net value %.2f is not positive" % n
    return None

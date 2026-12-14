"""Builds per (ad, scope) evidence from time-guarded tool calls. All arithmetic lives here."""
from fractions import Fraction


def latest(rows, key_fn):
    """Latest visible report per key (rows are ordered by reported_on)."""
    best = {}
    for r in rows:
        best[key_fn(r)] = r
    return best


def build_pairs(tools, req, scopes):
    """Return list of pair dicts for client-campaign ads delivered in this case's scopes."""
    scope_by_id = {s["scope_id"]: s for s in scopes}
    deliveries = tools.get_deliveries(list(scope_by_id))
    ids = [d["delivery_id"] for d in deliveries]
    outs = latest([o for o in tools.get_outcomes(ids) if o["event"] == req["success_event"]],
                  lambda o: o["delivery_id"])
    secs = latest([s for s in tools.get_secondary(ids) if s["metric"] == req["secondary_metric"]],
                  lambda s: s["delivery_id"])
    pairs = {}
    ad_cache = {}
    for d in deliveries:
        ad = ad_cache.setdefault(d["ad_id"], tools.get_ad(d["ad_id"]))
        p = pairs.setdefault((d["ad_id"], d["scope_id"]), {
            "ad_id": d["ad_id"], "scope_id": d["scope_id"], "ad": ad, "scope": scope_by_id[d["scope_id"]],
            "deliveries": [], "spend": 0.0, "out_reports": [], "sec_reports": [], "out_missing": False})
        p["deliveries"].append(d)
        p["spend"] += d["spend_usd"]
        o = outs.get(d["delivery_id"])
        if o is None:
            p["out_missing"] = True
        else:
            p["out_reports"].append(o)
        s = secs.get(d["delivery_id"])
        if s is not None:
            p["sec_reports"].append(s)
        else:
            p["sec_missing"] = True
    for p in pairs.values():
        _finish(p, req)
    return list(pairs.values())


def _finish(p, req):
    outs = p["out_reports"]
    if p["out_missing"] or any(o["count"] is None for o in outs):
        p["outcomes"] = None
        p["out_status"] = "pending" if outs else "unavailable"
    else:
        p["outcomes"] = sum(o["count"] for o in outs)
        p["out_status"] = "confirmed"
    secs = p["sec_reports"]
    p["rate"] = None
    p["sec_num"] = p["sec_den"] = None
    if p.get("sec_missing") or not secs:
        p["sec_status"] = "unavailable"
        p["meets"] = None
    elif any(s["numerator"] is None for s in secs):
        p["sec_status"] = "pending"
        p["meets"] = None
    else:
        num = sum(s["numerator"] for s in secs)
        den = sum(s["denominator"] for s in secs)
        p["sec_num"], p["sec_den"] = num, den
        if den == 0:
            p["sec_status"] = "unavailable"
            p["meets"] = None
        else:
            p["sec_status"] = "confirmed"
            p["rate"] = round(100.0 * num / den, 2)
            lim = Fraction(str(req["secondary_limit_pct"]))
            r = Fraction(100 * num, den)
            p["meets"] = (r <= lim) if req["secondary_operator"] == "<=" else (r >= lim)
    # primary
    obj = req["objective"]
    p["primary_name"] = obj
    p["primary_value"] = None
    p["primary_status"] = p["out_status"]
    if p["outcomes"] is not None:
        n = p["outcomes"]
        if obj == "cost_per_outcome":
            if n > 0:
                p["primary_value"] = round(p["spend"] / n, 2)
            else:
                p["primary_status"] = "unavailable"
        elif obj == "net_value":
            val = float((req.get("_contrib") or {}).get(p.get("ad_id")) or req["outcome_value_usd"] or 0)
            inc = float(req["incentive_cost_usd"] or 0)
            p["net_value"] = round(n * (val - inc) - p["spend"], 2)
            p["primary_value"] = p["net_value"]
            p["net_per_usd"] = (p["net_value"] / p["spend"]) if p["spend"] else None
        else:
            p["primary_value"] = n
    return p


def pool(tools, req, deliveries):
    """Pooled result for an arbitrary set of deliveries (an A/B arm). Uses the same rules as build_pairs."""
    ids = [d["delivery_id"] for d in deliveries]
    outs = latest([o for o in tools.get_outcomes(ids) if o["event"] == req["success_event"]], lambda o: o["delivery_id"])
    secs = latest([s for s in tools.get_secondary(ids) if s["metric"] == req["secondary_metric"]], lambda s: s["delivery_id"])
    p = {"deliveries": deliveries, "spend": sum(d["spend_usd"] for d in deliveries), "out_reports": [], "sec_reports": [], "out_missing": False}
    for d in deliveries:
        o = outs.get(d["delivery_id"])
        if o is None:
            p["out_missing"] = True
        else:
            p["out_reports"].append(o)
        s = secs.get(d["delivery_id"])
        if s is None:
            p["sec_missing"] = True
        else:
            p["sec_reports"].append(s)
    return _finish(p, req)

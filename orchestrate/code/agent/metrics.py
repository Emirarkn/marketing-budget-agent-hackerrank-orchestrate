"""Decision-metric rows and derived numbers. Pure functions."""
from fractions import Fraction

UNITS = {"cost_per_outcome": "USD", "net_value": "USD", "max_confirmed_outcomes": "count"}


def num(x):
    """JSON number: ints stay ints."""
    if x is None:
        return None
    return int(x) if float(x) == int(x) else x


def metric_row(p, req):
    lim = float(req["secondary_limit_pct"])
    row = {
        "ad_variant_id": p["ad_id"], "scope": {"scope_id": p["scope_id"]},
        "spend_usd": num(round(p["spend"], 2)), "qualifying_outcomes": p["outcomes"],
        "primary": {"name": req["objective"], "value": num(p["primary_value"]), "unit": UNITS[req["objective"]],
                    "status": p["primary_status"]},
        "secondary": {"name": req["secondary_metric"], "value": num(p["rate"]), "unit": "percent",
                      "status": p["sec_status"], "operator": req["secondary_operator"], "limit": num(lim),
                      "meets_limit": p["meets"]},
    }
    d = derived(p, req)
    if d:
        row["derived"] = d
    return row


def derived(p, req):
    """Extra numbers requests commonly ask for; all exact from the pooled counts."""
    d = {}
    if p["outcomes"] is not None and p["spend"]:
        d["outcomes_per_100_usd"] = round(100.0 * p["outcomes"] / p["spend"], 2)
    if p["rate"] is not None:
        lim = float(req["secondary_limit_pct"])
        d["headroom_pp"] = round((lim - p["rate"]) if req["secondary_operator"] == "<=" else (p["rate"] - lim), 2)
        if p["sec_den"]:
            if req["secondary_operator"] == "<=":
                d["rate_if_one_more_failure_pct"] = round(100.0 * min(p["sec_num"] + 1, p["sec_den"]) / p["sec_den"], 2)
                d["max_failures_within_limit"] = int(Fraction(str(lim)) * p["sec_den"] / 100)
            else:
                d["rate_if_one_fewer_success_pct"] = round(100.0 * max(p["sec_num"] - 1, 0) / p["sec_den"], 2)
    return d


def fmt_money(x):
    return ("$%d" % x) if float(x) == int(x) else ("$%.2f" % x)

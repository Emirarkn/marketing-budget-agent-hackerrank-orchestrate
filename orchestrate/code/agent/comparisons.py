"""Analyzed A/B comparisons (from ab_tests) and proposed tests (designed from evidence)."""
import collections
from datetime import date

from .evidence import pool
from .metrics import fmt_money
from .parse_request import fmt_date, test_prices


def _status_text(p, req):
    if p["sec_status"] == "confirmed":
        return "%s%% %s the %s%% limit" % (_n(p["rate"]), "met" if p["meets"] else "missed", _n(float(req["secondary_limit_pct"])))
    if p["sec_status"] == "pending":
        return "uninstall-style rate still pending"
    return "no secondary result"


def _n(x):
    return str(int(x)) if float(x) == int(x) else ("%.2f" % x).rstrip("0").rstrip(".")


def analyzed(tools, req, deliveries_by_id):
    rows = tools.get_ab_tests(list(deliveries_by_id))
    by = collections.OrderedDict()
    for r in rows:
        by.setdefault(r["comparison_id"], collections.OrderedDict()).setdefault(r["arm_id"], []).append(r)
    out = []
    for cid, arms in by.items():
        full = tools.get_ab_comparison(cid)
        if len(full) < tools.comparison_total_rows(cid):
            continue  # some arms were reported after as_of: not a completed comparison yet
        arm_ids = sorted(arms)
        varied, held = set(), set()
        res = {}
        for a in arm_ids:
            dels = [deliveries_by_id[x["delivery_id"]] for x in arms[a]]
            res[a] = pool(tools, req, dels)
            res[a]["delivery_ids"] = [d["delivery_id"] for d in dels]
            res[a]["ad_ids"] = sorted({d["ad_id"] for d in dels})
        elem = arms[arm_ids[-1]][0]["changed_element"]
        held_txt = arms[arm_ids[0]][0]["held_fixed"]
        parts = []
        for a in arm_ids:
            p = res[a]
            pr = ("%s per outcome" % fmt_money(p["primary_value"])) if (req["objective"] == "cost_per_outcome" and p["primary_value"] is not None) \
                else ("%s outcomes" % p["outcomes"] if p["outcomes"] is not None else "outcome pending")
            parts.append("%s (%s; %s spent, %s qualifying outcomes): %s, secondary %s" % (
                a, ", ".join(p["ad_ids"]), fmt_money(p["spend"]), p["outcomes"] if p["outcomes"] is not None else "pending",
                pr, _status_text(p, req)))
        winner_note = ""
        ok = [a for a in arm_ids if res[a]["meets"] is True]
        pend = [a for a in arm_ids if res[a]["meets"] is None]
        if len(ok) == 1 and not pend:
            winner_note = " Only %s meets the secondary limit." % ok[0]
        elif pend:
            winner_note = " %s has a pending secondary result, so it cannot be credited yet." % ", ".join(pend)
        out.append({
            "status": "analyzed", "comparison_id": cid, "arms": arm_ids,
            "varied": [_short(elem)], "held_fixed": [_short(held_txt)],
            "arm_results": {a: {"delivery_ids": res[a]["delivery_ids"], "spend_usd": round(res[a]["spend"], 2),
                                "qualifying_outcomes": res[a]["outcomes"], "primary_value": res[a]["primary_value"],
                                "secondary_rate_pct": res[a]["rate"], "secondary_status": res[a]["sec_status"],
                                "meets_limit": res[a]["meets"]} for a in arm_ids},
            "finding": "; ".join(parts) + "." + winner_note + " Only the recorded change (%s) is credited; other differences are not isolated." % _short(elem),
            "_deliveries": [x["delivery_id"] for x in full], "_reported_on": max(x["reported_on"] for x in full),
        })
    return out


def _short(t):
    return t.strip().split(". ")[-1].rstrip(".") if t else ""


def proposed(req, funded, rollout_total, creative, ab_done, terms=None, hypothesis=None):
    """A single proposed test. `creative` is the creative recommendation dict or None."""
    budget = float(req["budget_usd"])
    avail = round(budget - rollout_total, 2)
    prices = test_prices(req["question"])
    for k, v in (terms or {}).items():
        if prices.get(k) is None:
            prices[k] = v
    ad = creative["ad_variant_id"] if creative else (funded[0]["ad_variant_id"] if funded else None)
    element = creative["element"] if creative else "primary copy"
    lim = req["secondary_limit_pct"]
    op = "at or below" if req["secondary_operator"] == "<=" else "at or above"
    t = {
        "status": "proposed", "comparison_id": None,
        "arms": ["Current %s" % (ad or "ad"), "%s with %s changed" % (ad or "ad", element)],
        "varied": [element], "held_fixed": ["audience", "placement", "offer", "CTA", "delivery dates", "spend per arm"],
        "decision_rule": "Switch if the change lowers cost per qualifying outcome and %s stays %s %s%% after both arms settle. Otherwise keep the current version."
                         % (req["secondary_metric"].replace("_", " "), op, _n(float(lim))),
    }
    if hypothesis:
        t["hypothesis"] = hypothesis
    if prices["per_arm"] is not None:
        cost = 2 * prices["per_arm"] + (prices["fee"] or 0)
        t["estimated_cost_usd"] = _num(cost)
        t["available_for_test_usd"] = _num(avail)
        t["fits_budget"] = cost <= avail + 1e-9
        if not t["fits_budget"]:
            t["shortfall_usd"] = _num(round(cost - avail, 2))
    return t


def _num(x):
    return int(x) if float(x) == int(x) else x

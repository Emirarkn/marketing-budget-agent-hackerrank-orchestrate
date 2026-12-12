"""Analyzed A/B comparisons (from ab_tests) and proposed tests (designed from evidence)."""
import collections
import re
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
        diffs = _ad_differences(tools, [res[a]["ad_ids"] for a in arm_ids])
        hint = re.search(r"also reports|different (?:language|edition|destination|PDF)|CTA difference|written in different languages", elem or "", re.I)
        multi = len(diffs) >= 2 or (len(diffs) >= 1 and bool(hint))
        if multi:
            credit = " The arms differ in several elements at once (%s), so the result supports only the full ads, not any one element." % (", ".join(diffs) if diffs else "see the recorded note")
        else:
            credit = " Only the recorded change (%s) is credited; other differences are not isolated." % _short(elem)
        out.append({
            "status": "analyzed", "comparison_id": cid, "arms": arm_ids,
            "varied": (diffs if multi and diffs else [_short(elem)]), "held_fixed": [_short(held_txt)],
            "arm_results": {a: {"delivery_ids": res[a]["delivery_ids"], "spend_usd": round(res[a]["spend"], 2),
                                "qualifying_outcomes": res[a]["outcomes"], "primary_value": res[a]["primary_value"],
                                "secondary_rate_pct": res[a]["rate"], "secondary_status": res[a]["sec_status"],
                                "meets_limit": res[a]["meets"]} for a in arm_ids},
            "finding": "; ".join(parts) + "." + winner_note + credit,
            "_deliveries": [x["delivery_id"] for x in full], "_reported_on": max(x["reported_on"] for x in full),
        })
    return out


def _ad_differences(tools, ad_groups):
    """Which of copy / CTA / media differ between the arms' ads (from the ad catalog)."""
    a0, a1 = [tools.get_ad(g[0]) for g in ad_groups[:2] if g] if len(ad_groups) >= 2 and all(ad_groups[:2]) else (None, None)
    if not a0 or not a1 or a0["ad_id"] == a1["ad_id"]:
        return []
    out = []
    for key, label in (("ad_copy", "copy"), ("cta", "CTA"), ("media_path", "media")):
        if (a0.get(key) or "") != (a1.get(key) or ""):
            out.append(label)
    return out


def _short(t):
    return t.strip().split(". ")[-1].rstrip(".") if t else ""


def brief_terms(brief):
    """Total budget and testing allowance (USD) from the campaign brief's Budget section."""
    out = {}
    for k, lab in (('total', 'Total budget'), ('testing_allowance', 'Testing allowance')):
        m = re.search(r"\*\*%s\*\*[^\n]*?USD\s*([0-9][0-9,]*(?:\.[0-9]+)?)" % lab, brief or '')
        out[k] = float(m.group(1).replace(',', '')) if m else None
    return out


def proposed(req, funded, rollout_total, creative, ab_done, terms=None, hypothesis=None, timing=None, brief=None, named_ad=None):
    """A single proposed test. `creative` is the creative recommendation dict or None."""
    budget = float(req["budget_usd"])
    avail = round(budget - rollout_total, 2)
    allowance = brief_terms(brief)["testing_allowance"]
    if allowance is not None:
        avail = round(min(avail, allowance), 2)
    prices = test_prices(req["question"])
    for k, v in (terms or {}).items():
        if prices.get(k) is None:
            prices[k] = v
    ad = creative["ad_variant_id"] if creative else (named_ad or (funded[0]["ad_variant_id"] if funded else None))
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
    slot = None
    if timing:
        opts = timing["options"]
        ok = [o for o in opts if o["fits_deadline"] and o["fits_inventory"] and (o["cost_usd"] is None or o["cost_usd"] <= avail + 1e-9)]
        slot = max(ok, key=lambda o: o["need_per_arm"]) if ok else (opts[0] if len(opts) == 1 else max(opts, key=lambda o: o["need_per_arm"]))
        t["result_deadline"] = timing["deadline"]
        t["earliest_result_date"] = slot["result_date"]
        t["fits_deadline"] = bool(slot["fits_deadline"] and slot["fits_inventory"])
        t["timing_basis"] = "%s: start %s, %d delivery day(s) for %d per arm at %d per day, then %d review day(s)" % (
            timing["source_limit"], slot["start"], slot["delivery_days"], slot["need_per_arm"], slot["per_day"], slot["review_days"])
        if slot["slot"]:
            t["slot"] = slot["slot"]
        if not ok:
            why = []
            for o in opts:
                if not o["fits_deadline"]:
                    why.append("%s lands on %s, after %s" % (o["slot"] or "the slot", o["result_date"], timing["deadline"]))
                elif not o["fits_inventory"]:
                    why.append("%s needs %d per arm but only %d are approved" % (o["slot"] or "the slot", o["need_per_arm"], o["available_per_arm"]))
            t["blocker"] = "; ".join(why)
    if slot and slot["cost_usd"] is not None:
        cost = slot["cost_usd"]
        t["estimated_cost_usd"] = _num(cost)
        t["available_for_test_usd"] = _num(avail)
        t["fits_budget"] = cost <= avail + 1e-9
        if not t["fits_budget"]:
            t["shortfall_usd"] = _num(round(cost - avail, 2))
    elif prices["per_arm"] is not None:
        cost = 2 * prices["per_arm"] + (prices["fee"] or 0)
        t["estimated_cost_usd"] = _num(cost)
        t["available_for_test_usd"] = _num(avail)
        t["fits_budget"] = cost <= avail + 1e-9
        if not t["fits_budget"]:
            t["shortfall_usd"] = _num(round(cost - avail, 2))
    return t


def _num(x):
    return int(x) if float(x) == int(x) else x

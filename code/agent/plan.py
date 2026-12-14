"""Turns evidence into one output row. Deterministic; a model can be layered on rationale/creative later."""
import json
import re
from . import allocate as A, comparisons as C, creative as CR
from .evidence import build_pairs
from .metrics import metric_row, fmt_money, num
from . import parse_request as P
from . import timeline as T
from . import clearances as CLR
from .parse_request import wants_test, wants_creative, fmt_date

HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
          "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]


def build_row(tools, req, ctx=None):
    cid = req["case_id"]
    tools.begin_case(cid, req["as_of"])
    brief = tools.get_brief(req["campaign_id"])
    scopes = tools.get_scopes(cid)
    elig = [s for s in scopes if s["eligible"] == 1]
    limits = tools.get_ad_limits([s["scope_id"] for s in scopes])
    req = dict(req)
    req["_contrib"] = A.context(req, limits)["contrib"]
    pairs = build_pairs(tools, req, scopes)
    req["_creative_bad"] = A.creative_mismatch(pairs, req)
    req["_visual_bad"] = CLR.not_cleared(cid, {p["ad_id"] for p in pairs})
    alloc, left = A.allocate(pairs, limits, req)
    shown = [p for p in pairs if p["scope"]["eligible"] == 1 and p["ad"] and p["ad"]["ad_source"] == "campaign"
             and p["ad"]["campaign_id"] == req["campaign_id"]]
    shown.sort(key=lambda p: (p["scope_id"], p["ad_id"]))
    metrics = [metric_row(p, req) for p in shown]
    mctx = A.context(req, limits)
    if req["objective"] == "net_value" and mctx["alternatives"]:  # full-budget reservation: report the projected net, not the historical one
        for row, p in zip(metrics, shown):
            n = A.net(p, req, mctx)
            if n is not None:
                row["primary"]["value"] = num(round(n, 2))
                row["primary"]["status"] = "projected"
    rollout = sum(a["allocation_usd"] for a in alloc)
    deliveries_by_id = {d["delivery_id"]: d for p in pairs for d in p["deliveries"]}
    comps = C.analyzed(tools, req, deliveries_by_id)
    q = req["question"]
    funded_pairs = [a["_pair"] for a in alloc]
    crec, segs = None, []
    timing = T.plan(req, limits, round(float(req["budget_usd"]) - rollout, 2))
    asks_test = wants_test(q) or bool(P.draft_question(q)) or (timing is not None and re.search(r"\b(test|experiment|A/B|trial|arms|result)\b", q, re.I))
    cond_ad = P.zero_count_condition(q)
    cond_ok = True
    if cond_ad:
        cond_ok = any(p["ad_id"] == cond_ad and p["out_status"] == "confirmed" and p["outcomes"] == 0 for p in shown)
    widened = not (wants_creative(q) or (wants_test(q) and not comps))
    if wants_creative(q) or ((wants_test(q) or asks_test) and not comps):
        base = _creative_base(funded_pairs, shown, req, cond_ad if cond_ok else None)
        if base:
            vids = tools.get_video_segments([d["delivery_id"] for d in base["deliveries"]])
            by = {}
            for s in vids:
                by.setdefault(s["delivery_id"], []).append(s)
            crec, segs = CR.recommend(base["ad"], by, base["deliveries"])
    props = []
    if asks_test and cond_ok:
        terms = {}
        for l in limits:
            for k, v in P.reason_test_terms(l["reason"]).items():
                terms.setdefault(k, v)
        props.append(C.proposed(req, alloc, rollout, crec, comps, terms, P.draft_question(q), timing, brief, cond_ad))
    if cond_ad and not cond_ok:
        crec, segs = None, []  # the note allows a follow-up creative test only for the named ad, and only at a settled zero
    if widened and crec and props and not (props[0].get("fits_budget", True) and props[0].get("fits_deadline", True)):
        crec, segs = None, []  # a test that cannot run this flight gets no creative recommendation
    comparisons = [{k: v for k, v in c.items() if not k.startswith("_")} for c in comps] + props
    refs = _refs(req, alloc, shown, limits, comps, segs, crec, scopes)
    rationale = _rationale(req, alloc, left, shown, scopes, comps, props, crec, A.context(req, limits))
    row = {
        "case_id": cid,
        "allocations_json": [{k: v for k, v in a.items() if k != "_pair"} for a in alloc],
        "unallocated_budget_usd": num(round(left, 2)),
        "decision_metrics_json": metrics,
        "creative_recommendations_json": [crec] if crec else [],
        "comparisons_json": comparisons,
        "evidence_refs_json": refs,
        "rationale": rationale,
    }
    if ctx is not None:
        ctx.update(req=req, limits=limits, shown=shown, scopes=scopes, comps=comps, props=props, crec=crec, segs=segs,
                   refs=refs, left=left, alloc=alloc, funded_pairs=funded_pairs, rationale=rationale,
                   creative_wanted=bool(wants_creative(q) or (wants_test(q) and not comps)),
                   regex_intent={"creative": bool(wants_creative(q)), "new_test": bool(wants_test(q) or P.draft_question(q)),
                                 "analyze_completed": bool(comps)})
    tools.trace.append({"step": "decision", "allocations": row["allocations_json"], "unallocated": row["unallocated_budget_usd"],
                        "n_pairs": len(pairs), "n_qualifying": sum(1 for p in pairs if A.qualifies(p, req, A.context(req, limits))),
                        "brief_chars": len(brief), "eligible_scopes": [s["scope_id"] for s in elig]})
    return row


def _creative_base(funded, shown, req, named_ad=None):
    # A question that names the ad to test ("test for ad_N only if ...") decides the target, not the funded ad.
    named = [p for p in shown if named_ad and p["ad_id"] == named_ad]
    ps = named or funded or [p for p in shown if p["out_status"] == "confirmed"]
    if not ps:
        ps = shown
    if not ps:
        return None
    p = ps[0]
    return {"ad": p["ad"], "deliveries": [d for q in shown if q["ad_id"] == p["ad_id"] for d in q["deliveries"]]}


def _where(p, scopes):
    s = p["scope"]
    return s.get("region") or s.get("country")


def _refs(req, alloc, shown, limits, comps, segs, crec, scopes):
    refs = [{"source_id": req["case_id"], "detail": "%s budget, %s%s %s%% secondary limit, evidence cutoff %s."
             % (fmt_money(float(req["budget_usd"])), req["secondary_metric"].replace("_", " "), "", req["secondary_limit_pct"], fmt_date(req["as_of"]))}]
    seen = set()

    def add(sid, detail):
        if sid and sid not in seen:
            seen.add(sid)
            refs.append({"source_id": sid, "detail": detail})
    funded_scopes = {a["scope"]["scope_id"] for a in alloc}
    for s in scopes:
        if s["scope_id"] in funded_scopes or s["eligible"] == 0 or (s["max_spend_usd"] or 0) == 0:
            state = "Eligible" if s["eligible"] == 1 else "Not eligible"
            cap = ("Spend cap %s." % fmt_money(s["max_spend_usd"])) if s["max_spend_usd"] is not None else "No spend cap."
            add(s["scope_id"], "%s placement in %s. %s" % (state, s.get("region") or s["country"], cap))
    for l in limits:
        if any(l["scope_id"] == a["scope"]["scope_id"] and l["ad_id"] == a["ad_variant_id"] for a in alloc) or l["max_spend_usd"] == 0:
            lim = fmt_money(l["max_spend_usd"]) if l["max_spend_usd"] is not None else "%s units" % l["remaining_capacity"]
            add(l["limit_id"], "Signed limit %s for %s in %s." % (lim, l["ad_id"], l["scope_id"]))
    for p in shown:
        w = _where(p, scopes)
        for o in p["out_reports"]:
            add(o["report_id"], "%s qualifying outcome report for %s: %s." % (w, p["ad_id"], "pending" if o["count"] is None else "%d outcomes" % o["count"]))
        for s in p["sec_reports"]:
            if s["numerator"] is None:
                add(s["report_id"], "%s rate is pending, expected %s." % (req["secondary_metric"].replace("_", " "), fmt_date(s["settles_on"]) if s["settles_on"] else "later"))
            else:
                add(s["report_id"], "%s was %d of %d over %d days." % (req["secondary_metric"].replace("_", " "), s["numerator"], s["denominator"], s["window_days"]))
        if any(p["ad_id"] == a["ad_variant_id"] and p["scope_id"] == a["scope"]["scope_id"] for a in alloc):
            for d in p["deliveries"]:
                add(d["delivery_id"], "%s ran in %s on %s and spent %s." % (p["ad_id"], w, fmt_date(d["delivery_date"]), fmt_money(d["spend_usd"])))
    for c in comps:
        add(c["comparison_id"], "Completed comparison, reported %s." % fmt_date(c["_reported_on"]))
    for s in segs:
        add(s["segment_report_id"], "Segment %d-%d ms of %s: %d playbacks at start, %d at end, %d CTA clicks."
            % (s["segment_start_ms"], s["segment_end_ms"], s["delivery_id"], s["playbacks_at_start"], s["playbacks_at_end"], s["cta_clicks"] or 0))
    if crec and crec.get("source_id", "").startswith("ad_"):
        add(crec["source_id"], "Current copy of %s." % crec["ad_variant_id"])
    return refs


def _binding(a, p, ctx):
    """Which limit decided the size of one allocation (concrete id and amount)."""
    amt = a["allocation_usd"]
    l = ctx["limits"].get((p["scope_id"], p["ad_id"]))
    if l is not None and l["max_spend_usd"] is not None and abs(amt - l["max_spend_usd"]) < 0.5:
        return "set by %s at %s" % (l["limit_id"], fmt_money(l["max_spend_usd"]))
    cap = p["scope"]["max_spend_usd"]
    if cap is not None and abs(amt - cap) < 0.5:
        return "set by the %s cap of %s" % (p["scope_id"], fmt_money(cap))
    for ads, c in ctx["shared"]:
        if p["ad_id"] in ads:
            return "limited by the shared cap of %s" % fmt_money(c)
    return "limited by the remaining budget"


def _sec_text(p, req):
    ids = ", ".join(s["report_id"] for s in p["sec_reports"])
    if p["sec_status"] == "confirmed":
        return "%s%% %s (%d of %d, %s)" % (p["rate"] if float(p["rate"]) != int(p["rate"]) else int(p["rate"]), req["secondary_metric"].replace("_", " "), p["sec_num"], p["sec_den"], ids)
    return "no settled %s (%s)" % (req["secondary_metric"].replace("_", " "), ids or "no report")


def _rationale(req, alloc, left, shown, scopes, comps, props, crec, ctx):
    obj = {"cost_per_outcome": "lowest cost per qualifying outcome", "net_value": "highest net value", "max_confirmed_outcomes": "most confirmed qualifying outcomes"}[req["objective"]]
    lim = "%s%% limit (%s)" % (_n0(req["secondary_limit_pct"]), req["secondary_operator"])
    out = []
    if alloc:
        funded = []
        for a in alloc:
            p = a["_pair"]
            oids = ", ".join(o["report_id"] for o in p["out_reports"])
            if req["objective"] == "cost_per_outcome":
                prim = "%s per outcome" % fmt_money(p["primary_value"])
            elif req["objective"] == "net_value":
                n = A.net(p, req, ctx) if ctx["alternatives"] else None
                prim = ("projected net value %s at the reservation price" % fmt_money(round(n, 2))) if n is not None else "net value %s" % fmt_money(p["primary_value"])
            else:
                prim = "most outcomes"
            funded.append("%s in %s %s (%d confirmed outcomes on %s spend, %s, %s; %s; %s)" % (
                p["ad_id"], _where(p, scopes), fmt_money(a["allocation_usd"]), p["outcomes"], fmt_money(p["spend"]), prim, oids,
                _sec_text(p, req), _binding(a, p, ctx)))
        out.append("Fund " + "; ".join(funded) + ". Chosen for %s among placements that met the %s." % (obj, lim))
    else:
        out.append("Hold the full %s: no placement has a confirmed result, meets the %s and, where required, positive value." % (fmt_money(float(req["budget_usd"])), lim))
    why = []
    fk = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in alloc}
    for p in shown:
        if (p["ad_id"], p["scope_id"]) in fk:
            continue
        w = _where(p, scopes)
        if p["sec_status"] == "pending":
            s = p["sec_reports"][-1]
            late = s["settles_on"] and s["settles_on"] > req["decision_deadline"]
            why.append("%s in %s: %s is pending (due %s%s)" % (p["ad_id"], w, s["report_id"], fmt_date(s["settles_on"]) if s["settles_on"] else "later", ", after the %s deadline" % fmt_date(req["decision_deadline"]) if late else ""))
        elif A.why_not(p, req, ctx):
            why.append("%s in %s passes the limit but %s" % (p["ad_id"], w, A.why_not(p, req, ctx)))
        elif p["meets"] is False:
            why.append("%s in %s fails: %s against the %s limit" % (p["ad_id"], w, _sec_text(p, req), _n0(req["secondary_limit_pct"]) + "%"))
        elif p["sec_status"] == "unavailable":
            why.append("%s in %s has no usable secondary result" % (p["ad_id"], w))
        elif p["out_status"] != "confirmed":
            why.append("%s in %s has no confirmed outcome count (%s)" % (p["ad_id"], w, ", ".join(o["report_id"] for o in p["out_reports"]) or "no report"))
    if why:
        out.append("Not funded: " + "; ".join(why[:5]) + ".")
    funded_scopes = {a["scope"]["scope_id"] for a in alloc}
    inel = [s["scope_id"] for s in scopes if s["eligible"] == 0]
    capped0 = [s["scope_id"] for s in scopes if s["eligible"] == 1 and s["max_spend_usd"] == 0 and s["scope_id"] not in funded_scopes]
    # no recorded scope cap and no signed ad limit for any ad there: nothing authorises spend (not the same as a cap of $0)
    nocap = [s["scope_id"] for s in scopes if s["eligible"] == 1 and s["max_spend_usd"] is None and s["scope_id"] not in funded_scopes
             and not any(k[0] == s["scope_id"] and l["max_spend_usd"] for k, l in ctx["limits"].items())]
    bits = ["%s (ineligible)" % x for x in inel[:3]] + ["%s (spending cap of $0)" % x for x in capped0[:3]] + ["%s (no spending cap or signed limit on record)" % x for x in nocap[:3]]
    if bits:
        total = len(inel) + len(capped0) + len(nocap)
        out.append("Not available to book: %s." % ", ".join(bits[:6]) + (" and %d more" % (total - 6) if total > 6 else ""))
    if left > 0 and alloc:
        out.append("%s stays unallocated: each funded placement is at the limit shown and no other placement qualifies." % fmt_money(left))
    elif left > 0:
        out.append("All %s stays unallocated." % fmt_money(left))
    for c in comps:
        arms = "; ".join("%s %s" % (k, (fmt_money(v["primary_value"]) + (" per outcome" if req["objective"] == "cost_per_outcome" else "")) if v["primary_value"] is not None else "outcome pending")
                         for k, v in c["arm_results"].items())
        out.append("Completed comparison %s (%s) credits only the varied element." % (c["comparison_id"], arms))
    for t in props:
        if "fits_budget" in t:
            out.append("The proposed test costs %s against %s left after rollout, so it %s%s." % (
                fmt_money(t["estimated_cost_usd"]), fmt_money(t["available_for_test_usd"]), "fits" if t["fits_budget"] else "does not fit",
                " (short by %s)" % fmt_money(t["shortfall_usd"]) if t.get("shortfall_usd") else ""))
        else:
            out.append("A one-element test on %s is proposed; it does not change today's allocation." % t["varied"][0])
        if "fits_deadline" in t:
            out.append("Result date %s against the %s deadline (%s): %s.%s" % (
                fmt_date(t["earliest_result_date"]), fmt_date(t["result_deadline"]), t["timing_basis"],
                "it settles in time" if t["fits_deadline"] else "it does not settle in time", (" " + t["blocker"] + ".") if t.get("blocker") else ""))
    return " ".join(out)


def _n0(x):
    x = float(x)
    return str(int(x)) if x == int(x) else ("%.2f" % x).rstrip("0").rstrip(".")


def seg_ref(s):
    return "Segment %d-%d ms of %s: %d playbacks at start, %d at end, %d CTA clicks." % (
        s["segment_start_ms"], s["segment_end_ms"], s["delivery_id"], s["playbacks_at_start"], s["playbacks_at_end"], s["cta_clicks"] or 0)


def apply_llm(row, ctx, res):
    """Overlay validated model output (rationale, creative) on the deterministic row. Allocations and metrics are never touched."""
    if res.get("rationale"):
        row["rationale"] = res["rationale"]
    cr = res.get("creative")
    wants = ctx["creative_wanted"] or bool(((res.get("intent") or {}).get("creative")) and ctx["props"])
    if cr and wants:
        row["creative_recommendations_json"] = [cr]
        sid = cr.get("source_id")
        if sid and not any(r["source_id"] == sid for r in row["evidence_refs_json"]):
            seg = res.get("seen_segments", {}).get(sid)
            if seg:
                row["evidence_refs_json"].append({"source_id": sid, "detail": seg_ref(seg)})
            elif sid.startswith("ad_"):
                row["evidence_refs_json"].append({"source_id": sid, "detail": "Current copy of %s." % cr["ad_variant_id"]})
    return row

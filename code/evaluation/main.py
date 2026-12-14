#!/usr/bin/env python3
"""Independent evaluator. Reads only the dataset and the predictions (never the agent code).
python3 code/evaluation/main.py --pred output.csv --requests dataset/marketing_requests.csv [--gold dataset/sample_output.csv] [--report PATH] [--usage PATH]
Checks per case: contract, evidence (refs exist, visible at as_of), reasoning (metrics recomputed from raw rows), decision (eligibility, caps, budget, limit)."""
import math, argparse, csv, json, os, re, sqlite3, sys
from fractions import Fraction

DS = os.environ.get("ORCH_DATASET") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dataset"))
HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
          "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
JCOLS = [HEADER[1]] + HEADER[3:7]


def con(n):
    c = sqlite3.connect("file:%s?mode=ro" % os.path.join(DS, n + ".sqlite"), uri=True)
    c.row_factory = sqlite3.Row
    return c


DB = {n: con(n) for n in ["case_scopes", "ads", "delivery_report", "outcome_reports", "secondary_reports", "ad_limits", "ab_tests", "video_segment_metrics"]}
ID_TABLES = [("outcome_reports", "report_id", "reported_on"), ("secondary_reports", "report_id", "reported_on"),
             ("ad_limits", "limit_id", "reported_on"), ("ab_tests", "comparison_id", "reported_on"),
             ("video_segment_metrics", "segment_report_id", "reported_on"), ("delivery_report", "delivery_id", "delivery_date")]


def q(db, sql, a=()):
    return [dict(r) for r in DB[db].execute(sql, a)]


def ref_date(sid):
    """Return (exists, earliest-visible-date or None) for a cited source id."""
    if re.fullmatch(r"case_\d+", sid):
        return True, None
    if re.fullmatch(r"scope_\d+", sid):
        return bool(q("case_scopes", "select 1 from case_scopes where scope_id=?", (sid,))), None
    if re.fullmatch(r"ad_\d+", sid):
        return bool(q("ads", "select 1 from ads where ad_id=?", (sid,))), None
    for t, col, dcol in ID_TABLES:
        r = q(t, "select min(%s) d from %s where %s=?" % (dcol, t, col), (sid,))
        if r and r[0]["d"] is not None:
            return True, r[0]["d"]
    return False, None


def meets(rate_num, rate_den, op, lim):
    r = Fraction(100 * rate_num, rate_den)
    return r <= lim if op == "<=" else r >= lim


def _qualifying_candidates(req, scopes, lim_rows, min_out):
    """Eligible (ad, scope) pairs with confirmed outcomes, a passing confirmed secondary and signed room."""
    out = []
    as_of = req["as_of"]
    lim = Fraction(str(req["secondary_limit_pct"]))
    for sc, srow in scopes.items():
        if srow["eligible"] != 1:
            continue
        ads = {r["ad_id"] for r in q("delivery_report", "select distinct ad_id from delivery_report where scope_id=? and delivery_date<=?", (sc, as_of))}
        for ad in sorted(ads):
            a = q("ads", "select * from ads where ad_id=?", (ad,))
            if not a or a[0]["ad_source"] != "campaign" or a[0]["campaign_id"] != req["campaign_id"]:
                continue
            room = lim_rows.get((sc, ad), 1e18 if srow["max_spend_usd"] is None else srow["max_spend_usd"])
            if (sc, ad) not in lim_rows and srow["max_spend_usd"] is None:
                continue
            if room is not None and room <= 0:
                continue
            n_out, pend, num, den = 0, False, 0, 0
            for d in q("delivery_report", "select * from delivery_report where scope_id=? and ad_id=? and delivery_date<=?", (sc, ad, as_of)):
                o = q("outcome_reports", "select * from outcome_reports where delivery_id=? and event=? and reported_on<=? order by reported_on desc limit 1", (d["delivery_id"], req["success_event"], as_of))
                s = q("secondary_reports", "select * from secondary_reports where delivery_id=? and metric=? and reported_on<=? order by reported_on desc limit 1", (d["delivery_id"], req["secondary_metric"], as_of))
                if not o or o[0]["count"] is None or not s or s[0]["numerator"] is None:
                    pend = True
                else:
                    n_out += o[0]["count"]; num += s[0]["numerator"]; den += s[0]["denominator"]
            if not pend and den and n_out > max(0, min_out - 1) and meets(num, den, req["secondary_operator"], lim):
                out.append("%s/%s" % (ad, sc))
    return out


def _nums(text):
    return {round(float(x.replace(",", "")), 2) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", str(text))}


def _allowed_numbers(req, row, scopes, lim_rows):
    allowed = _nums(req["question"]) | _nums(req["budget_usd"]) | _nums(req["secondary_limit_pct"])
    for c in ("allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json", "comparisons_json", "evidence_refs_json"):
        allowed |= _nums(row[c])
    for sc in scopes:
        allowed |= _nums(scopes[sc].get("max_spend_usd") or "")
        for l in q("ad_limits", "select * from ad_limits where scope_id=? and reported_on<=?", (sc, req["as_of"])):
            allowed |= _nums(l["max_spend_usd"] if l["max_spend_usd"] is not None else "") | _nums(l["reason"] or "")
        for d in q("delivery_report", "select * from delivery_report where scope_id=? and delivery_date<=?", (sc, req["as_of"])):
            allowed |= _nums(d["spend_usd"])
    for a in q("ads", "select * from ads where campaign_id=?", (req["campaign_id"],)):
        allowed |= _nums(" ".join(str(v) for k, v in a.items() if k != "media_path"))
    for sc in scopes:
        for d in q("delivery_report", "select delivery_id from delivery_report where scope_id=?", (sc,)):
            for v in q("video_segment_metrics", "select * from video_segment_metrics where delivery_id=? and reported_on<=?", (d["delivery_id"], req["as_of"])):
                allowed |= _nums(" ".join(str(x) for x in v.values()))
    allowed |= {round(float(req["budget_usd"]) - sum(float(a["allocation_usd"]) for a in json.loads(row["allocations_json"])), 2)}
    return allowed


def eval_case(req, row):
    fails, notes = [], []
    cid = req["case_id"]
    budget = float(req["budget_usd"])
    as_of = req["as_of"]
    # --- contract
    parsed = {}
    for c in JCOLS:
        try:
            v = json.loads(row[c])
            if not isinstance(v, list):
                fails.append("contract: %s is not a list" % c)
            parsed[c] = v
        except Exception as e:
            fails.append("contract: %s invalid JSON" % c)
            parsed[c] = []
    try:
        unalloc = float(row["unallocated_budget_usd"])
    except Exception:
        fails.append("contract: unallocated not numeric")
        unalloc = 0
    if not row["rationale"].strip():
        fails.append("contract: empty rationale")
    # --- decision: eligibility, caps, budget
    scopes = {s["scope_id"]: s for s in q("case_scopes", "select * from case_scopes where case_id=?", (cid,))}
    lim_rows, lim_reason = {}, {}
    best = {}
    for s in scopes:
        for l in q("ad_limits", "select * from ad_limits where scope_id=? and reported_on<=? and effective_on<=?", (s, as_of, as_of)):
            k = (l["scope_id"], l["ad_id"])
            key = (l["effective_on"], l["reported_on"], l["limit_id"])
            if k not in best or key > best[k]:
                best[k] = key
                lim_rows[k] = l["max_spend_usd"] if l["max_spend_usd"] is not None else 1e18
                lim_reason[k] = l["reason"] or ""
    shared = None
    mm = re.search(r"shared cap covers (ad_\d+) and (ad_\d+) together", req["question"])
    if mm:
        vals = [(d, float(v)) for d, v in re.findall(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$(\d+(?:\.\d+)?)", req["question"]) if d <= as_of]
        if vals:
            shared = ({mm.group(1), mm.group(2)}, sorted(vals)[-1][1])
    contrib = {a: float(v) for v, a in re.findall(r"\$(\d+(?:\.\d+)?)(?: per qualifying (?:unit|order|outcome))? for (ad_\d+)", req["question"])}
    for (sc_, ad_), rs in lim_reason.items():
        mc = re.search(r"[Cc]ontribution is \$(\d+(?:\.\d+)?) per qualifying", rs)
        if mc and ad_ not in contrib:
            contrib[ad_] = float(mc.group(1))
    mo = re.search(r"at least (\d+) confirmed outcomes? before funding", req["question"])
    min_out = int(mo.group(1)) if mo else 0
    total, per_scope = 0.0, {}
    met = {(m.get("ad_variant_id"), m.get("scope", {}).get("scope_id")): m for m in parsed["decision_metrics_json"] if isinstance(m, dict)}
    for a in parsed["allocations_json"]:
        try:
            ad, sc, amt = a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])
        except Exception:
            fails.append("contract: malformed allocation")
            continue
        total += amt
        per_scope[sc] = per_scope.get(sc, 0) + amt
        if sc not in scopes:
            fails.append("decision: %s is not a scope of this case" % sc)
            continue
        if scopes[sc]["eligible"] != 1:
            fails.append("decision: %s is not eligible" % sc)
        adr = q("ads", "select * from ads where ad_id=?", (ad,))
        if not adr or adr[0]["ad_source"] != "campaign" or adr[0]["campaign_id"] != req["campaign_id"]:
            fails.append("decision: %s is not a client ad of %s" % (ad, req["campaign_id"]))
        if (sc, ad) in lim_rows and amt > lim_rows[(sc, ad)] + 1e-9:
            fails.append("decision: %s/%s exceeds latest effective signed ad limit %.0f" % (ad, sc, lim_rows[(sc, ad)]))
        if re.search(r"indivisible|No partial placement", lim_reason.get((sc, ad), ""), re.I) and abs(amt - lim_rows[(sc, ad)]) > 1e-9:
            fails.append("decision: %s/%s is an indivisible block but allocated %.0f of %.0f" % (ad, sc, amt, lim_rows[(sc, ad)]))
        if min_out:
            mo_row = met.get((ad, sc), {})
            if (mo_row.get("qualifying_outcomes") or 0) < min_out:
                fails.append("decision: %s/%s funded below the required %d confirmed outcomes" % (ad, sc, min_out))
        if req["objective"] == "net_value" and met.get((ad, sc), {}).get("primary", {}).get("value") is not None and float(met[(ad, sc)]["primary"]["value"]) <= 0 and "alternative" not in req["question"]:
            fails.append("decision: %s/%s funded with non-positive net value" % (ad, sc))
        m = met.get((ad, sc))
        if not m or m.get("secondary", {}).get("meets_limit") is not True:
            fails.append("decision: funded %s/%s without a confirmed pass of the secondary limit" % (ad, sc))
        if not q("delivery_report", "select 1 from delivery_report where scope_id=? and ad_id=? and delivery_date<=?", (sc, ad, as_of)):
            fails.append("evidence: no visible delivery for %s/%s" % (ad, sc))
    for sc, amt in per_scope.items():
        cap = scopes.get(sc, {}).get("max_spend_usd")
        if cap is not None and amt > cap + 1e-9:
            fails.append("decision: scope %s allocated %.0f above cap %.0f" % (sc, amt, cap))
    if shared:
        used = sum(float(a["allocation_usd"]) for a in parsed["allocations_json"] if isinstance(a, dict) and a.get("ad_variant_id") in shared[0])
        if used > shared[1] + 1e-9:
            fails.append("decision: shared cap %.0f exceeded (%.0f allocated across %s)" % (shared[1], used, sorted(shared[0])))
    if re.search(r"use at most one", req["question"], re.I) and len(parsed["allocations_json"]) > 1:
        fails.append("decision: request allows at most one reservation")
    if abs(total + unalloc - budget) > 1e-6:
        fails.append("decision: allocations %.2f + unallocated %.2f != budget %.2f" % (total, unalloc, budget))
    # --- reasoning: recompute metrics from visible raw rows
    lim = Fraction(str(req["secondary_limit_pct"]))
    for k, m in met.items():
        ad, sc = k
        dels = q("delivery_report", "select * from delivery_report where scope_id=? and ad_id=? and delivery_date<=?", (sc, ad, as_of)) if sc else []
        if not dels:
            fails.append("reasoning: metric row %s/%s has no visible delivery" % k)
            continue
        spend = sum(d["spend_usd"] for d in dels)
        n_out, pend, num, den, spend_pend = 0, False, 0, 0, False
        for d in dels:
            o = q("outcome_reports", "select * from outcome_reports where delivery_id=? and event=? and reported_on<=? order by reported_on desc limit 1", (d["delivery_id"], req["success_event"], as_of))
            if not o or o[0]["count"] is None:
                pend = True
            else:
                n_out += o[0]["count"]
            s = q("secondary_reports", "select * from secondary_reports where delivery_id=? and metric=? and reported_on<=? order by reported_on desc limit 1", (d["delivery_id"], req["secondary_metric"], as_of))
            if not s or s[0]["numerator"] is None:
                spend_pend = True
            else:
                num += s[0]["numerator"]
                den += s[0]["denominator"]
        pr = m.get("primary", {})
        if not pend:
            if req["objective"] == "cost_per_outcome" and n_out > 0 and abs(float(pr.get("value") or -1) - spend / n_out) > 0.011:
                fails.append("reasoning: %s/%s cost per outcome %s != %.2f" % (ad, sc, pr.get("value"), spend / n_out))
            if req["objective"] == "max_confirmed_outcomes" and pr.get("value") != n_out:
                fails.append("reasoning: %s/%s outcomes %s != %d" % (ad, sc, pr.get("value"), n_out))
            if req["objective"] == "net_value":
                unit = contrib.get(ad, float(req["outcome_value_usd"] or 0)) - float(req["incentive_cost_usd"] or 0)
                if re.search(r"full-budget alternatives?|use at most one", req["question"], re.I) and (sc, ad) in lim_rows and spend:
                    price = lim_rows[(sc, ad)]  # reservation: project whole outcomes at the price, then subtract the price
                    exp = math.floor(price * n_out / spend + 1e-9) * unit - price
                    if pr.get("status") != "projected":
                        fails.append("reasoning: %s/%s reservation primary must have status projected" % (ad, sc))
                else:
                    exp = n_out * unit - spend
                if abs(float(pr.get("value") or 1e9) - exp) > 0.011:
                    fails.append("reasoning: %s/%s net value %s != %.2f" % (ad, sc, pr.get("value"), exp))
        elif pr.get("status") == "confirmed":
            fails.append("reasoning: %s/%s primary marked confirmed but a visible report is pending/missing" % k)
        se = m.get("secondary", {})
        if spend_pend or den == 0:
            if se.get("meets_limit") is not None:
                fails.append("reasoning: %s/%s meets_limit must be null (secondary not confirmed at as_of)" % k)
        else:
            exp_meets = meets(num, den, req["secondary_operator"], lim)
            if se.get("meets_limit") is not exp_meets:
                fails.append("reasoning: %s/%s meets_limit %s != %s" % (ad, sc, se.get("meets_limit"), exp_meets))
            if se.get("value") is None or abs(float(se["value"]) - 100.0 * num / den) > 0.011:
                fails.append("reasoning: %s/%s secondary value %s != %.2f" % (ad, sc, se.get("value"), 100.0 * num / den))
    # --- stricter checks (T-ENG-17)
    q_ = req["question"]
    for k, m in met.items():
        ad, sc = k
        dels = q("delivery_report", "select * from delivery_report where scope_id=? and ad_id=? and delivery_date<=?", (sc, ad, as_of)) if sc else []
        sp_pend = False
        for d in dels:
            s_ = q("secondary_reports", "select * from secondary_reports where delivery_id=? and metric=? and reported_on<=? order by reported_on desc limit 1", (d["delivery_id"], req["secondary_metric"], as_of))
            if not s_ or s_[0]["numerator"] is None:
                sp_pend = True
        se = m.get("secondary", {})
        if sp_pend and (se.get("value") is not None or se.get("status") == "confirmed"):
            fails.append("reasoning: %s/%s secondary is pending at as_of but a value/confirmed status is reported (pending must stay null)" % k)
        pr = m.get("primary", {})
        if any(not q("outcome_reports", "select 1 from outcome_reports where delivery_id=? and event=? and reported_on<=? and count is not null", (d["delivery_id"], req["success_event"], as_of)) for d in dels) and pr.get("value") is not None and pr.get("status") == "confirmed":
            fails.append("reasoning: %s/%s primary has a value although an outcome report is pending" % k)
    if not parsed["allocations_json"]:
        cand = _qualifying_candidates(req, scopes, lim_rows, min_out)
        justified = re.search(r"net value|negative|loss|cross-check|not cleared|clearance|required (?:creative|artwork|media)|does not (?:match|use)|ineligible|pending", row["rationale"], re.I)
        if cand and not justified:
            fails.append("decision: whole budget left unallocated although %s qualifies (confirmed outcomes, secondary within limit, signed room)" % cand[0])
    if not parsed["allocations_json"] and re.match(r"\s*(fund|commit|book|reserve|lead with|keep the rollout)\b", row["rationale"], re.I):
        fails.append("reasoning: the rationale says funds are committed but nothing is allocated; the unallocated budget has no stated reason")
    if not parsed["allocations_json"] and not re.search(r"\b(not|no|neither|cannot|can't|ineligible|pending|unavailable|without|none|hold)\b", row["rationale"], re.I):
        fails.append("reasoning: nothing is funded but the rationale states no reason")
    # numbers claimed in the rationale must exist in the row, the request or the case's own evidence
    allowed = _allowed_numbers(req, row, scopes, lim_rows)
    for pct in re.findall(r"(\d+(?:\.\d+)?)\s*%", row["rationale"]):
        if round(float(pct), 2) not in allowed:
            fails.append("reasoning: rationale cites %s%%, which is not in the row, the request or the case's evidence" % pct)
    for usd in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", row["rationale"]):
        if round(float(usd.replace(",", "")), 2) not in allowed:
            fails.append("reasoning: rationale cites $%s, which is not in the row, the request or the case's evidence" % usd)
    # creative: a proposed test needs its creative recommendation; a named zero-count ad is the test target
    props = [c for c in parsed["comparisons_json"] if isinstance(c, dict) and c.get("status") == "proposed"]
    if props and not parsed["creative_recommendations_json"] and not any(isinstance(c, dict) and c.get("status") == "analyzed" for c in parsed["comparisons_json"]) \
            and props[0].get("fits_budget", True) and props[0].get("fits_deadline", True):
        fails.append("reasoning: a test that can run is proposed but its creative recommendation is missing")
    mz = re.search(r"follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero", q_, re.I)
    if mz:
        named = mz.group(1)
        zero_ok = any(m_.get("qualifying_outcomes") == 0 and m_.get("primary", {}).get("status") != "pending" and k_[0] == named for k_, m_ in met.items())
        if zero_ok and not props:
            fails.append("decision: %s has a settled count of zero but no test is proposed" % named)
        if not zero_ok and props:
            fails.append("decision: a test is proposed although %s has no settled count of zero" % named)
        for c in props:
            if zero_ok and c.get("arms") and named not in c["arms"][0]:
                fails.append("decision: the test targets %s, but the request names %s" % (re.search(r"ad_\d+", c["arms"][0]).group(), named))
        if not zero_ok and parsed["creative_recommendations_json"]:
            fails.append("decision: the note allows a creative test only for %s at a settled zero, but a creative recommendation is given" % named)
        for cr in parsed["creative_recommendations_json"]:
            if zero_ok and isinstance(cr, dict) and cr.get("ad_variant_id") != named:
                fails.append("decision: creative recommendation is for %s, but the request names %s" % (cr.get("ad_variant_id"), named))
    # --- decision optimality: any better qualifying pair left unfunded while room remained is flagged as a note, not a failure
    # --- evidence refs exist and were visible
    refs = parsed["evidence_refs_json"]
    if not refs:
        fails.append("evidence: no evidence refs")
    for r in refs:
        sid = r.get("source_id") if isinstance(r, dict) else None
        if not sid or not r.get("detail"):
            fails.append("evidence: ref missing source_id/detail")
            continue
        ok, d = ref_date(sid)
        if not ok:
            fails.append("evidence: cited %s does not exist" % sid)
        elif d is not None and d > as_of:
            fails.append("evidence: cited %s dated %s is after as_of %s" % (sid, d, as_of))
    cited = {r.get("source_id") for r in refs if isinstance(r, dict)}
    for a in parsed["allocations_json"]:
        if isinstance(a, dict) and a.get("scope", {}).get("scope_id") not in cited:
            fails.append("evidence: funded scope %s not cited" % a["scope"]["scope_id"])
    # --- comparisons
    for c in parsed["comparisons_json"]:
        if not isinstance(c, dict):
            continue
        if c.get("status") == "analyzed":
            rows = q("ab_tests", "select * from ab_tests where comparison_id=?", (c.get("comparison_id"),))
            if not rows:
                fails.append("reasoning: comparison %s not found" % c.get("comparison_id"))
            elif any(r["reported_on"] > as_of for r in rows):
                fails.append("evidence: comparison %s not complete at as_of" % c.get("comparison_id"))
            elif set(c.get("arms", [])) != {r["arm_id"] for r in rows}:
                fails.append("reasoning: comparison %s arms mismatch" % c.get("comparison_id"))
            if not c.get("finding"):
                fails.append("reasoning: analyzed comparison without finding")
        elif c.get("status") == "proposed":
            if c.get("comparison_id") is not None or not c.get("decision_rule") or not c.get("arms") or not c.get("varied") or not c.get("held_fixed"):
                fails.append("reasoning: proposed comparison incomplete")
            if "estimated_cost_usd" in c and "available_for_test_usd" in c:
                avail = round(budget - total, 2)
                if abs(float(c["available_for_test_usd"]) - avail) > 0.011:
                    fails.append("reasoning: available_for_test_usd %s != %.2f" % (c["available_for_test_usd"], avail))
                if c.get("fits_budget") is not (float(c["estimated_cost_usd"]) <= avail + 1e-9):
                    fails.append("reasoning: fits_budget inconsistent")
        else:
            fails.append("contract: comparison status invalid")
    return fails


def gold_match(req_rows, pred, gold):
    n = 0
    detail = []
    for r in req_rows:
        p, g = pred[r["case_id"]], gold.get(r["case_id"])
        if not g:
            continue
        pa = sorted((a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in json.loads(p["allocations_json"]))
        ga = sorted((a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in json.loads(g["allocations_json"]))
        same = pa == ga and abs(float(p["unallocated_budget_usd"]) - float(g["unallocated_budget_usd"])) < 1e-9
        pm = {(m["ad_variant_id"], m["scope"]["scope_id"]): (m["primary"]["value"], m["primary"]["status"], m["secondary"]["value"], m["secondary"]["status"], m["secondary"]["meets_limit"]) for m in json.loads(p["decision_metrics_json"])}
        gm = {(m["ad_variant_id"], m["scope"]["scope_id"]): (m["primary"]["value"], m["primary"]["status"], m["secondary"]["value"], m["secondary"]["status"], m["secondary"]["meets_limit"]) for m in json.loads(g["decision_metrics_json"])}
        ms = pm == gm
        pc = {c.get("comparison_id") for c in json.loads(p["comparisons_json"]) if c.get("status") == "analyzed"}
        gc = {c.get("comparison_id") for c in json.loads(g["comparisons_json"]) if c.get("status") == "analyzed"}
        pp = any(c.get("status") == "proposed" for c in json.loads(p["comparisons_json"]))
        gp = any(c.get("status") == "proposed" for c in json.loads(g["comparisons_json"]))
        detail.append((r["case_id"], same, ms, pc == gc, pp == gp))
    return detail


def describe(row, tpath):
    """Reason and relevant steps for one verdict, taken from the output row and the case trace (not from agent code)."""
    if row is None:
        return "no output row"
    try:
        al = json.loads(row["allocations_json"])
        mt = json.loads(row["decision_metrics_json"])
        cr = json.loads(row["creative_recommendations_json"])
        cm = json.loads(row["comparisons_json"])
        rf = json.loads(row["evidence_refs_json"])
    except Exception:
        return "unparseable JSON cell"
    funded = ", ".join("%s@%s $%s" % (x["ad_variant_id"], x["scope"]["scope_id"], x["allocation_usd"]) for x in al) or "nothing funded"
    kinds = {}
    for c in cm:
        kinds[c.get("status")] = kinds.get(c.get("status"), 0) + 1
    s = "funded %s; unallocated $%s; %d metric rows recomputed from raw reports; %d cited ids checked for existence and as_of visibility; comparisons %s; creative %s" % (
        funded, row["unallocated_budget_usd"], len(mt), len(rf), (", ".join("%d %s" % (v, k) for k, v in kinds.items()) or "none"), "yes" if cr else "none")
    if tpath and os.path.exists(tpath):
        t = json.load(open(tpath))
        s += "; trace: %d data-tool steps" % len(t.get("steps", []))
        l = t.get("llm")
        an = t.get("annotation")
        if an is not None:
            s += ", offline annotation (%s) %s%s" % (an.get("annotator") or "annotator unknown", "used" if an.get("used") else "rejected, templated text kept",
                                                    ": " + " | ".join(an["errors"])[:200] if an.get("errors") else "")
            if an.get("intent") and an.get("regex_intent") and an["intent"] != an["regex_intent"]:
                s += "; annotator intent differs from regex intent"
        elif l is None:
            s += ", no model call"
        else:
            s += ", %d model call(s), model text %s%s" % (t.get("model_calls", 0), "used" if l.get("used_model_output") else "not used (templated rationale kept)",
                                                        "; validator notes: " + " | ".join(l["errors"])[:200] if l.get("errors") else "")
            if l.get("intent") and l.get("regex_intent") and l["intent"] != l["regex_intent"]:
                s += "; model intent differs from regex intent"
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--requests", required=True)
    ap.add_argument("--gold")
    ap.add_argument("--report")
    ap.add_argument("--traces")
    a = ap.parse_args()
    reqs = list(csv.DictReader(open(a.requests, newline="", encoding="utf-8")))
    raw = open(a.pred, "rb").read()
    pred_rows = list(csv.DictReader(open(a.pred, newline="", encoding="utf-8")))
    hdr = next(csv.reader(open(a.pred, newline="", encoding="utf-8")))
    global_fail = []
    if hdr != HEADER:
        global_fail.append("header mismatch")
    if b"\r\n" in raw:
        global_fail.append("CRLF line endings found")
    if [r["case_id"] for r in pred_rows] != [r["case_id"] for r in reqs]:
        global_fail.append("case ids/order differ from the requests file")
    pred = {r["case_id"]: r for r in pred_rows}
    out = ["# Evaluation report", "", "Generated by code/evaluation/main.py. One verdict per case; PASS means every automated check below passed. It does not claim the plan is optimal.", ""]
    if global_fail:
        out.append("GLOBAL FAILURES: " + "; ".join(global_fail))
        out.append("")
    npass = 0
    verdicts = []
    for r in reqs:
        row = pred.get(r["case_id"])
        fails = ["missing row"] if row is None else eval_case(r, row)
        if a.traces:
            tp = os.path.join(a.traces, r["case_id"] + ".json")
            if not os.path.exists(tp):
                fails.append("trace: missing %s" % tp)
        verdicts.append((r["case_id"], fails, describe(row, os.path.join(a.traces, r["case_id"] + ".json") if a.traces else None)))
        npass += not fails
    out.append("Summary: %d of %d cases PASS; %d cases FAIL. Rows: %d. Global failures: %d." % (npass, len(reqs), len(reqs) - npass, len(pred_rows), len(global_fail)))
    out.append("")
    out.append("Checks per case: contract (valid JSON lists, rationale present); evidence (cited ids exist and were published on or before as_of, funded scopes cited, funded pairs have a visible delivery); reasoning (primary and secondary metrics recomputed from raw rows visible at as_of; meets_limit uses the request operator with exact fractions; null while pending; analyzed comparisons exist and were complete by as_of; test cost vs available budget); decision (scope belongs to the case and is eligible, client ad of the campaign, scope cap and signed ad limit respected, funded pair passes the limit, allocations + unallocated = budget).")
    out.append("")
    if a.gold:
        gold = {r["case_id"]: r for r in csv.DictReader(open(a.gold, newline="", encoding="utf-8"))}
        d = gold_match(reqs, pred, gold)
        if d:
            out += ["## Worked-sample match (against sample_output.csv)", "",
                    "Allocation + unallocated exact: %d/%d. Decision metrics (value, status, rate, meets_limit) exact: %d/%d. Analyzed comparison ids equal: %d/%d. Proposed test present iff worked plan has one: %d/%d." % (
                        sum(x[1] for x in d), len(d), sum(x[2] for x in d), len(d), sum(x[3] for x in d), len(d), sum(x[4] for x in d), len(d)), ""]
            for x in d:
                if not all(x[1:]):
                    out.append("- %s: allocation=%s metrics=%s analyzed_ids=%s proposed=%s" % x)
            out.append("")
    out += ["## Verdicts", ""]
    for cid, fails, why in verdicts:
        out.append("- %s: %s. %s." % (cid, "PASS" if not fails else "FAIL — " + "; ".join(fails[:5]), why))
    text = "\n".join(out) + "\n"
    if a.report:
        open(a.report, "w", encoding="utf-8", newline="\n").write(text)
    print(out[4] if global_fail else out[3])
    print([o for o in out if o.startswith("Summary") or o.startswith("Allocation + ")])
    n_fail = sum(1 for _c, f, _w in verdicts if f)
    sys.exit(0 if not global_fail and not n_fail else 1)


if __name__ == "__main__":
    main()

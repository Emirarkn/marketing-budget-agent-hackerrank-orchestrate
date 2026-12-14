#!/usr/bin/env python3
"""Edge-case audit over output.csv. Independent of agent code: reads the dataset and the predictions only.
python3 code/evaluation/edge_audit.py --pred output.csv --requests dataset/marketing_requests.csv [--out code/evaluation/edge_audit.md]
It does not judge optimality. It lists rows where the evaluator passes but a rule deserves a human look."""
import argparse, collections, csv, json, os, re, sqlite3

DS = os.environ.get("ORCH_DATASET") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dataset"))


def db(n):
    c = sqlite3.connect("file:%s?mode=ro" % os.path.join(DS, n + ".sqlite"), uri=True)
    c.row_factory = sqlite3.Row
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--requests", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    reqs = list(csv.DictReader(open(a.requests, newline="", encoding="utf-8")))
    pred = {r["case_id"]: r for r in csv.DictReader(open(a.pred, newline="", encoding="utf-8"))}
    S, O, D, L, SC = db("secondary_reports"), db("outcome_reports"), db("delivery_report"), db("ad_limits"), db("case_scopes")
    cnt = collections.Counter()
    flags = collections.defaultdict(list)
    for rq in reqs:
        cid, asof = rq["case_id"], rq["as_of"]
        row = pred[cid]
        mets = json.loads(row["decision_metrics_json"])
        alloc = json.loads(row["allocations_json"])
        left = float(row["unallocated_budget_usd"])
        # 1. pending / null / 0 / unavailable consistency
        for m in mets:
            p, s = m["primary"], m["secondary"]
            cnt["metric rows"] += 1
            cnt["primary " + p["status"]] += 1
            cnt["secondary " + s["status"]] += 1
            if p["status"] != "confirmed" and p["value"] is not None:
                flags["null/status"].append("%s %s@%s primary %s has value %s" % (cid, m["ad_variant_id"], m["scope"]["scope_id"], p["status"], p["value"]))
            if s["status"] != "confirmed" and (s["value"] is not None or s["meets_limit"] is not None):
                flags["null/status"].append("%s %s@%s secondary %s has value/meets" % (cid, m["ad_variant_id"], m["scope"]["scope_id"], s["status"]))
            if p["status"] == "confirmed" and p["value"] is None:
                flags["null/status"].append("%s %s@%s confirmed primary with null value" % (cid, m["ad_variant_id"], m["scope"]["scope_id"]))
            if m.get("qualifying_outcomes") == 0:
                cnt["confirmed zero outcomes (numeric 0)"] += 1
                if rq["objective"] == "cost_per_outcome" and p["value"] is not None:
                    flags["null/status"].append("%s zero outcomes but cost value %s" % (cid, p["value"]))
        # 2. operator direction, recomputed from raw numerator/denominator
        if rq["secondary_operator"] == ">=":
            cnt[">= cases"] += 1
            for m in mets:
                s = m["secondary"]
                if s["status"] == "confirmed" and s["value"] is not None:
                    ok = s["value"] + 1e-9 >= float(rq["secondary_limit_pct"])
                    if ok != bool(s["meets_limit"]):
                        flags[">= direction"].append("%s %s@%s value %s limit %s meets %s" % (cid, m["ad_variant_id"], m["scope"]["scope_id"], s["value"], rq["secondary_limit_pct"], s["meets_limit"]))
            for al in alloc:
                mm = [m for m in mets if m["ad_variant_id"] == al["ad_variant_id"] and m["scope"]["scope_id"] == al["scope"]["scope_id"]]
                if not mm or mm[0]["secondary"]["meets_limit"] is not True:
                    flags[">= direction"].append("%s funds %s@%s without a passing >= result" % (cid, al["ad_variant_id"], al["scope"]["scope_id"]))
        # 3. late evidence exposure (reports/deliveries dated after as_of exist for this case's scopes)
        scopes = [r["scope_id"] for r in SC.execute("select scope_id from case_scopes where case_id=?", (cid,))]
        late = 0
        for sc in scopes:
            for d in D.execute("select delivery_id,delivery_date from delivery_report where scope_id=?", (sc,)):
                late += d["delivery_date"] > asof
                late += S.execute("select count(*) from secondary_reports where delivery_id=? and reported_on>?", (d["delivery_id"], asof)).fetchone()[0]
                late += O.execute("select count(*) from outcome_reports where delivery_id=? and reported_on>?", (d["delivery_id"], asof)).fetchone()[0]
        if late:
            cnt["cases with evidence dated after as_of (ignored)"] += 1
        # 4. shared caps from question text, re-parsed here
        m = re.search(r"shared cap covers (ad_\d+) and (ad_\d+) together", rq["question"], re.I)
        if m:
            cnt["shared-cap cases"] += 1
            dated = [(d, float(v)) for d, v in re.findall(r"(?:published(?: and effective)?|effective) on (\d{4}-\d\d-\d\d)[^$]{0,60}\$(\d+(?:\.\d+)?)", rq["question"])]
            vis = sorted(x for x in dated if x[0] <= asof)
            tot = sum(x["allocation_usd"] for x in alloc if x["ad_variant_id"] in (m.group(1), m.group(2)))
            if vis:
                cnt["shared caps with dated values checked"] += 1
                if tot > vis[-1][1] + 1e-9:
                    flags["shared cap exceeded"].append("%s allocated %s over latest visible cap %s (%s)" % (cid, tot, vis[-1][1], vis[-1][0]))
                elif len(vis) < len(dated):
                    cnt["shared caps with a future-dated value ignored"] += 1
            else:
                flags["shared cap (no dated value parsed, manual look)"].append("%s ads %s+%s allocated %s" % (cid, m.group(1), m.group(2), tot))
        # 5. net_value with incentive cost
        if rq["objective"] == "net_value" and rq["incentive_cost_usd"]:
            cnt["net_value with incentive cases"] += 1
            for al in alloc:
                mm = [x for x in mets if x["ad_variant_id"] == al["ad_variant_id"] and x["scope"]["scope_id"] == al["scope"]["scope_id"]][0]
                if (mm["primary"]["value"] or 0) <= 0:
                    flags["net_value incentive"].append("%s funds %s@%s with non-positive net %s" % (cid, al["ad_variant_id"], al["scope"]["scope_id"], mm["primary"]["value"]))
        # 6. mixed measurement windows inside one funded or shown pair
        for m in mets:
            ds = [r["delivery_id"] for r in D.execute("select delivery_id from delivery_report where scope_id=? and ad_id=? and delivery_date<=?", (m["scope"]["scope_id"], m["ad_variant_id"], asof))]
            ws = set()
            for dl in ds:
                for r in S.execute("select window_days from secondary_reports where delivery_id=? and metric=? and reported_on<=?", (dl, rq["secondary_metric"], asof)):
                    ws.add(r["window_days"])
            if len(ws) > 1:
                flags["mixed window_days pooled in one pair"].append("%s %s@%s windows %s" % (cid, m["ad_variant_id"], m["scope"]["scope_id"], sorted(ws)))
        # 7. budget left while a passing pair still has cap headroom
        one_block = re.search(r"at most one|full-budget alternatives|shared cap covers", rq["question"], re.I)
        if left > 0 and not one_block:
            used_scope, used_pair = collections.Counter(), collections.Counter()
            for x in alloc:
                used_scope[x["scope"]["scope_id"]] += x["allocation_usd"]
                used_pair[(x["ad_variant_id"], x["scope"]["scope_id"])] += x["allocation_usd"]
            for m in mets:
                if m["primary"]["status"] != "confirmed" or m["secondary"]["meets_limit"] is not True or not (m.get("qualifying_outcomes") or 0):
                    continue
                sc = SC.execute("select eligible,max_spend_usd from case_scopes where scope_id=? and case_id=?", (m["scope"]["scope_id"], cid)).fetchone()
                if not sc or sc["eligible"] != 1 or not sc["max_spend_usd"]:
                    continue
                lim = [r for r in L.execute("select max_spend_usd,effective_on,reported_on from ad_limits where scope_id=? and ad_id=? and reported_on<=? and effective_on<=? order by effective_on,reported_on", (m["scope"]["scope_id"], m["ad_variant_id"], asof, asof))]
                cap = min(sc["max_spend_usd"] - used_scope[m["scope"]["scope_id"]], (lim[-1]["max_spend_usd"] if lim and lim[-1]["max_spend_usd"] is not None else 1e9) - used_pair[(m["ad_variant_id"], m["scope"]["scope_id"])])
                if cap >= 1:
                    flags["budget left although a passing pair has cap headroom (check min outcomes, shared cap, block, alternatives)"].append(
                        "%s left $%s; %s@%s headroom $%.0f" % (cid, row["unallocated_budget_usd"], m["ad_variant_id"], m["scope"]["scope_id"], cap))
    out = ["# Edge-case audit", "", "Independent of agent code; reads dataset + output.csv. Rows listed below passed the evaluator but deserve a human look. Counts:", ""]
    for k, v in sorted(cnt.items()):
        out.append("- %s: %d" % (k, v))
    out.append("")
    for k, v in flags.items():
        out += ["## %s (%d)" % (k, len(v)), ""] + ["- " + x for x in v[:40]] + (["- ... %d more" % (len(v) - 40)] if len(v) > 40 else []) + [""]
    if not flags:
        out.append("No flagged rows.")
    out += ["", "## Rules the 37 worked samples do not exercise (cannot be confirmed against an answer key)", "",
            "- Primary status `pending` / `unavailable` (31 / 10 metric rows in the 500): the worked samples only show `confirmed` primary values; whether the grader expects `pending` when the outcome count is unreported, and `unavailable` with a null value when confirmed outcomes are 0 for cost per outcome, is inferred from the output contract.",
            "- No row uses `partial_window` or `projected`: in the data each delivery has one measurement window, so partial windows were not found; net_value cases that project outcomes from a reservation price report a confirmed net value, not `projected`.",
            "- Multiple reports for one delivery/event are treated as corrections: the latest report visible at as_of replaces earlier ones (167 outcome and 76 secondary groups; counts both fall and rise, so they are not cumulative increments).",
            "- Shared caps and dated limits are read from question text (18 cases): the latest value dated on or before as_of is used."]
    text = "\n".join(out) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    print({k: len(v) for k, v in flags.items()}, dict(cnt))


if __name__ == "__main__":
    main()

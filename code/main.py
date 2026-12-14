#!/usr/bin/env python3
"""python3 code/main.py [--cases sample|scored] [--only case_01] [--out PATH] [--traces DIR]
       [--model claude-sonnet-5-5|claude-haiku-5-5 --approved] [--effort medium] [--workers 6] [--no-cache] [--ledger PATH]
Without --model the run is fully deterministic (0 model calls)."""
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent.tools import Tools, read_requests, DATASET
from agent.plan import build_row, apply_llm
from agent.output import write_csv

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="scored", choices=["sample", "scored"])
    ap.add_argument("--only")
    ap.add_argument("--out")
    ap.add_argument("--traces")
    ap.add_argument("--model")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--annotations", help="JSONL of offline annotations (no API); merged after code validation")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--approved", action="store_true", help="required with --model: set only after the operator approved this run and its cost estimate")
    ap.add_argument("--ledger")
    ap.add_argument("--intent", choices=["regex", "model"], default="regex",
                    help="who reads the question and the signed limit text: regex (default, 0 calls) or model (Claude reads, code validates; spends API credit, needs --model and --approved)")
    a = ap.parse_args()
    T0 = time.perf_counter()
    if a.annotations and a.model:
        sys.exit("--annotations and --model are separate paths; use one")
    if a.model and not a.approved:
        sys.exit("refusing to call a model: --model needs --approved (prior approval plus a cost estimate)")
    if a.intent == "model" and not (a.model and a.approved):
        sys.exit("--intent model calls the API: it needs --model <haiku|sonnet> and --approved (prior approval plus a cost estimate)")
    if a.model and not any(x in a.model for x in ("sonnet", "haiku")):
        sys.exit("only Sonnet or Haiku models may be used (Opus is coordinator-only)")
    f = "sample_marketing_requests.csv" if a.cases == "sample" else "marketing_requests.csv"
    if not os.path.exists(os.path.join(DATASET, "marketing_requests.csv")):
        sys.exit("dataset not found at %s; put it in ./dataset or set ORCH_DATASET (see README)" % os.path.abspath(DATASET))
    reqs = read_requests(os.path.join(DATASET, f))
    if a.only:
        reqs = [r for r in reqs if r["case_id"] in a.only.split(",")]
    out = a.out or os.path.join(ROOT, "output.csv")
    tdir = a.traces or os.path.join(ROOT, "code", "traces")
    os.makedirs(tdir, exist_ok=True)
    t = Tools()
    intent_report = {"mode": a.intent, "sources": {}, "disagreements": {}, "condition_readings": 0, "condition_fallbacks": 0}
    if a.intent == "model":  # phase 0: model READS question and signed limit text; code validates; nothing decided here
        from agent import reading as RD, conditions as COND, parse_request as P
        from agent.allocate import CROSS_CHECK
        from agent.llm import Client
        iled = a.ledger or os.path.join(ROOT, "code", "usage_ledger_intent.jsonl")
        open(iled, "w").close()
        ic = Client(model=a.model, effort=a.effort, ledger=iled)
        P.STRICT = True
        for r in reqs:
            rd, src, errs = RD.read_question(ic, r)
            RD.register(r, rd)
            intent_report["sources"][r["case_id"]] = src
            diff = RD.disagreements(rd, P.regex_reading(r["question"], r["as_of"]))
            if diff:
                intent_report["disagreements"][r["case_id"]] = diff
            t.begin_case(r["case_id"], r["as_of"])
            for l in t.get_ad_limits([s["scope_id"] for s in t.get_scopes(r["case_id"])]):
                if (l["reason"] or "").startswith(CROSS_CHECK) and l["reason"] not in COND.READINGS:
                    c, cerrs = COND.read_reason(ic, r["case_id"], l["reason"])
                    if c is None:
                        intent_report["condition_fallbacks"] += 1
                    else:
                        COND.READINGS[l["reason"]] = c
                        intent_report["condition_readings"] += 1
    built, lat = [], {}
    for r in reqs:  # phase 1: deterministic decision (allocations, metrics, comparisons, refs, templated rationale)
        t0 = time.perf_counter()
        ctx = {}
        row = build_row(t, r, ctx)
        lat[r["case_id"]] = time.perf_counter() - t0
        built.append((r, row, ctx, list(t.trace), t.get_brief(r["campaign_id"])))
    llm = {}
    client = None
    ledger = None
    if a.model:  # phase 2: Claude agent layer (rationale + creative only)
        from agent import claude_layer as CL
        from agent.llm import Client
        ledger = a.ledger or os.path.join(ROOT, "code", "usage_ledger.jsonl")
        open(ledger, "w").close()
        client = Client(model=a.model, effort=a.effort, ledger=ledger)
        cache = None if a.no_cache else os.path.join(ROOT, "code", ".llm_cache", a.model + "-" + a.effort)

        def work(item):
            r, row, ctx, trace, brief = item
            tl = Tools()
            tl.begin_case(r["case_id"], r["as_of"])
            facts, brief_s = CL.make_facts(row, ctx, brief)
            t0 = time.perf_counter()
            res = CL.run_case(client, tl, facts, brief_s, cache)
            res["latency_s"] = time.perf_counter() - t0
            res["tool_trace"] = tl.trace
            return r["case_id"], res
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for cid, res in ex.map(work, built):
                llm[cid] = res
    ann = None
    if a.annotations:  # phase 2b: offline annotations (no API)
        from agent import annotations as AN
        from agent.packs import build_pack
        recs, dup = AN.load(a.annotations)
        ann = {"file": os.path.basename(a.annotations), "records": len([k for k in recs if not k.startswith("__bad")]), "duplicates": dup,
               "bad_lines": len([k for k in recs if k.startswith("__bad")]), "used": 0, "rejected": 0, "missing": 0, "annotators": {}}
        tl = Tools()
        for r, row, ctx, trace, brief in built:
            rec = recs.get(r["case_id"])
            if rec is None:
                ann["missing"] += 1
                continue
            tl.begin_case(r["case_id"], r["as_of"])
            pack, seen = build_pack(tl, row, ctx, brief)
            res = AN.check(pack, seen, rec)
            llm[r["case_id"]] = dict(res, steps=[], latency_s=0.0, tool_trace=[])
            ann["used" if res["ok"] else "rejected"] += 1
            ann["annotators"][str(rec.get("annotator"))] = ann["annotators"].get(str(rec.get("annotator")), 0) + (1 if res["ok"] else 0)
    rows = []
    for r, row, ctx, trace, brief in built:
        res = llm.get(r["case_id"])
        used = bool(res and res["ok"])
        if used:
            apply_llm(row, ctx, res)
        with open(os.path.join(tdir, r["case_id"] + ".json"), "w", encoding="utf-8") as fh:
            tr = {"case_id": r["case_id"], "as_of": r["as_of"], "model_calls": res["calls"] if res else 0, "steps": trace}
            if res and a.annotations:
                tr["annotation"] = {"used": used, "annotator": res.get("annotator"), "errors": res["errors"], "intent": res["intent"], "regex_intent": ctx["regex_intent"]}
            elif res:
                tr["llm"] = {"model": a.model, "used_model_output": used, "from_cache": res["from_cache"], "errors": res["errors"], "intent": res["intent"],
                             "regex_intent": ctx["regex_intent"], "latency_s": round(res["latency_s"], 2), "turns": res["steps"], "model_tool_trace": res["tool_trace"]}
            json.dump(tr, fh, ensure_ascii=False, indent=1)
        rows.append(row)
    from agent import consistency as CS, parse_request as P2
    flagged = {}
    for (r, row, ctx, trace, brief) in built:
        fl = CS.flags(row, {"model": P2.READINGS.get(r["question"]), "regex": P2.regex_reading(r["question"], r["as_of"])})
        if fl:
            flagged[r["case_id"]] = fl
    write_csv(out, rows)
    msg = "wrote %d rows to %s; deterministic total %.2fs" % (len(rows), out, sum(lat.values()))
    if client:
        ok = sum(1 for v in llm.values() if v["ok"])
        msg += "; model %s: %d cases ok of %d, %d live calls, tokens %s" % (a.model, ok, len(llm), client.calls, client.totals)
    else:
        msg += "; model calls: 0"
    summary = {"ledger": ledger if a.model else None, "annotations": ann, "model": a.model, "effort": a.effort if a.model else None, "cases": len(rows), "workers": a.workers if a.model else 0,
               "deterministic_seconds": round(sum(lat.values()), 3), "wall_seconds": round(time.perf_counter() - T0, 2),
               "cache_hits": sum(1 for v in llm.values() if v["from_cache"]), "live_calls": client.calls if client else 0,
               "cases_model_output_used": sum(1 for v in llm.values() if v["ok"]), "cases_templated_fallback": sum(1 for v in llm.values() if not v["ok"]),
               "api_errors": sum(1 for v in llm.values() for e in v["errors"] if e.startswith("api:")),
               "validation_rejections": sum(1 for v in llm.values() for e in v["errors"] if e.startswith("validation")),
               "latency_seconds": sorted(round(v["latency_s"], 2) for v in llm.values() if not v["from_cache"] and v.get("calls", 0) > 0)}
    summary["intent"] = {k: v for k, v in intent_report.items() if k not in ("sources", "disagreements")}
    summary["intent"]["regex_fallback_cases"] = sorted(c for c, s_ in intent_report["sources"].items() if s_ == "regex_fallback")
    summary["intent"]["model_vs_regex_disagreement_cases"] = len(intent_report["disagreements"])
    summary["consistency_flags"] = flagged
    json.dump(intent_report["disagreements"], open(os.path.join(ROOT, "code", "intent_disagreements.json"), "w"), indent=1)
    json.dump(summary, open(os.path.join(ROOT, "code", "run_summary.json"), "w"), indent=1)
    print(msg)


if __name__ == "__main__":
    main()

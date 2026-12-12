#!/usr/bin/env python3
"""Builds evaluation/usage_report.md from the usage ledger and run_summary.json written by main.py (real counters only).
python3 code/evaluation/usage_report.py [--ledger code/usage_ledger.jsonl] [--summary code/run_summary.json] [--out code/evaluation/usage_report.md]"""
import argparse, collections, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agent.llm import PRICES, cost_usd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=os.path.join(ROOT, "usage_ledger.jsonl"))
    ap.add_argument("--summary", default=os.path.join(ROOT, "run_summary.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "evaluation", "usage_report.md"))
    a = ap.parse_args()
    s = json.load(open(a.summary))
    recs = [json.loads(l) for l in open(a.ledger) if l.strip()] if (s.get("ledger") and os.path.exists(a.ledger)) else []
    n = s["cases"]
    ann = s.get("annotations")
    out = ["# Token usage and cost (final full-dataset run)", ""]
    if ann:
        out += ["**Plainly: the submitted output.csv uses annotations written inside Claude Code subscription sessions by " + " and ".join("%s (%d records)" % (m, c) for m, c in ann["annotators"].items()) + ". A record is one case text, not one model call. No Anthropic text-generation call was made for it and no API credit was spent (only free token-counting requests, see below). The earlier live Opus API measurements are kept below as separate evidence and are not part of the submitted output.**", ""]
        out += ["Run: `python3 code/main.py --annotations %s` over %d requests. No generation API was called. The rationale and creative text of %d cases come from offline annotations written by a Claude Code session; %d records were rejected by the same code validation as the API layer (numbers and ids must exist in the case pack) and kept the templated text; %d cases had no annotation." % (ann["file"], n, ann["used"], ann["rejected"], ann["missing"]), "",
                "| Provider | Model | Calls | Input tokens | Output tokens | Est. cost (USD) |", "| --- | --- | --- | --- | --- | --- |"]
        tok = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence", "annotation-token-counts.json")
        if os.path.exists(tok):
            tj = json.load(open(tok))
            per = collections.OrderedDict()
            for r in tj["rows"]:
                b = per.setdefault(r["model"], [0, 0, 0])
                b[0] += 1; b[1] += r["input_tokens"]; b[2] += r["output_tokens"]
            out[-2:] = ["| Provider | Model | Annotations (one per case) | Input tokens | Output tokens | Est. cost (USD) |", "| --- | --- | --- | --- | --- | --- |"]
            tc = ti = to = 0.0
            for m, (c, i, o) in per.items():
                pr = PRICES[m]; cost = (i * pr[0] + o * pr[1]) / 1e6
                out.append("| claude-code-session (subscription, counted post hoc) | %s | %d | %d | %d | $%.2f (list price, not charged) |" % (m, c, i, o, cost))
                tc += cost; ti += i; to += o
            out += ["| **Total** | | %d | %d | %d | $%.2f |" % (n, ti, to, tc), "",
                    "Average per request: %.0f input + %.0f output tokens, 1 annotation, $%.4f. Calls: %d annotations, one per case (not API calls, no API credit was spent)." % (ti / n, to / n, tc / n, n), "",
                    "How these numbers were obtained: " + tj["method"] + " Prices (USD per 1M tokens, input / output): " + "; ".join("%s %g/%g" % (m, PRICES[m][0], PRICES[m][1]) for m in per) + ". Treat the totals as a lower bound of what the sessions consumed, since overhead and discarded drafts are excluded. The only Anthropic API requests behind this table are about 1,000 free count_tokens requests (no text generated, no credit spent). Raw per-case counts: `code/evaluation/evidence/annotation-token-counts.json`.", ""]
        else:
            for m, c in ann["annotators"].items():
                out.append("| claude-code-session (subscription) | %s (%d records used) | unknown | unknown | unknown | not metered (subscription, no API charge) |" % (m, c))
            out += ["", "Calls and token counts for the annotation sessions are unknown: a Claude Code session on a subscription does not expose per-call counters here, and none were measured. Nothing in this report is estimated.", ""]
        out += ["Scope of the annotations: rationale text and one optional creative recommendation per case. Allocations, metrics, comparisons and evidence refs are computed in code and identical with and without annotations. Nondeterminism: annotation text depends on the annotating session; the committed annotations file makes the run repeatable (`--annotations` reads it, no model needed).", ""]
    if not ann:
        out.append("Run: `python3 code/main.py%s` over %d requests. Counters below come from the per-call usage ledger written during that run (response `usage` fields), not estimates." % (
            (" --model %s --effort %s" % (s["model"], s["effort"])) if s["model"] else "", n))
        out.append("")
        by = collections.OrderedDict()
        for r in recs:
            b = by.setdefault(r["model"], {"calls": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0})
            b["calls"] += 1
            for k in ("input", "output", "cache_read", "cache_write"):
                b[k] += r[k]
            b["cost"] += cost_usd(r["model"], r) or 0.0
        out += ["| Provider | Model | Calls | Input tokens | Output tokens | Cache read | Cache write | Est. cost (USD) |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        if by:
            for m, b in by.items():
                out.append("| Anthropic | %s | %d | %d | %d | %d | %d | $%.2f |" % (m, b["calls"], b["input"], b["output"], b["cache_read"], b["cache_write"], b["cost"]))
        else:
            out.append("| none | none | 0 | 0 | 0 | 0 | 0 | $0.00 |")
        tot_in = sum(b["input"] + b["cache_read"] + b["cache_write"] for b in by.values())
        tot_out = sum(b["output"] for b in by.values())
        cost = sum(b["cost"] for b in by.values())
        out += ["", "Total tokens: %d (input incl. cache %d, output %d). Average per request: %.0f tokens, %.2f calls. Estimated total cost: $%.2f; per request: $%.4f (%d requests)." % (
            tot_in + tot_out, tot_in, tot_out, (tot_in + tot_out) / n, s["live_calls"] / n, cost, cost / n, n), ""]
        out.append("Prices used (USD per 1M tokens, input / output / cache read / 5-minute cache write), checked against the public pricing page and the Models API on 2026-12-12: " +
                   "; ".join("%s %s" % (m, "/".join("%g" % x for x in PRICES[m])) for m in by) + "." if by else "No model was called.")
        out.append("")
        lat = s["latency_seconds"]
        if lat:
            out.append("Latency per case (model phase, live calls only): median %.1f s, p90 %.1f s, max %.1f s, with %d parallel workers; wall clock for the whole run %.0f s. Deterministic data-tool phase for all cases: %.2f s." % (
                lat[len(lat) // 2], lat[int(len(lat) * 0.9) - 1 if len(lat) > 1 else 0], lat[-1], s["workers"], s["wall_seconds"], s["deterministic_seconds"]))
        else:
            out.append("Wall clock %.2f s (deterministic only)." % s["wall_seconds"])
        out += ["", "Reliability: model output used in %d of %d cases; %d fell back to the templated rationale; %d API errors; %d validator rejections (each gets one corrective retry). Cache hits in this run: %d (cached cases are not re-billed and are not in the counters above)." % (
            s["cases_model_output_used"], n, s["cases_templated_fallback"], s["api_errors"], s["validation_rejections"], s["cache_hits"]), "",
            "Scope of the model: it writes the rationale and the creative recommendation only. Allocations, metrics, comparisons and evidence refs are computed in code and are identical with and without the model.",
            "Nondeterminism: model text can differ between runs. Allocations, metrics and comparisons are deterministic. Setting `--no-cache` forces fresh calls; the per-case cache under `code/.llm_cache/` is excluded from the submission."]
    man = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence", "manifest.json")
    if os.path.exists(man):
        out += ["", "## Evidence of the model layer from earlier live runs (not part of the submitted CSV)", "",
                "The submitted `output.csv` was generated with the model off (0 calls, see above) because the API credit was exhausted. These live runs were made earlier with the Claude agent layer; their raw per-call ledgers are in `code/evaluation/evidence/`.", "",
                "| Ledger | Calls | Input tokens | Output tokens | Est. cost (USD) | What it shows |", "| --- | --- | --- | --- | --- | --- |"]
        for e in json.load(open(man)):
            rs = [json.loads(l) for l in open(os.path.join(os.path.dirname(man), e["file"])) if l.strip()]
            ci = sum(r["input"] + r["cache_read"] + r["cache_write"] for r in rs)
            co = sum(r["output"] for r in rs)
            cc = sum((cost_usd(r["model"], r) or 0) for r in rs)
            out.append("| %s | %d | %d | %d | $%.2f | %s |" % (e["file"], len(rs), ci, co, cc, e["what"]))
    open(a.out, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()

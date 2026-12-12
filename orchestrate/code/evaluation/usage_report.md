# Token usage and cost (final full-dataset run)

Run: `python3 code/main.py` over 500 requests. Counters below come from the per-call usage ledger written during that run (response `usage` fields), not estimates.

| Provider | Model | Calls | Input tokens | Output tokens | Cache read | Cache write | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| none | none | 0 | 0 | 0 | 0 | 0 | $0.00 |

Total tokens: 0 (input incl. cache 0, output 0). Average per request: 0 tokens, 0.00 calls. Estimated total cost: $0.00; per request: $0.0000 (500 requests).

No model was called.

Wall clock 0.70 s (deterministic only).

Reliability: model output used in 0 of 500 cases; 0 fell back to the templated rationale; 0 API errors; 0 validator rejections (each gets one corrective retry). Cache hits in this run: 0 (cached cases are not re-billed and are not in the counters above).

Scope of the model: it writes the rationale and the creative recommendation only. Allocations, metrics, comparisons and evidence refs are computed in code and are identical with and without the model.
Nondeterminism: model text can differ between runs. Allocations, metrics and comparisons are deterministic. Setting `--no-cache` forces fresh calls; the per-case cache under `code/.llm_cache/` is excluded from the submission.

## Evidence of the model layer from earlier live runs (not part of the submitted CSV)

The submitted `output.csv` was generated with the model off (0 calls, see above) because the API credit was exhausted. These live runs were made earlier with the Claude agent layer; their raw per-call ledgers are in `code/evaluation/evidence/`.

| Ledger | Calls | Input tokens | Output tokens | Est. cost (USD) | What it shows |
| --- | --- | --- | --- | --- | --- |
| sample37-run1.ledger.jsonl | 52 | 233815 | 31763 | $1.57 | 37 worked samples, claude-opus-5-5, effort medium, first prompt version. Allocations/metrics identical to the deterministic core (37/37). Creative presence matched the worked plan in 36/37. |
| sample37-run2.ledger.jsonl | 52 | 245607 | 32564 | $1.63 | 37 worked samples, claude-opus-5-5, effort medium, final prompt version. Model output used in 37/37 cases; allocations/metrics identical to the deterministic core (37/37); creative presence matched the worked plan in 37/37 (tuned on these samples, not held-out); 3 validator rejections, each fixed by one retry; latency per case median 7.7 s, max 14.0 s with 6 workers. |
| partial500-credit-exhausted.ledger.jsonl | 124 | 478050 | 64051 | $3.19 | First 500-case attempt: 74 cases answered, the remaining 426 failed with 'credit balance is too low' and fell back to templated text. Discarded; not used for any submitted file. |

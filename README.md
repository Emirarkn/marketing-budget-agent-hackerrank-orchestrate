# Campaign Budget Agent — HackerRank Orchestrate (adjusted version)

An **adjusted version** of the agent I submitted to the HackerRank Orchestrate (December 2026) challenge *"Are the Campaigns Working?"*. The submitted agent finished in the **top 12% of the contest (#534 of 4,587)**. This repo is a cleaned-up, dataset-independent adjustment of it, not the exact submission: the dataset and the data-derived text and clearance records are left out (see below).

The task: for 500 marketing requests, decide how to spend a budget across ads and placements using only evidence visible at the request's `as_of` date (delivery, outcome and limit reports in SQLite, campaign briefs, video segments), and explain the decision.

> **Status of the intent reading (read this first).** In the contest submission the request intent (creative / new test / analysis) and the
> structured asks inside the question were read by **regex tuned on the 37 worked samples**, and a signed-limit prefix rule ("Cross-check this
> unit") decided whether a unit could be booked. A model's own reading of intent was logged beside the regex but never decided anything; the two
> disagreed on 187 of 500 cases and those were never reviewed, and there is no hand-labeled ground truth for intent.
> This version **implements** a fix: with `--intent model` Claude reads the question and the limit text, code validates every extracted value
> against the source text, and the regex becomes a visible fallback and a comparison. A consistency check flags rows whose reader says a creative
> or test was requested but the row has none.
> **It is implemented and unit-tested with a fake transport, but not yet run against the API and not measured.** No claim of "fixed and verified"
> is made. The default run is still the regex path (identical output to before). Measuring it is the next step: [docs/LABELING_PROTOCOL.md](docs/LABELING_PROTOCOL.md).

## Approach

Hybrid, with a hard split between what code decides and what text is written around it.

- **Code decides** (deterministic, standard library only): evidence visibility cut-off, pooling of deliveries, pending vs. confirmed reports, secondary-limit checks with exact fractions, eligibility, scope caps and budget in whole dollars, A/B test analysis, every metric.
- **Text layer** (rationale, creative recommendation, intent reading) is written separately and validated by code before merging: every dollar amount and every `ad_/scope_/delivery_` id in the text must exist in the facts built from the allocation. Invalid text falls back to a template.
- Intent and limit text: `--intent regex` (default) or `--intent model` (Claude reads, code validates; see status above).
- Two ways to produce the text layer: live Claude calls (`--model`, needs an API key and explicit `--approved`), or pre-written annotation records merged with `--annotations`.

See [docs/DESIGN.md](docs/DESIGN.md) for the module walkthrough and [docs/KNOWN_LIMITS.md](docs/KNOWN_LIMITS.md) for what does not work.

## Results (honest summary)

- Matches the 37 worked sample plans in 37/37 cases (allocations and metrics). The deterministic rules were tuned on these samples, so this is not a held-out score.
- An independent evaluator (`code/evaluation/main.py`, reads only the dataset and the output) passes 500/500 rows on contract, eligibility, caps, budget and evidence visibility. It does not prove the plan is optimal.
- The official leaderboard score is not reproduced here; the rank above is the only external result I have.
- Token and cost accounting: [code/evaluation/usage_report.md](code/evaluation/usage_report.md).

## Running it

Python 3 standard library only. The challenge dataset is **not** included; get it from the official starter repo and place it in `./dataset`, or point `ORCH_DATASET` at any folder with the same layout:

```
dataset/
  marketing_requests.csv
  ads.sqlite  case_scopes.sqlite  delivery_report.sqlite  outcome_reports.sqlite  ad_limits.sqlite  ab_tests.sqlite
  campaign_briefs/   media/
```

```bash
export ORCH_DATASET=/path/to/dataset          # optional if ./dataset exists
python3 code/main.py                           # writes output.csv (500 rows) and code/traces/, 0 model calls
python3 code/evaluation/main.py --pred output.csv --requests "$ORCH_DATASET/marketing_requests.csv"
python3 -m unittest discover -s code/tests -t code   # data-dependent tests skip themselves without a dataset
```

Optional inputs:

- `--annotations FILE.jsonl` merges pre-written text records (one JSON object per case: `rationale`, `creative_recommendations`, `intent`); `python3 code/export_packs.py` exports the per-case evidence packs to write them from.
- `code/clearances/visual_clearances.jsonl` holds recorded verdicts about whether the footage that played meets a signed handoff (format in `code/agent/clearances.py`). Without it, units are treated as cleared.
- `--model claude-sonnet-5-5 --approved` runs the live Claude layer (`ORCHESTRATE_API_KEY` or `ANTHROPIC_API_KEY`). It spends API credit; nothing is called without `--model`.

## Cost

Nothing runs unless you pass `--model` and `--approved` (and `--intent model` for the reader). Default runs make 0 calls and cost $0.
Estimates at list prices from `agent/llm.py` (USD per 1M tokens in/out: Haiku 5.5 0.10/0.50, Sonnet 5.5 2/10); the intent reader was **not measured**,
the figures are my estimates:

| Run | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| Intent reader, 500 cases (about 0.45M in, 0.1M out) | about $0.10 | about $1.9 |
| Limit-text reader (about 12 flagged limit rows, 1-2 calls each) | under $0.01 | under $0.05 |
| Text layer (rationale, creative), 500 cases | about $0.76 | about $9.2 |

The last row is scaled linearly from the measured 37-sample live runs (Haiku $0.056, Sonnet $0.683). Earlier measured runs and their ledgers are in
`code/evaluation/evidence/`, and a retry roughly doubles the calls of a case that fails validation. Actual spend while preparing this version: $0
(one free token-count request only to check connectivity).

## What is not in this repo

The dataset, the submitted `output.csv`, the annotation and clearance records written for the submission (they are derived from the dataset), and session traces. Because the annotation and clearance records are missing, a fresh run reproduces the allocations of the submission only where no clearance verdict applied, and uses template text.

## Layout

```
code/agent/       tools (as_of-guarded data access), evidence, allocation, metrics, comparisons, creative, Claude layer
code/evaluation/  independent evaluator, edge-case audit, usage report, measured live-run ledgers
code/tests/       unit and acceptance tests
docs/             design notes, known limits
```

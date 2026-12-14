# Are the Campaigns Working? — ad budget allocation agent

An **adjusted version** of the agent I submitted to the HackerRank Orchestrate (December 2026) challenge *"Are the Campaigns Working?"*. The submitted agent finished in the **top 12% of the contest (#534 of about 4,500)**. This repo is a cleaned-up, dataset-independent adjustment of it, not the exact submission: the dataset and the data-derived text and clearance records are left out (see below).

The task: for 500 marketing requests, decide how to spend a budget across ads and placements using only evidence visible at the request's `as_of` date (delivery, outcome and limit reports in SQLite, campaign briefs, video segments), and explain the decision.

## Approach

Hybrid, with a hard split between what code decides and what text is written around it.

- **Code decides** (deterministic, standard library only): evidence visibility cut-off, pooling of deliveries, pending vs. confirmed reports, secondary-limit checks with exact fractions, eligibility, scope caps and budget in whole dollars, A/B test analysis, every metric.
- **Text layer** (rationale, creative recommendation, intent reading) is written separately and validated by code before merging: every dollar amount and every `ad_/scope_/delivery_` id in the text must exist in the facts built from the allocation. Invalid text falls back to a template.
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

## What is not in this repo

The dataset, the submitted `output.csv`, the annotation and clearance records written for the submission (they are derived from the dataset), and session traces. Because the annotation and clearance records are missing, a fresh run reproduces the allocations of the submission only where no clearance verdict applied, and uses template text.

## Layout

```
code/agent/       tools (as_of-guarded data access), evidence, allocation, metrics, comparisons, creative, Claude layer
code/evaluation/  independent evaluator, edge-case audit, usage report, measured live-run ledgers
code/tests/       unit and acceptance tests
docs/             design notes, known limits
```

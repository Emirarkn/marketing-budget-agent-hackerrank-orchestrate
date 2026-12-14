# Marketing Budget Agent — HackerRank Orchestrate (adjusted version)

![HackerRank Orchestrate](https://img.shields.io/badge/HackerRank%20Orchestrate-Top%2012%25-brightgreen) ![Rank](https://img.shields.io/badge/rank-%23534%20of%204%2C587-blue) ![Python](https://img.shields.io/badge/python-3%20stdlib%20only-lightgrey)

**Result:** top 12% in the HackerRank Orchestrate contest, **#534 of 4,587** participants (December 2026, challenge *"Are the Campaigns Working?"*). This repo is an **adjusted version** of the agent I submitted, cleaned up and made dataset-independent, not the exact submission.

## What it does

- For each of 500 marketing requests, decides how to split an ad budget across ads and placements, using only evidence visible at the request's `as_of` date (delivery, outcome and limit reports in SQLite, campaign briefs, video segments).
- Computes every number in code: allocations, metrics, limit checks, A/B test analysis.
- Explains the decision in a rationale and, when asked, a creative recommendation, with text that code validates against the facts.

## Architecture: code decides, Claude explains

```mermaid
flowchart LR
    A[Request + question] --> B[Reader<br/>regex or Claude]
    B --> C[Validation<br/>every value must be in the source text]
    C --> D[Allocation in code<br/>as_of cut-off, limits, caps, budget]
    D --> E[Explanation<br/>rationale + creative, validated]
    E --> F[output.csv]
    D --> G[Evaluator + consistency check]
```

- **Code decides** (deterministic, Python standard library only): evidence visibility cut-off, pooling of deliveries, pending vs. confirmed reports, secondary-limit checks with exact fractions, eligibility, scope caps and budget in whole dollars, A/B analysis, every metric.
- **Claude reads and explains, code validates**: dollar amounts and every `ad_/scope_/delivery_` id in generated text must exist in the facts built from the allocation; invalid text falls back to a template.
- More detail: [docs/DESIGN.md](docs/DESIGN.md).

## What changed after the contest

**The error.** In the submission, the request intent (creative / new test / analysis of a finished test) and the structured asks inside the question were read by **regex tuned on the 37 worked samples**, and a prefix rule ("Cross-check this unit") decided whether a signed unit could be booked. A model's own reading of intent was logged beside the regex but never decided anything. The two disagreed on **187 of 500** cases; those were never reviewed, and there is no hand-labeled ground truth for intent.

**The change.** With `--intent model` Claude reads the question and the limit text; code validates every extracted number, ad id, date and quote against the source; the regex becomes a visible fallback and a comparison; limit text is translated to conditions that code compares with the ad's own data; a consistency check flags rows where a reader says a creative or test was requested but the row has none.

**Status: implemented and unit-tested with a fake transport, not yet run against the API and not measured.** I do not claim it is fixed or verified. The default run is still the regex path and produces the same output as before. Measuring it is the next step: [docs/LABELING_PROTOCOL.md](docs/LABELING_PROTOCOL.md).

## Results

- Matches the 37 worked sample plans in 37/37 cases (allocations and metrics). The rules were tuned on these samples, so this is not a held-out score.
- An independent evaluator (`code/evaluation/main.py`, reads only the dataset and the output) passes 500/500 rows on contract, eligibility, caps, budget and evidence visibility. It does not prove the plan is optimal.
- The official leaderboard score is not reproduced here; the rank above is the only external result I have.
- Token and cost accounting: [code/evaluation/usage_report.md](code/evaluation/usage_report.md).

## How to run

Python 3 standard library only. The challenge dataset is **not** included: get it from the official starter repo and place it in `./dataset`, or point `ORCH_DATASET` at a folder with the same layout:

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

- `--annotations FILE.jsonl` merges pre-written text records (`rationale`, `creative_recommendations`, `intent`); `python3 code/export_packs.py` exports the per-case evidence packs to write them from.
- `code/clearances/visual_clearances.jsonl` holds recorded verdicts on whether the footage that played meets a signed handoff (format in `code/agent/clearances.py`). Without it, units are treated as cleared.
- `--model claude-haiku-5-5 --approved` runs the live text layer; add `--intent model` for the model reader. Needs `ORCHESTRATE_API_KEY` or `ANTHROPIC_API_KEY`. Spends API credit; nothing is called without `--model`.

## Cost

Default runs make 0 calls and cost $0. Estimates at list prices from `agent/llm.py` (USD per 1M tokens in/out: Haiku 5.5 0.10/0.50, Sonnet 5.5 2/10). The intent reader was **not measured**; these are my estimates:

| Run | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| Intent reader, 500 cases (about 0.45M in, 0.1M out) | about $0.10 | about $1.9 |
| Limit-text reader (about 12 flagged limit rows, 1-2 calls each) | under $0.01 | under $0.05 |
| Text layer (rationale, creative), 500 cases | about $0.76 | about $9.2 |

The last row is scaled linearly from the measured 37-sample live runs (Haiku $0.056, Sonnet $0.683); ledgers are in `code/evaluation/evidence/`. A retry roughly doubles the calls of a case that fails validation.

## Known limits and next step

Full list: [docs/KNOWN_LIMITS.md](docs/KNOWN_LIMITS.md). The main ones:

- Intent reading by regex (default) is tuned on 37 samples; the model reader is unmeasured.
- Six "Cross-check" cases left $260 unallocated in the submission (the prefix rule does not read the artwork).
- About 10 regexes for dates and slots in signed texts (`agent/timeline.py`) remain in both modes.
- **Next step:** the labeling protocol (about 100 disagreements plus about 100 agreements, independent labeler, 40 hand labels to calibrate), then let the more accurate reader decide.

## What is not in this repo

The dataset, the submitted `output.csv`, the annotation and clearance records written for the submission (they are derived from the dataset), and session traces. Because of that, a fresh run reproduces the submission's allocations only where no clearance verdict applied, and uses template text.

## Layout

```
code/agent/       tools (as_of-guarded data access), evidence, allocation, metrics, comparisons, creative, readers, Claude layer
code/evaluation/  independent evaluator, edge-case audit, usage report, measured live-run ledgers
code/tests/       unit and acceptance tests
docs/             design notes, known limits, labeling protocol
```

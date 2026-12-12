# Are the Campaigns Working? — solution (deterministic core, build 1)

Setup: Python 3 standard library only (sqlite3, csv, json). No installs.

Reproduce: `python3 code/main.py` → `output.csv` (500 rows) and `code/traces/<case_id>.json`.
Samples: `python3 code/main.py --cases sample --out /tmp/s.csv --traces /tmp/tr`.
Evaluate: `python3 code/evaluation/main.py --pred output.csv --requests dataset/marketing_requests.csv --traces code/traces --report code/evaluation/evaluation.md`
(add `--gold dataset/sample_output.csv` with the sample files for worked-plan match rates). Tests: `cd code && python3 -m unittest discover -s tests -t .`.

How it works: tools (`agent/tools.py`) read the brief, scopes, deliveries, outcome/secondary reports, signed ad limits, A/B tests and video segments, with every report table filtered to `reported_on <= as_of`. `evidence.py` pools deliveries per (ad, scope), takes the latest visible report per delivery (so a later signed review replaces a cumulative snapshot), marks pending reports as pending and checks the secondary limit with exact fractions and the request's operator. `allocate.py` keeps only eligible scopes, client ads of the campaign, confirmed outcomes and confirmed limit passes, ranks by the objective (cost per outcome, net value per dollar, confirmed outcomes) and fills up to scope cap, signed ad limit and remaining budget in whole dollars. `comparisons.py` analyzes completed A/B tests visible at the cutoff (pooling each arm) and proposes one test when asked, computing cost against budget left after rollout. `creative.py` cites the video segment with the most CTA clicks per 100 playbacks.

Comparisons: completed tests are reported only for the element they varied; proposed tests state arms, varied, held fixed and a decision rule; cost/fit fields appear only when the request gives prices.

Evaluator: `code/evaluation/main.py` is written from the output contract and the dataset only (it does not import the agent). It recomputes metrics from raw rows, checks eligibility, caps, budget reconciliation, evidence visibility, comparison validity, and prints a worked-sample match rate.

Nondeterminism: none in this build; two runs give identical output. No model is called in this build.

Known limits: rationale, creative and test text are templated; request intent (whether a test/creative is wanted) uses regular expressions tuned on the 37 samples; image/video pixels are not inspected. These are the candidates for a measured model layer.

Known limit (budget left unallocated): `agent/allocate.py` treats a unit whose in-force limit row starts with "Cross-check this unit" as not cleared to book (a prefix rule, not a read of the artwork). In the official data this prefix appears on 12 limit rows, none in the 37 samples, always on the sibling of the signed unit. In the six cases that leave budget open (case_103 $22, case_188 $32, case_236 $25, case_513 $135, case_614 $19, case_625 $27; $260 in total) the flagged ad does fail its sign-off on its own data: a Learn More CTA where Request a demo or Book Now is required (103, 625), an eight-image gallery where exactly one image is required (188), no video where a video is required (236), the single Da Hong Pao oolong card where both matcha drinks are required (513; the matcha card belongs to ad_101, which fails its 8% limit), and an animated card where the live postal booth is required (614). The rule was not checked ad by ad in the other six cases carrying the prefix, and it would wrongly reject a flagged ad whose artwork does meet the conditions. A later test with a genuinely conforming flagged unit is recommended.

## Claude agent layer (build 4)
Hybrid design: deterministic tools and code decide, a Claude agent explains and proposes.
- Code decides (never the model): allocations, every metric, secondary-limit checks, eligibility, caps, comparisons, evidence refs, the as_of cutoff.
- The model (`agent/claude_layer.py`, prompt in `prompts/system.md`) gets FACTS built from that result plus the campaign brief and a tool loop (max 6 turns): `get_ad_details`, `get_video_segments` (as_of-guarded), `view_media` (image, or an ffmpeg frame of the video at `t_ms`, scaled to 768 px, path confined to `dataset/media`, max 3 views) and `submit_result`. It writes the `rationale`, and the creative recommendation when the question asks for one (video moment, on-screen text, copy line), and reports its reading of the request intent.
- Validation in code: dollar amounts and every `ad_/scope_/delivery_/...` id in the text must appear in FACTS; the creative `source_id` must be in `allowed_source_ids` (cited segment or ad ids are added to `evidence_refs_json` with a code-written detail). One rejection gets an `is_error` tool result so the model can correct itself; a second failure, an API error or a missing key keeps the templated rationale. Allocations and metrics are asserted untouched by a unit test.
- Creative approvals: clearance dates in visible `ad_limits` reasons are parsed in code and compared with the decision deadline (`creative_clearance_checked_in_code`); the prompt tells the model to propose only approved changes.
- Intent cross-check: the model's reading (creative / new test / completed analysis) is stored in each trace beside the regex reading; disagreements are visible but the regex still decides what is produced.
- API: stdlib `urllib` client (`agent/llm.py`), no SDK to install. Key from `ORCHESTRATE_API_KEY`, falling back to `ANTHROPIC_API_KEY`; never logged or cached. Default model `claude-sonnet-5-5` (or `claude-haiku-5-5`), `--effort medium`. Opus is never used (coordinator only). Any model run needs `--approved-by-emir`, set only after Emir approved the run and a cost estimate; without `--model` nothing is called.

Reproduce (one command, regenerates `output.csv`, both reports and traces; add `--model claude-sonnet-5-5 --approved-by-emir` for the Claude layer, needs approval, the key and network):
`python3 code/reproduce.py --model claude-sonnet-5-5 --approved-by-emir --effort medium`
Without `--model` the run is deterministic and makes 0 model calls. To reproduce the submitted CSV exactly (offline annotations merged: 268 Claude Haiku 5.5 records and 232 Claude Sonnet 5.5 records, written in Claude Code subscription sessions; records are case texts, not API calls, and their token use is unknown, not measured): `python3 code/reproduce.py --annotations code/annotations/annotations.jsonl`.
Reports: `evaluation/evaluation.md` (one verdict per case, with reason and relevant steps) and `evaluation/usage_report.md` (real per-call counters from `usage_ledger.jsonl`, prices checked against the pricing page). Transcript bundle: `python3 code/export_transcript.py`.

Status of the submitted CSV: the API credit ran out, so `output.csv` was generated by the deterministic path (`python3 code/reproduce.py --annotations code/annotations/annotations.jsonl`, 0 model calls, one consistent run). The Claude layer was measured live on the 37 samples (ledgers and outputs in `code/evaluation/evidence/`, summarized in `evaluation/usage_report.md`); it was not used for the submitted rows.

Nondeterminism and cost: model text varies between runs; allocations and metrics do not. The per-case cache `code/.llm_cache/` is for resuming and is excluded from the submission; `reproduce.py` always runs with `--no-cache`.

## One-command submission build
`python3 code/make_submission.py --out /tmp/submission [--annotations annotations-500.jsonl]` builds output.csv, code.zip, chat_transcript.zip and MANIFEST.md (sha256, secret scan, zip-structure checks, clean-folder reproduce). Builds fail rather than leave a partial folder; nothing is uploaded.

# Labeling protocol (next step, not done yet)

Goal: measure which reader of request intent (regex, Haiku, Sonnet) is right, on cases the 37 samples do not cover.

1. Sample with a fixed seed: about 100 cases where the readers disagreed (`code/intent_disagreements.json` from a `--intent model` run) and about 100 where they agreed.
2. Label independently: the labeler sees only the question text, never a reader's output, and is not one of the readers under test. Labels: wants_creative, wants_new_test, analysis of a completed test.
3. Calibrate: the project owner labels a random 40 by hand; report the labeler's agreement with those 40. If it is low, the labels are not a reference.
4. Measure accuracy per reader and per stratum; the strata are oversampled on purpose, so also report a weighted estimate (disagreement stratum weight by its share of the 500).
5. Decide: the more accurate reader decides; the model reader may win only where it is confident. Ambiguous cases take the cheaper error: add the field.
6. Publish only the protocol, the seed and aggregate numbers, not per-case labels.

Until this is done, the model reader is unmeasured and the regex path remains the default.

# Edge-case audit

Independent of agent code; reads dataset + output.csv. Rows listed below passed the evaluator but deserve a human look. Counts:

- >= cases: 10
- cases with evidence dated after as_of (ignored): 64
- confirmed zero outcomes (numeric 0): 10
- metric rows: 1107
- net_value with incentive cases: 10
- primary confirmed: 1066
- primary pending: 31
- primary unavailable: 10
- secondary confirmed: 1095
- secondary pending: 12
- shared caps with dated values checked: 18
- shared-cap cases: 18

## budget left although a passing pair has cap headroom (check min outcomes, shared cap, block, alternatives) (6)

- case_103 left $22; ad_54@scope_1115 headroom $22
- case_188 left $32; ad_33@scope_1156 headroom $32
- case_236 left $25; ad_12@scope_1179 headroom $25
- case_513 left $135; ad_102@scope_1323 headroom $135
- case_614 left $19; ad_23@scope_1373 headroom $19
- case_625 left $27; ad_75@scope_1375 headroom $27


## Rules the 37 worked samples do not exercise (cannot be confirmed against an answer key)

- Primary status `pending` / `unavailable` (31 / 10 metric rows in the 500): the worked samples only show `confirmed` primary values; whether the grader expects `pending` when the outcome count is unreported, and `unavailable` with a null value when confirmed outcomes are 0 for cost per outcome, is inferred from the output contract.
- No row uses `partial_window` or `projected`: in the data each delivery has one measurement window, so partial windows were not found; net_value cases that project outcomes from a reservation price report a confirmed net value, not `projected`.
- Multiple reports for one delivery/event are treated as corrections: the latest report visible at as_of replaces earlier ones (167 outcome and 76 secondary groups; counts both fall and rise, so they are not cumulative increments).
- Shared caps and dated limits are read from question text (18 cases): the latest value dated on or before as_of is used.

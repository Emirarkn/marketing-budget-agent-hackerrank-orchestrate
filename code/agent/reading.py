"""Model reading of the free-text question and of signed limit text, with code validation. Nothing here runs by itself:
`main.py --intent model --model <haiku|sonnet> --approved` is the only caller, and it spends API credit.

The model only READS (fills the fields below). Code decides: every extracted value must be found in the source text
(numbers as numerals, ad ids, dates, quoted draft question) and every ad id must be named in the text, otherwise the
reading is rejected and retried once; a second failure is recorded and the regex reading is used VISIBLY
(source = "regex_fallback", counted in run_summary.json)."""
import json
import re

from . import parse_request as P

FIELDS = {
    "wants_creative": "true if the question asks for a creative recommendation (video moment, on-screen text, copy, image)",
    "wants_new_test": "true if the question asks to propose, draft or design a new test or experiment",
    "test_related": "true if the question mentions tests, trials, arms or results at all",
    "contributions": "list of {ad_id, usd}: dollar value per qualifying unit the question states for an ad",
    "min_outcomes": "integer: confirmed outcomes required before funding, 0 if none stated",
    "alternatives": "true if the question asks for full-budget alternatives or says use at most one",
    "shared_cap": "null, or {ad_ids:[a,b], caps:[{date:YYYY-MM-DD, usd}]} for a shared cap covering exactly two ads",
    "zero_count_ad": "ad id of a follow-up creative test conditioned on a settled count of zero, else null",
    "draft_question": "the draft creative question quoted in the text, verbatim, else null",
    "per_arm_usd": "media dollars per test arm if stated, else null",
    "setup_fee_usd": "one-time setup or production fee if stated, else null",
}
SYSTEM = ("You read one marketing budget question and return its structured asks through the submit_reading tool. "
          "Copy numbers, ad ids, dates and quoted text exactly as written; never infer a value that is not in the text. "
          "If a field does not apply, use false, 0, null or an empty list. Do not decide allocations.")
TOOL = {"name": "submit_reading", "description": "Submit the structured reading of the question.",
        "input_schema": {"type": "object", "properties": {k: {"description": v} for k, v in FIELDS.items()},
                         "required": list(FIELDS)}}


def _nums(text):
    return {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _norm(s):
    return re.sub(r"[‘’“”]", "'", s or "")


def validate(r, q):
    """Errors for a reading against its question text; empty list = accepted."""
    errs = []
    if not isinstance(r, dict):
        return ["reading is not an object"]
    for k in FIELDS:
        if k not in r:
            errs.append("missing field %s" % k)
    if errs:
        return errs
    for k in ("wants_creative", "wants_new_test", "test_related", "alternatives"):
        if not isinstance(r[k], bool):
            errs.append("%s must be a boolean" % k)
    ids_in_q, nums_in_q = set(re.findall(r"\bad_\d+\b", q)), _nums(q)
    for c in r["contributions"] or []:
        if c.get("ad_id") not in ids_in_q:
            errs.append("contribution ad %r is not named in the question" % c.get("ad_id"))
        if not isinstance(c.get("usd"), (int, float)) or float(c["usd"]) not in nums_in_q:
            errs.append("contribution amount %r is not in the question" % c.get("usd"))
    mo = r["min_outcomes"]
    if mo and float(mo) not in nums_in_q:
        errs.append("min_outcomes %r is not in the question" % mo)
    for k in ("per_arm_usd", "setup_fee_usd"):
        if r[k] not in (None, 0) and float(r[k]) not in nums_in_q:
            errs.append("%s %r is not in the question" % (k, r[k]))
    sc = r["shared_cap"]
    if sc:
        if len(sc.get("ad_ids", [])) != 2 or not set(sc["ad_ids"]) <= ids_in_q:
            errs.append("shared_cap must name exactly two ads that appear in the question")
        for c in sc.get("caps", []):
            if c.get("date") not in q or float(c.get("usd", -1)) not in nums_in_q:
                errs.append("shared_cap entry %r is not in the question" % c)
    if r["zero_count_ad"] and r["zero_count_ad"] not in ids_in_q:
        errs.append("zero_count_ad %r is not named in the question" % r["zero_count_ad"])
    if r["draft_question"] and _norm(r["draft_question"]) not in _norm(q):
        errs.append("draft_question is not a verbatim quote of the question")
    return errs


def read_question(client, req, retries=1):
    """One model call (two with a retry). Returns (reading, source, errors). Never raises on a bad reading."""
    q, errs = req["question"], []
    msgs = [{"role": "user", "content": q}]
    for _ in range(retries + 1):
        resp, _rec = client.call(req["case_id"], SYSTEM, msgs, [dict(TOOL)])
        block = next((b for b in resp.get("content", []) if b.get("type") == "tool_use" and b.get("name") == "submit_reading"), None)
        r = block["input"] if block else None
        errs = ["no submit_reading call"] if r is None else validate(r, q)
        if not errs:
            return r, "model", []
        msgs = msgs + [{"role": "assistant", "content": resp.get("content", [])},
                       {"role": "user", "content": [{"type": "tool_result", "tool_use_id": block["id"] if block else "x",
                                                     "content": "Rejected: " + "; ".join(errs), "is_error": True}]}]
    return P.regex_reading(q, req["as_of"]), "regex_fallback", errs


def register(req, reading):
    P.READINGS[req["question"]] = reading


def disagreements(model_r, regex_r):
    """Field-by-field differences between two readings (for the review and labeling step); no decision is taken here."""
    keys = ("wants_creative", "wants_new_test", "test_related", "min_outcomes", "alternatives", "zero_count_ad", "draft_question",
            "per_arm_usd", "setup_fee_usd")
    d = {k: (model_r[k], regex_r[k]) for k in keys if (model_r[k] or None) != (regex_r[k] or None)}
    if sorted((c["ad_id"], c["usd"]) for c in model_r["contributions"]) != sorted((c["ad_id"], c["usd"]) for c in regex_r["contributions"]):
        d["contributions"] = (model_r["contributions"], regex_r["contributions"])
    return d

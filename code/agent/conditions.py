"""Signed-limit text -> checkable conditions, compared by CODE with the ad's own data (replaces the "Cross-check this unit"
prefix rule when a reading is registered). The model only translates the text; it never says whether the ad passes."""
FIELDS = {"required_cta": "exact CTA label the sign-off requires, else null",
          "media_required": "one of 'none' (caption only, no image or video), 'image', 'video', or null if not stated",
          "other_conditions": "list of other requirements the data cannot check (image count, animation, caption wording)"}
TOOL = {"name": "submit_conditions", "description": "Submit the conditions stated by a signed limit text.",
        "input_schema": {"type": "object", "properties": {k: {"description": v} for k, v in FIELDS.items()}, "required": list(FIELDS)}}
READINGS = {}  # limit reason text -> conditions


def media_kind(media_path):
    p = (media_path or "").strip().lower()
    if not p:
        return "none"
    return "video" if p.endswith((".mp4", ".mov", ".webm", ".m4v")) else "image"


def check(cond, ad):
    """'pass' | 'fail' | 'unverifiable'. Anything the data cannot check makes the unit unverifiable (kept uncleared)."""
    if cond.get("required_cta") and (ad.get("cta") or "").strip().lower() != cond["required_cta"].strip().lower():
        return "fail"
    mk = cond.get("media_required")
    if mk in ("none", "image", "video") and media_kind(ad.get("media_path")) != mk:
        return "fail"
    return "unverifiable" if cond.get("other_conditions") else "pass"


def cleared(reason, ad):
    """True/False when a reading is registered for this reason text, None when there is none (caller uses the prefix rule)."""
    c = READINGS.get(reason)
    return None if c is None else check(c, ad) == "pass"


SYSTEM = ("You translate the text of one signed ad limit into checkable conditions through the submit_conditions tool. "
          "Copy the required CTA exactly as written. Put anything about image counts, animation, captions or wording in other_conditions. "
          "Never say whether an ad passes.")


def validate(c, reason):
    errs = []
    if not isinstance(c, dict) or not all(k in c for k in FIELDS):
        return ["missing fields"]
    if c["required_cta"] and c["required_cta"] not in reason:
        errs.append("required_cta %r is not a verbatim quote of the limit text" % c["required_cta"])
    if c["media_required"] not in (None, "none", "image", "video"):
        errs.append("media_required must be none, image, video or null")
    if not isinstance(c["other_conditions"], list):
        errs.append("other_conditions must be a list")
    return errs


def read_reason(client, case_id, reason, retries=1):
    """Returns (conditions|None, errors). None = no valid reading: the prefix rule then applies, visibly."""
    msgs, errs = [{"role": "user", "content": reason}], []
    for _ in range(retries + 1):
        resp, _rec = client.call(case_id, SYSTEM, msgs, [dict(TOOL)])
        block = next((b for b in resp.get("content", []) if b.get("type") == "tool_use" and b.get("name") == "submit_conditions"), None)
        c = block["input"] if block else None
        errs = ["no submit_conditions call"] if c is None else validate(c, reason)
        if not errs:
            return c, []
        msgs = msgs + [{"role": "assistant", "content": resp.get("content", [])},
                       {"role": "user", "content": [{"type": "tool_result", "tool_use_id": block["id"] if block else "x",
                                                     "content": "Rejected: " + "; ".join(errs), "is_error": True}]}]
    return None, errs

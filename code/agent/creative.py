"""Creative recommendations grounded in video-segment engagement or ad copy."""


def ms_to_ts(ms):
    s = ms / 1000.0
    m = int(s // 60)
    sec = s - 60 * m
    return ("%02d:%04.1f" % (m, sec)).replace(".0", "") if abs(sec - round(sec)) > 1e-9 else "%02d:%02d" % (m, int(round(sec)))


def best_segment(segments):
    """Segment with the highest CTA clicks per 100 playbacks at start (needs a later-than-opening start)."""
    best = None
    for s in segments:
        if s["playbacks_at_start"] <= 0 or s["cta_clicks"] is None:
            continue
        rate = 100.0 * s["cta_clicks"] / s["playbacks_at_start"]
        if best is None or rate > best[0]:
            best = (rate, s)
    return best


def recommend(ad, segments_by_delivery, deliveries_for_ad):
    """Return (recommendation dict or None, supporting segment list)."""
    segs = [s for d in deliveries_for_ad for s in segments_by_delivery.get(d["delivery_id"], [])]
    if segs:
        # opening = earliest-starting segment of the same delivery
        first_by_del = {}
        for s in segs:
            if s["delivery_id"] not in first_by_del or s["segment_start_ms"] < first_by_del[s["delivery_id"]]["segment_start_ms"]:
                first_by_del[s["delivery_id"]] = s
        later = [s for s in segs if s is not first_by_del[s["delivery_id"]]]
        b = best_segment(later)
        if b:
            rate, s = b
            op = first_by_del[s["delivery_id"]]
            op_rate = 100.0 * op["cta_clicks"] / op["playbacks_at_start"] if op["playbacks_at_start"] else 0
            return ({
                "ad_variant_id": ad["ad_id"], "element": "video opening",
                "reference": "%s–%s" % (ms_to_ts(s["segment_start_ms"]), ms_to_ts(s["segment_end_ms"])),
                "proposed_change": "Test an opening that starts at the %s mark, where viewers clicked the CTA most." % ms_to_ts(s["segment_start_ms"]),
                "reason": "That segment drew %d CTA clicks from %d playbacks (%.2f per 100), versus %.2f per 100 in the current opening."
                          % (s["cta_clicks"], s["playbacks_at_start"], rate, op_rate),
                "source_id": s["segment_report_id"]}, [s, op])
    copy = (ad.get("ad_copy") or "").strip()
    if copy:
        first = copy.split("\n")[0].split(". ")[0].strip()
        return ({"ad_variant_id": ad["ad_id"], "element": "primary copy", "reference": first,
                 "proposed_change": "Test a variant that rewrites this line to name the concrete action or check the viewer must complete; keep the CTA and offer.",
                 "reason": "In %s the CTA is \u201c%s\u201d and this line is the first thing viewers read; no completed comparison in the evidence isolates it, so the test starts here." % (ad["ad_id"], ad.get("cta") or "none"),
                 "source_id": ad["ad_id"]}, [])
    return None, []

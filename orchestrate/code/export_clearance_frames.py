#!/usr/bin/env python3
"""Export the frames a vision session needs to judge "apply the limit to the footage that actually played" cases.
python3 code/export_clearance_frames.py --out /mnt/project-files/orchestrate/clearance [--only case_71,...]
Per case: CASE.md (in-force sign-off text per ad, played windows, caption, CTA) and one frame per played segment (middle of the window).
The verdicts go into code/clearances/visual_clearances.jsonl (see agent/clearances.py). No API call, ffmpeg only."""
import argparse, csv, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent.tools import Tools, read_requests, DATASET


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only")
    a = ap.parse_args()
    reqs = read_requests(os.path.join(DATASET, "marketing_requests.csv"))
    t = Tools()
    done = []
    for r in reqs:
        if a.only and r["case_id"] not in a.only.split(","):
            continue
        t.begin_case(r["case_id"], r["as_of"])
        scopes = [s for s in t.get_scopes(r["case_id"]) if s["eligible"] == 1]
        limits = t.get_ad_limits([s["scope_id"] for s in scopes])
        eff = {}
        for l in limits:
            k = (l["scope_id"], l["ad_id"])
            if k not in eff or (l["effective_on"], l["reported_on"], l["limit_id"]) > (eff[k]["effective_on"], eff[k]["reported_on"], eff[k]["limit_id"]):
                eff[k] = l
        if not any("footage that actually played" in (l["reason"] or "") for l in eff.values()):
            continue
        d = os.path.join(a.out, r["case_id"])
        os.makedirs(d, exist_ok=True)
        md = ["# %s (as_of %s)" % (r["case_id"], r["as_of"]), "", "Question: " + r["question"], ""]
        for (sid, ad), l in sorted(eff.items()):
            ad_row = t.get_ad(ad)
            dels = [x for s in scopes if s["scope_id"] == sid for x in t.get_deliveries([sid]) if x["ad_id"] == ad]
            segs = t.get_video_segments([x["delivery_id"] for x in dels])
            md += ["## %s in %s" % (ad, sid), "- CTA: %s | caption: %s | media: %s" % (ad_row["cta"], ad_row["ad_copy"], ad_row["media_path"]),
                   "- In-force sign-off (%s, effective %s): %s" % (l["limit_id"], l["effective_on"], l["reason"])]
            for sg in segs:
                mid = (sg["segment_start_ms"] + sg["segment_end_ms"]) / 2000.0
                fn = "%s_%s_%.1fs.jpg" % (ad, sg["segment_report_id"], mid)
                if ad_row["media_path"].endswith(".mp4"):
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % mid, "-i", os.path.join(DATASET, ad_row["media_path"]),
                                    "-frames:v", "1", "-vf", "scale=360:-1", os.path.join(d, fn)], check=False)
                md.append("- played %d-%d ms (%s): frame %s" % (sg["segment_start_ms"], sg["segment_end_ms"], sg["segment_report_id"], fn))
            md.append("")
        open(os.path.join(d, "CASE.md"), "w", encoding="utf-8").write("\n".join(md))
        done.append(r["case_id"])
    print("exported", len(done), "cases:", ",".join(done))


if __name__ == "__main__":
    main()

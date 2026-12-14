#!/usr/bin/env python3
"""Write one evidence pack per case for offline annotation (no API call).
python3 code/export_packs.py [--cases scored|sample] [--out annotations/packs]"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent.tools import Tools, read_requests, DATASET
from agent.plan import build_row
from agent.packs import build_pack, INSTRUCTIONS, SCHEMA

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="scored", choices=["sample", "scored"])
    ap.add_argument("--only")
    ap.add_argument("--out", default=os.path.join(ROOT, "annotations", "packs"))
    a = ap.parse_args()
    reqs = read_requests(os.path.join(DATASET, "sample_marketing_requests.csv" if a.cases == "sample" else "marketing_requests.csv"))
    if a.only:
        reqs = [r for r in reqs if r["case_id"] in a.only.split(",")]
    os.makedirs(a.out, exist_ok=True)
    t = Tools()
    index = []
    for r in reqs:
        ctx = {}
        row = build_row(t, r, ctx)
        t.begin_case(r["case_id"], r["as_of"])  # fresh trace; as_of guard stays on
        pack, _ = build_pack(t, row, ctx, t.get_brief(r["campaign_id"]))
        path = os.path.join(a.out, r["case_id"] + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(pack, f, ensure_ascii=False, indent=1)
        index.append({"case_id": r["case_id"], "bytes": os.path.getsize(path), "creative_expected": pack["facts"]["creative_recommendation_expected"]})
    with open(os.path.join(a.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(os.path.dirname(a.out.rstrip("/")), "README.md"), "w", encoding="utf-8") as f:
        f.write("# Offline annotations\n\nOne pack per case in `packs/`. Write one JSON object per line to an annotations `.jsonl` file:\n\n```\n%s\n```\n\n%s\n\nMerge: `python3 code/main.py --annotations annotations/annotations.jsonl` (same validation as the API layer; invalid records fall back to the template and are logged).\n" % (json.dumps(SCHEMA, indent=1), INSTRUCTIONS))
    print("wrote %d packs to %s (total %d KB)" % (len(index), a.out, sum(i["bytes"] for i in index) // 1024))


if __name__ == "__main__":
    main()

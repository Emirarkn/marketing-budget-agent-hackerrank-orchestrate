#!/usr/bin/env python3
"""One command: regenerate output.csv, run the independent evaluator, write both reports.
python3 code/reproduce.py [--model claude-sonnet-5-5 --approved] [--effort medium]   (no --model = deterministic only, 0 calls)
Requires the dataset at ./dataset (or ORCH_DATASET). With --model, ORCHESTRATE_API_KEY (or ANTHROPIC_API_KEY) must be set."""
import os, subprocess, sys

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, ".."))
DS = os.environ.get("ORCH_DATASET") or os.path.join(R, "dataset")
extra = sys.argv[1:]
py = sys.executable
steps = [[py, os.path.join(H, "main.py"), "--out", os.path.join(R, "output.csv"), "--traces", os.path.join(H, "traces"), "--no-cache"] + extra,
         [py, os.path.join(H, "evaluation", "main.py"), "--pred", os.path.join(R, "output.csv"), "--requests", os.path.join(DS, "marketing_requests.csv"),
          "--traces", os.path.join(H, "traces"), "--report", os.path.join(H, "evaluation", "evaluation.md")],
         [py, os.path.join(H, "evaluation", "usage_report.py")],
         [py, os.path.join(H, "evaluation", "edge_audit.py"), "--pred", os.path.join(R, "output.csv"), "--requests", os.path.join(DS, "marketing_requests.csv"),
          "--out", os.path.join(H, "evaluation", "edge_audit.md")]]
for s in steps:
    print("$", " ".join(os.path.relpath(x, R) if os.path.isabs(x) else x for x in s))
    r = subprocess.run(s)
    if r.returncode:
        sys.exit(r.returncode)

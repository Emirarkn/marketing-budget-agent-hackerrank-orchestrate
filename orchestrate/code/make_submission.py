#!/usr/bin/env python3
"""Build all three upload files with one command, into a fresh folder.

  python3 code/make_submission.py --out /tmp/submission [--annotations annotations-500.jsonl]
                                  [--log log.txt] [--agent-trace agent-trace] [--dataset dataset]

Without --annotations: deterministic model-off run (0 model calls).
With --annotations: the same run, rationale/creative text merged from the offline annotations file
(validated by the same code checks as the API layer; no API call).

Output folder: output.csv, code.zip, chat_transcript.zip, MANIFEST.md. Nothing is uploaded or sent anywhere.
Steps: clean-stage reproduce -> evaluator -> output.csv format checks -> code.zip -> chat_transcript.zip
-> secret scan -> zip-structure checks (SUBMISSION.md) -> clean-folder reproduce from the extracted code.zip
-> sha256 MANIFEST. Any failed check stops the build and nothing half-built is left in --out.
"""
import argparse, csv, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
KEYRE = re.compile(rb"sk-ant-[A-Za-z0-9_\-]{10,}|ORCHESTRATE_API_KEY\s*=\s*[A-Za-z0-9]{8,}")
SKIP_DIRS = {"__pycache__", ".llm_cache", ".git"}
SKIP_FILES = {".env", "usage_ledger.jsonl"}
FIXED = (2026, 12, 12, 0, 0, 0)
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" - " + detail if detail else ""))
    if not ok:
        raise SystemExit("build stopped: check failed: " + name)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def copy_code(dst):
    def ignore(d, names):
        return [n for n in names if n in SKIP_DIRS or n in SKIP_FILES or n.endswith(".pyc")]
    shutil.copytree(HERE, dst, ignore=ignore)
    for stale in ("traces", "run_summary.json"):
        p = os.path.join(dst, stale)
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)


def run(cmd, cwd, env):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(r.stdout[-2000:] + r.stderr[-2000:])
    return r


def clean_env():
    e = {k: v for k, v in os.environ.items() if k not in ("ORCH_DATASET", "ORCHESTRATE_API_KEY", "ANTHROPIC_API_KEY")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def files_of(top):
    out = []
    for d, ds, fs in os.walk(top):
        ds[:] = sorted(x for x in ds if x not in SKIP_DIRS)
        for f in sorted(fs):
            if f in SKIP_FILES or f.endswith(".pyc"):
                continue
            out.append(os.path.join(d, f))
    return out


def write_zip(path, entries):
    """entries: list of (arcname, filepath). Fixed timestamps, sorted -> repeatable bytes."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, p in sorted(entries):
            zi = zipfile.ZipInfo(arc, FIXED)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with open(p, "rb") as f:
                z.writestr(zi, f.read())


def scan_bytes(label, data, secrets):
    if KEYRE.search(data) or any(s and s in data for s in secrets):
        raise SystemExit("build stopped: possible API key/secret in " + label)


def scan_zip(path, secrets, depth=0):
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            data = z.read(n)
            scan_bytes("%s:%s" % (os.path.basename(path), n), data, secrets)
            if n.endswith(".zip") and depth < 2:
                tmp = io.BytesIO(data)
                with zipfile.ZipFile(tmp) as inner:
                    for m in inner.namelist():
                        scan_bytes("%s:%s:%s" % (os.path.basename(path), n, m), inner.read(m), secrets)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--annotations")
    ap.add_argument("--log", default=None)
    ap.add_argument("--agent-trace", default=os.path.join(ROOT, "agent-trace"))
    ap.add_argument("--dataset", default=os.path.join(ROOT, "dataset"))
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    if os.path.exists(out) and os.listdir(out):
        sys.exit("--out must be a new or empty folder (fresh build): " + out)
    log = a.log or ("/mnt/project-files/orchestrate/ops/log.txt" if os.path.exists("/mnt/project-files/orchestrate/ops/log.txt") else os.path.join(ROOT, "log.txt"))
    for p, what in ((a.dataset, "dataset"), (log, "log.txt"), (a.agent_trace, "agent-trace folder")):
        if not os.path.exists(p):
            sys.exit("missing %s: %s" % (what, p))
    secrets = [os.environ.get(n, "").encode() for n in ("ORCHESTRATE_API_KEY", "ANTHROPIC_API_KEY")]
    env = clean_env()
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="submission-build-")
    try:
        mode = "annotations" if a.annotations else "deterministic (model-off)"
        print("mode:", mode, "| log:", log)
        # 1. clean stage + reproduce
        stage = os.path.join(work, "stage")
        os.makedirs(stage)
        copy_code(os.path.join(stage, "code"))
        shutil.copytree(a.dataset, os.path.join(stage, "dataset"))
        extra = []
        if a.annotations:
            os.makedirs(os.path.join(stage, "code", "annotations"), exist_ok=True)
            shutil.copy(a.annotations, os.path.join(stage, "code", "annotations", "annotations.jsonl"))
            extra = ["--annotations", "code/annotations/annotations.jsonl"]
        r = run([sys.executable, "code/reproduce.py"] + extra, stage, env)
        check("reproduce in clean stage", r.returncode == 0, "exit %d" % r.returncode)
        m = re.search(r"Summary: (\d+) of (\d+) cases PASS; (\d+) cases FAIL\. Rows: (\d+)\. Global failures: (\d+)", r.stdout)
        check("evaluator 500/500 PASS, 0 global failures", m and m.group(1) == "500" and m.group(3) == "0" and m.group(5) == "0", m.group(0) if m else "no summary line")
        summ = json.load(open(os.path.join(stage, "code", "run_summary.json")))
        calls = summ.get("model_calls", summ.get("calls", 0))
        check("no model/API calls in this run", not calls and not summ.get("ledger"), "model_calls=%s ledger=%s" % (calls, summ.get("ledger")))
        if a.annotations:
            an = summ.get("annotations") or {}
            check("annotations merged", an.get("used", 0) > 0, "used=%s rejected=%s missing=%s" % (an.get("used"), an.get("rejected"), an.get("missing")))
        # 2. output.csv format
        outcsv = os.path.join(stage, "output.csv")
        raw = open(outcsv, "rb").read()
        check("output.csv UTF-8, LF only", b"\r" not in raw and raw.decode("utf-8") is not None)
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
        reqs = list(csv.DictReader(open(os.path.join(stage, "dataset", "marketing_requests.csv"), encoding="utf-8")))
        check("500 records, case_ids match scored requests in order", [x["case_id"] for x in rows] == [x["case_id"] for x in reqs] and len(rows) == 500, "%d rows" % len(rows))
        hdr = raw.decode().split("\n", 1)[0]
        tmpl = open(os.path.join(stage, "dataset", "output.csv"), encoding="utf-8").read().split("\n", 1)[0]
        check("header equals the kickoff template dataset/output.csv", hdr == tmpl, hdr[:60] + "...")
        for r_ in rows:
            for k, v in r_.items():
                if k.endswith("_json") and v:
                    assert isinstance(json.loads(v), list), (r_["case_id"], k)
        check("every _json cell parses as an array", True)
        # 3. code.zip (solution files directly at the archive root)
        code_dir = os.path.join(stage, "code")
        entries = [(os.path.relpath(p, code_dir), p) for p in files_of(code_dir)]
        names = {e[0] for e in entries}
        need = ["README.md", "main.py", "requirements.txt", "reproduce.py", "evaluation/evaluation.md", "evaluation/usage_report.md", "evaluation/main.py", "prompts/system.md"]
        check("code.zip has README, entry point, deps, prompts, both reports", all(n in names for n in need), ",".join(n for n in need if n not in names) or "ok")
        check("code.zip has 500 scored traces", sum(1 for n in names if re.fullmatch(r"traces/case_\d+\.json", n)) == 500)
        check("code.zip contains no nested archive", not any(n.endswith((".zip", ".tar", ".gz")) for n in names))
        codezip = os.path.join(out, "code.zip")
        write_zip(codezip, entries)
        # 4. chat_transcript.zip
        at = os.path.abspath(a.agent_trace)
        at_entries = [("agent-trace/" + os.path.relpath(p, at), p) for p in files_of(at)]
        check("agent-trace folder not empty", bool(at_entries), "%d files" % len(at_entries))
        inner = os.path.join(work, "agent-trace.zip")
        write_zip(inner, at_entries)
        chat = os.path.join(out, "chat_transcript.zip")
        write_zip(chat, [("log.txt", log), ("agent-trace.zip", inner)])
        shutil.copy(outcsv, os.path.join(out, "output.csv"))
        # 5. secret scan over every final file (and inside zips)
        scan_bytes("output.csv", raw, secrets)
        scan_zip(codezip, secrets)
        scan_zip(chat, secrets)
        check("secret scan (key patterns + env key values) over output.csv, code.zip, chat_transcript.zip", True)
        # 6. structure
        with zipfile.ZipFile(chat) as z:
            check("chat_transcript.zip root = log.txt + agent-trace.zip, nothing else", sorted(z.namelist()) == ["agent-trace.zip", "log.txt"], str(z.namelist()))
            check("chat_transcript.zip integrity", z.testzip() is None)
            with zipfile.ZipFile(io.BytesIO(z.read("agent-trace.zip"))) as iz:
                check("agent-trace.zip opens, entries under agent-trace/", iz.testzip() is None and all(n.startswith("agent-trace/") for n in iz.namelist()), "%d entries" % len(iz.namelist()))
                placeholder = any(n.endswith("EXPORT-MISSING.md") for n in iz.namelist())
        with zipfile.ZipFile(codezip) as z:
            check("code.zip integrity", z.testzip() is None)
        # 7. clean-folder reproduce from the extracted code.zip
        chk = os.path.join(work, "check")
        os.makedirs(chk)
        with zipfile.ZipFile(codezip) as z:
            z.extractall(os.path.join(chk, "code"))
        shutil.copytree(a.dataset, os.path.join(chk, "dataset"))
        r = run([sys.executable, "code/main.py", "--out", "again.csv", "--traces", "again-traces", "--no-cache"] + extra, chk, env)
        check("extracted code.zip runs its documented command", r.returncode == 0, "exit %d" % r.returncode)
        check("clean-folder rerun reproduces output.csv byte-for-byte", sha(os.path.join(chk, "again.csv")) == sha(outcsv))
        # 8. manifest
        files = ["output.csv", "code.zip", "chat_transcript.zip"]
        lines = ["# MANIFEST", "", "Mode: " + mode, "Model/API calls in this run: 0 (annotations, if any, were written offline in Claude Code subscription sessions)", ""]
        if a.annotations:
            lines.append("Annotations file sha256: %s (%s)" % (sha(a.annotations), os.path.basename(a.annotations)))
            lines.append("")
        lines += ["| file | bytes | sha256 |", "|---|---|---|"]
        for f in files:
            p = os.path.join(out, f)
            lines.append("| %s | %d | %s |" % (f, os.path.getsize(p), sha(p)))
        lines += ["", "log.txt source: %s (sha256 %s)" % (log, sha(log)), "", "## Checks (all passed, otherwise the build stops)"]
        lines += ["- %s%s" % (n, (": " + d) if d else "") for n, ok, d in checks]
        if a.annotations and (summ.get("annotations") or {}).get("missing", 0):
            lines += ["", "**WARNING: %d of 500 cases have no annotation and use the templated text. Rebuild with the complete annotations file before final submission.**" % summ["annotations"]["missing"]]
        if placeholder:
            lines += ["", "**WARNING: agent-trace.zip contains only the EXPORT-MISSING.md placeholder for the hosted coding sessions. Export the real sessions and rebuild before final submission.**"]
        open(os.path.join(out, "MANIFEST.md"), "w").write("\n".join(lines) + "\n")
        print("\nbuilt:", ", ".join(files + ["MANIFEST.md"]), "in", out)
        if placeholder:
            print("WARNING: agent-trace holds the EXPORT-MISSING placeholder only")
    except BaseException:
        shutil.rmtree(out, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()

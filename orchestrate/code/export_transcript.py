#!/usr/bin/env python3
"""Stage chat_transcript.zip = log.txt + agent-trace.zip (from a prepared agent-trace/ directory).
python3 code/export_transcript.py [--log log.txt] [--traces agent-trace] [--out chat_transcript.zip]
Refuses to build if any file contains an API key (the env key value or an sk-ant-... token)."""
import argparse, os, re, sys, zipfile

KEYRE = re.compile(rb"sk-ant-[A-Za-z0-9_\-]{10,}")


def scan(path, secrets):
    data = open(path, "rb").read()
    return bool(KEYRE.search(data)) or any(s and s in data for s in secrets)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default="log.txt")
    ap.add_argument("--traces", default="agent-trace")
    ap.add_argument("--out", default="chat_transcript.zip")
    a = ap.parse_args()
    secrets = [os.environ.get(n, "").encode() for n in ("ORCHESTRATE_API_KEY", "ANTHROPIC_API_KEY")]
    files = [a.log] + [os.path.join(d, f) for d, _, fs in os.walk(a.traces) for f in fs]
    bad = [f for f in files if scan(f, secrets)]
    if bad:
        sys.exit("refusing to export: possible API key in %s" % ", ".join(bad))
    inner = "agent-trace.zip"
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, fs in os.walk(a.traces):
            for f in sorted(fs):
                p = os.path.join(d, f)
                z.write(p, os.path.relpath(p, a.traces))
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(a.log, "log.txt")
        z.write(inner, "agent-trace.zip")
    os.remove(inner)
    print("wrote", a.out, "with log.txt and agent-trace.zip (%d trace files)" % (len(files) - 1))


if __name__ == "__main__":
    main()

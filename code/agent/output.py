import csv, json
from .plan import HEADER

JSON_COLS = HEADER[1:2] + HEADER[3:7]


def to_cell(row):
    r = {}
    for k in HEADER:
        v = row[k]
        r[k] = json.dumps(v, ensure_ascii=False, separators=(",", ":")) if k in JSON_COLS else (str(v) if k != "rationale" and k != "case_id" else v)
    return r


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(to_cell(r))

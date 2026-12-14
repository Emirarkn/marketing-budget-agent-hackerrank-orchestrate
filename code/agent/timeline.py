"""Result-date arithmetic for a proposed test, from the signed slot terms (pure; regex on the signed limit text).

Rule quoted in the signed rows: "Compute the result date by adding full delivery days and then full review days to the start
date. The start date is day zero." Delivery days = ceil(people needed per arm / people assigned per arm per day).
"""
import datetime as dt
import math
import re

MON = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def _date(text, year):
    m = re.search(r"(\d{4})-(\d\d)-(\d\d)", text)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2})\b", text)
    if m:
        return dt.date(year, MON[m.group(1).lower()], int(m.group(2)))
    return None


def deadline(req):
    """The date the request wants a result by ('by December 13', 'by the February 25 readout', 'review is on December 13')."""
    q = req["question"]
    year = int(req["as_of"][:4])
    for pat in (r"(?:by|before)(?: the)? ((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2})",
                r"review is on ((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2})",
                r"by the ((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2})"):
        m = re.search(pat, q)
        if m:
            return _date(m.group(1), year)
    return None


def _review_days(t):
    m = re.search(r"(?:allow|Allow) (\w+)(?: more)? days? after delivery", t)
    if m:
        return WORDS.get(m.group(1).lower()) or (int(m.group(1)) if m.group(1).isdigit() else None)
    return None


def _start(t, year):
    for pat in (r"(?:test slot is|Start|start on|starts?)\s+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2})",
                r"(?:begins|starts) (\d{4}-\d\d-\d\d)"):
        m = re.search(pat, t)
        if m:
            return _date(m.group(1), year)
    return None


def _slots(t):
    """[{name, cost, need, per_day, available}] for texts like 'Standard costs $28 total, needs 24 assigned users per arm, has 30 available per arm in total, and delivers 12 per arm per day.'"""
    out = []
    for m in re.finditer(r"(Standard|Accelerated|[A-Z][a-z]+) costs \$(\d+(?:\.\d+)?) total, needs (\d+)[^.]*? per arm, (?:has|can deliver)(.*?)\.", t):
        rest = m.group(4)
        per_day = re.search(r"(?:delivers?|deliver) (\d+) per arm per day", t[m.start():m.end() + 40]) or re.search(r"(\d+) per arm per day", rest)
        avail = re.search(r"(\d+) (?:approved unique users|available)[^.]*? per arm", rest) or re.search(r"has (\d+)", rest)
        out.append({"name": m.group(1), "cost": float(m.group(2)), "need": int(m.group(3)),
                    "per_day": int(per_day.group(1)) if per_day else None, "available": int(avail.group(1)) if avail else None})
    return out


def _single(t):
    need = re.search(r"(?:takes|must book|needs) (\d+) (?:unique |distinct )?[a-z ]*?(?:people|recipients|users)[^.]*? per arm|Each arm must book (\d+)", t)
    per_day = re.search(r"(?:assign|assigned) (\d+) per arm (?:each|per) day|room to assign (\d+) per arm each day|(\d+) assigned per arm per day", t)
    avail = re.search(r"(\d+) available per arm", t)
    if not need or not per_day:
        return None
    g = lambda m: int(next(x for x in m.groups() if x))
    return {"need": g(need), "per_day": g(per_day), "available": g(avail) if avail else None}


def _signed_text(limits):
    rows = [l for l in limits if "result date by adding" in (l["reason"] or "")]
    if not rows:
        return None
    return max(rows, key=lambda l: (l["effective_on"], l["reported_on"], l["limit_id"]))


def plan(req, limits, budget_left):
    """None when the request or the signed rows carry no timing terms; else a dict of computed fields."""
    dl = deadline(req)
    row = _signed_text(limits)
    if dl is None or row is None:
        return None
    t = row["reason"]
    year = int(req["as_of"][:4])
    start = _start(t, year)
    review = _review_days(t)
    if start is None or review is None:
        return None
    slots = _slots(t)
    singles = [dict(_single(t) or {}, name=None, cost=None)] if not slots and _single(t) else []
    cands = slots or singles
    if not cands:
        return None
    res = []
    for c in cands:
        days = math.ceil(c["need"] / c["per_day"])
        end = start + dt.timedelta(days=days + review)
        res.append({"slot": c["name"], "cost_usd": c["cost"], "need_per_arm": c["need"], "per_day": c["per_day"], "available_per_arm": c.get("available"),
                    "delivery_days": days, "review_days": review, "start": start.isoformat(), "result_date": end.isoformat(),
                    "fits_deadline": end <= dl,
                    "fits_inventory": (c.get("available") is None or c["available"] >= c["need"]),
                    "fits_budget": (c["cost"] is None or c["cost"] <= budget_left + 1e-9)})
    return {"deadline": dl.isoformat(), "options": res, "source_limit": row["limit_id"], "source_report_date": row["reported_on"]}

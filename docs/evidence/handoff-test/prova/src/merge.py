import csv


def merge_deliveries(paths):
    """Ürün bazında onaylı teslimat miktarı. delivery_id ile tekilleştirir (PROVA-D-01)."""
    seen, totals = set(), {}
    for path in paths:
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row["status"] != "confirmed" or row["delivery_id"] in seen:
                    continue
                seen.add(row["delivery_id"])
                totals[row["product"]] = totals.get(row["product"], 0) + int(row["qty"])
    return totals

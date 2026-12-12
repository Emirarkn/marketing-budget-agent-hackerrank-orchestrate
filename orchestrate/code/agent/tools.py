"""Read-only data access with an as_of guard. Every call is recorded in a per-case trace."""
import csv, os, re, sqlite3
from datetime import date

DATASET = os.environ.get("ORCH_DATASET") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dataset")


def _con(name):
    p = os.path.abspath(os.path.join(DATASET, name + ".sqlite"))
    c = sqlite3.connect("file:%s?mode=ro" % p, uri=True)
    c.row_factory = sqlite3.Row
    return c


class Tools:
    """One instance per run. `begin_case` resets the trace."""

    def __init__(self):
        self.db = {n: _con(n) for n in ["case_scopes", "ads", "delivery_report", "outcome_reports",
                                         "secondary_reports", "ad_limits", "ab_tests", "video_segment_metrics"]}
        self.trace = []
        self.as_of = None

    def begin_case(self, case_id, as_of):
        self.trace = []
        self.as_of = as_of
        self.case_id = case_id

    def _rec(self, tool, args, rows, kept=None):
        self.trace.append({"tool": tool, "args": args, "n_returned": len(rows),
                           "ids": [r.get("id") for r in rows][:200] if rows and "id" in rows[0] else None,
                           "n_visible": kept})

    def _q(self, db, sql, args=()):
        return [dict(r) for r in self.db[db].execute(sql, args)]

    # ---- request and brief
    def brief_index(self):
        """campaign_id -> brief text, indexed by the `Campaign ID` line inside each file (file names are brand names)."""
        if getattr(Tools, "_briefs", None) is None:
            d = os.path.join(DATASET, "campaign_briefs")
            idx = {}
            for fn in sorted(os.listdir(d)):
                if not fn.endswith(".md"):
                    continue
                txt = open(os.path.join(d, fn), encoding="utf-8").read()
                m = re.search(r"\*\*Campaign ID\*\*\s*`([^`]+)`", txt)
                if not m:
                    raise RuntimeError("brief %s has no Campaign ID line" % fn)
                if m.group(1) in idx:
                    raise RuntimeError("duplicate brief for %s" % m.group(1))
                idx[m.group(1)] = txt
            Tools._briefs = idx
        return Tools._briefs

    def get_brief(self, campaign_id):
        txt = self.brief_index().get(campaign_id)
        if not txt:
            raise KeyError("no campaign brief for %s" % campaign_id)
        self.trace.append({"tool": "get_brief", "args": {"campaign_id": campaign_id}, "n_returned": 1 if txt else 0})
        return txt

    def get_scopes(self, case_id):
        rows = self._q("case_scopes", "select * from case_scopes where case_id=? order by scope_id", (case_id,))
        self._rec("get_scopes", {"case_id": case_id}, rows)
        return rows

    def get_ads(self, campaign_id):
        rows = self._q("ads", "select * from ads where campaign_id=?", (campaign_id,))
        self._rec("get_ads", {"campaign_id": campaign_id}, rows)
        return rows

    def get_ad(self, ad_id):
        rows = self._q("ads", "select * from ads where ad_id=?", (ad_id,))
        return rows[0] if rows else None

    # ---- time-guarded evidence
    def get_deliveries(self, scope_ids):
        out = []
        for s in scope_ids:
            out += self._q("delivery_report", "select * from delivery_report where scope_id=? and delivery_date<=? order by delivery_id",
                           (s, self.as_of))
        self._rec("get_deliveries", {"scopes": list(scope_ids), "as_of": self.as_of}, out)
        return out

    def get_outcomes(self, delivery_ids):
        """All reports for the deliveries that were published on or before as_of (later ones are invisible)."""
        out = []
        for d in delivery_ids:
            out += self._q("outcome_reports", "select * from outcome_reports where delivery_id=? and reported_on<=? order by reported_on, report_id",
                           (d, self.as_of))
        self._rec("get_outcomes", {"deliveries": list(delivery_ids), "as_of": self.as_of}, out)
        return out

    def get_secondary(self, delivery_ids):
        out = []
        for d in delivery_ids:
            out += self._q("secondary_reports", "select * from secondary_reports where delivery_id=? and reported_on<=? order by reported_on, report_id",
                           (d, self.as_of))
        self._rec("get_secondary", {"deliveries": list(delivery_ids), "as_of": self.as_of}, out)
        return out

    def get_ad_limits(self, scope_ids):
        out = []
        for s in scope_ids:
            out += self._q("ad_limits", "select * from ad_limits where scope_id=? and reported_on<=? and effective_on<=? order by reported_on, limit_id",
                           (s, self.as_of, self.as_of))
        self._rec("get_ad_limits", {"scopes": list(scope_ids), "as_of": self.as_of}, out)
        return out

    def get_ab_tests(self, delivery_ids):
        out = []
        for d in delivery_ids:
            out += self._q("ab_tests", "select * from ab_tests where delivery_id=? and reported_on<=? order by comparison_id, arm_id",
                           (d, self.as_of))
        self._rec("get_ab_tests", {"deliveries": list(delivery_ids), "as_of": self.as_of}, out)
        return out

    def get_ab_comparison(self, comparison_id):
        return self._q("ab_tests", "select * from ab_tests where comparison_id=? and reported_on<=? order by arm_id, delivery_id",
                       (comparison_id, self.as_of))

    def comparison_total_rows(self, comparison_id):
        """Row count regardless of date, used only to detect a test that was not complete at as_of."""
        return self._q("ab_tests", "select count(*) n from ab_tests where comparison_id=?", (comparison_id,))[0]["n"]

    def get_video_segments(self, delivery_ids):
        out = []
        for d in delivery_ids:
            out += self._q("video_segment_metrics", "select * from video_segment_metrics where delivery_id=? and reported_on<=? order by segment_start_ms",
                           (d, self.as_of))
        self._rec("get_video_segments", {"deliveries": list(delivery_ids), "as_of": self.as_of}, out)
        return out


def read_requests(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

"""Minimal Claude Messages API client on the standard library (urllib).

Key lookup order: ORCHESTRATE_API_KEY, then ANTHROPIC_API_KEY. The key is read from the
environment only; it is never written to traces, the usage ledger, the cache or any log.
Every live call appends one line of token counters to the usage ledger.
"""
import json, os, time, urllib.request, urllib.error

API_URL = os.environ.get("ORCH_API_URL", "https://api.anthropic.com/v1/messages")
KEY_VARS = ("ORCHESTRATE_API_KEY", "ANTHROPIC_API_KEY")
DEFAULT_MODEL = os.environ.get("ORCH_MODEL", "claude-sonnet-5-5")
# USD per 1M tokens (input, output, cache read, cache write 5m). List prices as cached 2026-11-03.
PRICES = {"claude-opus-5-5": (4.0, 20.0, 0.20, 5.0), "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
          "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125), "claude-fable-5-2": (8.0, 40.0, 0.20, 10.0)}


def find_key():
    for n in KEY_VARS:
        v = os.environ.get(n)
        if v:
            return v, n
    return None, None


class ApiError(Exception):
    pass


class Client:
    def __init__(self, model=None, effort="medium", max_tokens=4096, ledger=None, transport=None):
        self.model = model or DEFAULT_MODEL
        self.effort = effort
        self.max_tokens = max_tokens
        self.ledger = ledger
        self.transport = transport or self._http
        self.key, self.key_var = (None, None) if transport else find_key()
        if not transport and not self.key:
            raise ApiError("no API key: set ORCHESTRATE_API_KEY (or ANTHROPIC_API_KEY)")
        self.calls = 0
        self.totals = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}

    def _http(self, body):
        req = urllib.request.Request(API_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
            "content-type": "application/json", "x-api-key": self.key, "anthropic-version": "2023-06-01"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            raise ApiError("HTTP %d: %s" % (e.code, detail), ) from None

    def call(self, case_id, system, messages, tools):
        body = {"model": self.model, "max_tokens": self.max_tokens, "system": system, "messages": messages,
                "tools": tools, "tool_choice": {"type": "auto"}, "output_config": {"effort": self.effort}}
        last = None
        for attempt in range(5):
            try:
                resp = self.transport(body)
                break
            except ApiError as e:
                last = e
                code = str(e)[:8]
                if any(c in code for c in ("429", "500", "502", "503", "529")) and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise
        else:
            raise last
        u = resp.get("usage", {}) or {}
        rec = {"case_id": case_id, "model": self.model, "input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0),
               "cache_read": u.get("cache_read_input_tokens", 0) or 0, "cache_write": u.get("cache_creation_input_tokens", 0) or 0,
               "stop_reason": resp.get("stop_reason")}
        self.calls += 1
        for k in self.totals:
            self.totals[k] += rec[k]
        if self.ledger:
            with open(self.ledger, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        return resp, rec


def cost_usd(model, rec):
    p = PRICES.get(model)
    if not p:
        return None
    return (rec["input"] * p[0] + rec["output"] * p[1] + rec["cache_read"] * p[2] + rec["cache_write"] * p[3]) / 1e6

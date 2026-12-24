"""Unadjusted daily closes for tickers with an eligible offer: Tiingo when TIINGO_TOKEN is set, else Yahoo (laptop only)."""
from __future__ import annotations

import os
from datetime import datetime

from harness import http, rawlog
from strategies.oddlot import tables as T
from strategies.taa.ingest import BROWSER_UA, TIINGO_URL, YAHOO_URL, parse_chart, parse_tiingo


def fetch(ticker: str, start: str, at: datetime) -> list[dict]:
    token = os.environ.get("TIINGO_TOKEN")
    if token:
        r = http.get(TIINGO_URL.format(symbol=ticker, start=start), headers={"Authorization": f"Token {token}"})
        rows, events = parse_tiingo(r.body, at, ticker)
    else:
        p1 = int(datetime.fromisoformat(start + "T00:00:00+00:00").timestamp())
        r = http.get(YAHOO_URL.format(symbol=ticker, p1=p1), headers=BROWSER_UA)
        rows, events = parse_chart(r.body, at, ticker)
    rawlog.write(T.STRATEGY, f"prices_{ticker}", r.body, at)
    splits = {e["date"]: e["value"] for e in events if e["kind"] == "split"}
    return [dict(date=x["date"], ticker=ticker, close=x["close"], split=splits.get(x["date"], ""), fetched_at=x["fetched_at"]) for x in rows if x["date"] >= start]

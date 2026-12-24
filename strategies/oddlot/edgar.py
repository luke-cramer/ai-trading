"""EDGAR access. Search and company data work with a plain client name; documents need SEC_USER_AGENT to declare a contact."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
from datetime import date, datetime, timedelta

from harness import http, rawlog
from strategies.oddlot import tables as T

SEARCH_URL = "https://efts.sec.gov/LATEST/search-index?"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:0>10}.json"
FILING_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}.txt"
CONTACT_ENV = "SEC_USER_AGENT"
QUERIES = ('"odd lots"', '"odd lot"', '"fewer than 100 shares"')
US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA "
                "RI SC SD TN TX UT VT VA WA WV WI WY".split())
LISTED = {"NYSE", "Nasdaq", "NYSE American", "NYSE Arca", "CboeBZX"}
PAUSE_S = 0.2   # SEC asks for at most 10 requests a second
MAX_PAGES = 50


def filing_url(cik: str, accession: str) -> str:
    return FILING_URL.format(cik=int(cik), accession=accession)


def parse_tickers(display_name: str) -> tuple[str, list[str]]:
    """'Bark, Inc.  (BARK)  (CIK 0001819574)' -> ('Bark, Inc.', ['BARK'])"""
    head = display_name.split("(CIK")[0].strip()
    m = re.search(r"\(([A-Z0-9.\-]+(?:, [A-Z0-9.\-]+)*)\)$", head)
    return (head[:m.start()].strip(), m.group(1).split(", ")) if m else (head, [])


def parse_hits(body: bytes) -> tuple[list[dict], int]:
    hits = json.loads(body)["hits"]
    out = []
    for h in hits["hits"]:
        s = h["_source"]
        name, tickers = parse_tickers(s["display_names"][0])
        out.append(dict(accession=s["adsh"], form=s["form"], date=s["file_date"], cik=s["ciks"][0], name=name, tickers=tickers))
    return out, hits["total"]["value"]


def search(start: str, end: str, at: datetime) -> list[dict]:
    """Initial SC TO-I filings by issuers with a ticker, one row per accession."""
    found: dict[str, dict] = {}
    for i, q in enumerate(QUERIES):
        seen = 0
        for page in range(MAX_PAGES):
            params = dict(q=q, forms="SC TO-I", dateRange="custom", startdt=start, enddt=end)
            r = http.get(SEARCH_URL + urllib.parse.urlencode(params | {"from": seen}), retries=5)
            rawlog.write(T.STRATEGY, f"search_{i}_{page}", r.body, at)
            hits, total = parse_hits(r.body)
            for h in hits:
                if h["form"] == "SC TO-I" and h["tickers"]:
                    found.setdefault(h["accession"], h)
            seen += len(hits)
            if not hits or seen >= total:
                break
            time.sleep(PAUSE_S)
    return sorted(found.values(), key=lambda h: (h["date"], h["accession"]))


def submissions(cik: str, at: datetime) -> dict:
    r = http.get(SUBMISSIONS_URL.format(cik=int(cik)))
    rawlog.write(T.STRATEGY, f"submissions_{int(cik)}", r.body, at)
    time.sleep(PAUSE_S)
    return json.loads(r.body)


def listing(sub: dict) -> tuple[str, str]:
    """The common share's ticker where one is obvious, else the first listed one. ('', '') when nothing is listed."""
    listed = [(t, e) for t, e in zip(sub.get("tickers") or [], sub.get("exchanges") or []) if e in LISTED]
    return next((x for x in listed if "-" not in x[0]), listed[0] if listed else ("", ""))


def ticker_is_certain(tickers: str) -> bool:
    """One plain ticker. Hyphens mark warrants, units, preferreds and share classes."""
    return sum("-" not in t for t in tickers.split()) == 1


def domicile(sub: dict) -> str:
    """State of incorporation, or the business address when EDGAR leaves it blank (it does for BARK and MYPS)."""
    return sub.get("stateOfIncorporation") or ((sub.get("addresses") or {}).get("business") or {}).get("stateOrCountry") or ""


def amendments(sub: dict, since: str) -> list[dict]:
    r = sub["filings"]["recent"]
    return [dict(date=d, accession=a) for f, d, a in zip(r["form"], r["filingDate"], r["accessionNumber"])
            if f == "SC TO-I/A" and d >= since]


def offers_open_around(sub: dict, day: str, days: int) -> int:
    """Initial tender filings by this issuer in the run-up to a date, whatever security they were for."""
    r = sub["filings"]["recent"]
    start = (date.fromisoformat(day) - timedelta(days=days)).isoformat()
    return sum(f == "SC TO-I" and start <= d <= day for f, d in zip(r["form"], r["filingDate"]))


def can_read_documents() -> bool:
    return bool(os.environ.get(CONTACT_ENV, "").strip())


def filing_text(url: str, at: datetime) -> str:
    r = http.get(url, headers={"User-Agent": os.environ[CONTACT_ENV].strip()}, timeout=60)
    rawlog.write(T.STRATEGY, "filing_" + url.rsplit("/", 1)[-1].removesuffix(".txt"), r.body, at)
    time.sleep(PAUSE_S)
    return r.text()


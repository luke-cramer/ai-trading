"""Daily pull: new offers, their terms, amendments, results and closes. Idempotent; safe to skip days."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from harness.clock import iso, now
from strategies.oddlot import edgar, extract, paper, prices
from strategies.oddlot import tables as T

STALE_DAYS = 200         # stop following an offer nobody filled in
LOOKBACK_DAYS = 21       # re-search window, so missed runs heal themselves
REQUIRED = ("security", "kind", "expires", "odd_lot")


def _blank(v) -> str:
    return "" if v is None else str(int(v)) if isinstance(v, bool) else str(v)


def terms_row(offer: dict, t: dict, at: datetime, source: str, url: str, note: str = "") -> dict:
    return dict(date=offer["date"], accession=offer["accession"], source=source, source_url=url, note=note, recorded_at=iso(at),
                **{k: _blank(t.get(k)) for k in ("security", "kind", "price_low", "price_high", "expires", "odd_lot", "held_since")})


def complete(t: dict) -> bool:
    priced = t["kind"] == "nav" or (t["price_low"] is not None and t["price_high"] is not None)
    return priced and all(t[k] is not None for k in REQUIRED)


def _discover(start: str, end: str, at: datetime, subs: dict) -> list[dict]:
    known = set(T.OFFERS.read()["accession"])
    new = []
    for h in edgar.search(start, end, at):
        if h["accession"] in known:
            continue
        sub = subs.get(h["cik"]) or edgar.submissions(h["cik"], at)
        subs[h["cik"]] = sub
        ticker, exchange = edgar.listing(sub)
        if ticker:
            new.append(dict(date=h["date"], accession=h["accession"], cik=h["cik"], name=h["name"], ticker=ticker,
                            tickers=" ".join(h["tickers"]), exchange=exchange,
                            domicile=edgar.domicile(sub), url=edgar.filing_url(h["cik"], h["accession"]),
                            first_seen=iso(at)))
    T.OFFERS.append(new)
    return new


def _fill_terms(offers: list[dict], at: datetime, errors: list[str]) -> list[str]:
    """Parse terms where documents are readable. Returns the offers a human still has to fill in."""
    todo = []
    for o in offers:
        if o["domicile"] not in edgar.US_STATES:
            continue
        parsed = None
        if edgar.can_read_documents():
            try:
                parsed = extract.terms(edgar.filing_text(o["url"], at), o["date"])
            except Exception as e:
                errors.append(f"{o['ticker']} document: {type(e).__name__}: {e}")
        if parsed and complete(parsed):
            T.TERMS.append([terms_row(o, parsed, at, "auto", o["url"])])
        else:
            todo.append(f"{o['ticker']} {o['accession']} {o['url']}")
    return todo


def _follow(offers: pd.DataFrame, at: datetime, subs: dict, errors: list[str]) -> list[str]:
    """Record new amendments of live offers and read results from them. Returns amendments a human should check."""
    todo = []
    seen = set(T.AMENDMENTS.read()["accession"])
    for cik, group in offers.groupby("cik"):
        rows = group.sort_values("date").to_dict("records")
        sub = subs.get(cik) or edgar.submissions(cik, at)
        for a in reversed(edgar.amendments(sub, rows[0]["date"])):
            if a["accession"] in seen:
                continue
            o = [r for r in rows if r["date"] <= a["date"]][-1]
            url = edgar.filing_url(cik, a["accession"])
            result = None
            if edgar.can_read_documents():
                try:
                    result = extract.outcome(edgar.filing_text(url, at))
                except Exception as e:
                    errors.append(f"{o['ticker']} amendment: {type(e).__name__}: {e}")
            if result:
                T.OUTCOMES.append([dict(date=a["date"], accession=o["accession"], status=result["status"], price=_blank(result["price"]),
                                        source="auto", source_url=url, recorded_at=iso(at))])
            else:
                todo.append(f"{o['ticker']} {a['date']} {url}")
            T.AMENDMENTS.append([dict(date=a["date"], accession=a["accession"], offer_accession=o["accession"], url=url, first_seen=iso(at))])
    return todo


def live_offers(at: datetime) -> tuple[pd.DataFrame, list[str]]:
    """Offers without a result that qualify or still need terms, plus the ones that qualify."""
    offers, terms = T.OFFERS.read(), T.TERMS.read()
    first = {r["accession"]: r for r in paper.entry_terms(terms).to_dict("records")} if len(terms) else {}
    ended = set(T.OUTCOMES.read()["accession"])
    why = {o["accession"]: paper.ineligible(o, first.get(o["accession"])) for o in offers.to_dict("records")}
    oldest = (at - timedelta(days=STALE_DAYS)).strftime("%Y-%m-%d")
    live = offers[[a not in ended and why[a] in ("", "needs terms") and d >= oldest for a, d in zip(offers["accession"], offers["date"])]]
    return live, [a for a, w in why.items() if w == ""]


def _prices(at: datetime, errors: list[str]) -> int:
    """Closes for qualifying offers until a week after the result, which covers the sale after a termination."""
    offers = T.OFFERS.read().set_index("accession")
    ended = paper.latest(T.OUTCOMES.read()).set_index("accession")["date"].to_dict() if len(T.OUTCOMES.read()) else {}
    recent = (at - timedelta(days=14)).strftime("%Y-%m-%d")
    stored = T.PRICES.read()
    n = 0
    for acc in live_offers(at)[1]:
        o = offers.loc[acc]
        have = stored[(stored["ticker"] == o["ticker"]) & (stored["date"] >= o["date"])]
        if acc in ended and ended[acc] < recent and len(have):
            continue
        try:
            n += T.PRICES.append(prices.fetch(o["ticker"], o["date"], at))
        except Exception as e:
            errors.append(f"{o['ticker']} prices: {type(e).__name__}: {e}")
    return n


def run(at: datetime | None = None, since: str | None = None) -> dict:
    at = at or now()
    start = since or (at - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    errors: list[str] = []
    subs: dict = {}
    new = _discover(start, at.strftime("%Y-%m-%d"), at, subs)
    needs_terms = _fill_terms(new, at, errors)
    check = _follow(live_offers(at)[0], at, subs, errors)
    closes = _prices(at, errors)
    return dict(at=iso(at), new=[f"{o['ticker']} {o['date']}" for o in new], needs_terms=needs_terms, check_amendments=check,
                closes=closes, documents=edgar.can_read_documents(), errors=errors)

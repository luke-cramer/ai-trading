"""Daily pull: new offers, their terms, amendments, results and closes. Idempotent; safe to skip days."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from harness.clock import iso, now
from strategies.oddlot import edgar, extract, paper, prices
from strategies.oddlot import tables as T

STALE_DAYS = 200         # stop following an offer nobody filled in
LOOKBACK_DAYS = 21       # re-search window, so missed runs heal themselves
REQUIRED = ("security", "kind", "expires", "odd_lot", "held_since")
READ_OK = ("terms", "paid", "nothing", "seen")


def _blank(v) -> str:
    return "" if v is None else str(int(v)) if isinstance(v, bool) else str(v)


def terms_row(offer: dict, t: dict, at: datetime, source: str, url: str, note: str = "") -> dict:
    return dict(date=offer["date"], accession=offer["accession"], source=source, source_url=url, note=note, recorded_at=iso(at),
                **{k: _blank(t.get(k)) for k in ("ticker", "security", "kind", "price_low", "price_high", "expires", "odd_lot", "held_since")})


def complete(t: dict) -> bool:
    priced = t["kind"] == "nav" or (t["price_low"] is not None and t["price_high"] is not None)
    return priced and all(t[k] is not None for k in REQUIRED)


def _mark(accession: str, day: str, result: str, at: datetime) -> None:
    T.READS.append([dict(date=day, accession=accession, result=result, read_at=iso(at))])


def _discover(start: str, end: str, at: datetime, subs: dict, errors: list[str]) -> list[dict]:
    known = set(T.OFFERS.read()["accession"])
    new = []
    for h in edgar.search(start, end, at):
        if h["accession"] in known:
            continue
        try:
            subs[h["cik"]] = sub = subs.get(h["cik"]) or edgar.submissions(h["cik"], at)
        except Exception as e:
            errors.append(f"{h['name']} company data: {type(e).__name__}: {e}")
            continue
        ticker, exchange = edgar.listing(sub)
        if ticker:
            new.append(dict(date=h["date"], accession=h["accession"], cik=h["cik"], name=h["name"], ticker=ticker,
                            tickers=" ".join(sub["tickers"]), exchange=exchange, domicile=edgar.domicile(sub),
                            url=edgar.filing_url(h["cik"], h["accession"]), first_seen=iso(at)))
    T.OFFERS.append(new)
    return new


def live_offers(at: datetime) -> tuple[pd.DataFrame, dict[str, dict]]:
    """Offers without a result that qualify or still need terms, plus the terms of every offer that qualifies."""
    offers = T.OFFERS.read()
    first = paper.entry_terms(T.TERMS.read(), T.OUTCOMES.read())
    ended = set(T.OUTCOMES.read()["accession"])
    oldest = (at - timedelta(days=STALE_DAYS)).strftime("%Y-%m-%d")
    why = {o["accession"]: paper.ineligible(o, first.get(o["accession"])) for o in offers.to_dict("records")}
    keep = [a not in ended and why[a] in ("", "needs terms") and d >= oldest for a, d in zip(offers["accession"], offers["date"])]
    return offers.loc[pd.Series(keep, index=offers.index, dtype=bool)], {a: first[a] for a, w in why.items() if w == ""}


def _fill_terms(at: datetime, errors: list[str]) -> None:
    """Read every live offer that has no terms and was not read before, so a failed download is retried next run."""
    have, read = set(T.TERMS.read()["accession"]), set(T.READS.read()["accession"])
    for o in live_offers(at)[0].to_dict("records"):
        if o["accession"] in have or o["accession"] in read or not edgar.can_read_documents():
            continue
        try:
            parsed = extract.terms(edgar.filing_text(o["url"], at), o["date"])
        except Exception as e:
            errors.append(f"{o['ticker']} document: {type(e).__name__}: {e}")
            continue
        sure = complete(parsed) and edgar.ticker_is_certain(o["tickers"])
        if sure:
            T.TERMS.append([terms_row(o, parsed | dict(ticker=o["ticker"]), at, "auto", o["url"])])
        _mark(o["accession"], o["date"], "terms" if sure else "check", at)


def _record_amendments(at: datetime, subs: dict, errors: list[str]) -> None:
    for cik, group in live_offers(at)[0].groupby("cik"):
        rows = group.sort_values("date").to_dict("records")
        try:
            subs[cik] = sub = subs.get(cik) or edgar.submissions(cik, at)
        except Exception as e:
            errors.append(f"{rows[0]['ticker']} company data: {type(e).__name__}: {e}")
            continue
        T.AMENDMENTS.append([dict(date=a["date"], accession=a["accession"], offer_accession=[r for r in rows if r["date"] <= a["date"]][-1]["accession"],
                                  sole_offer=int(edgar.offers_open_around(sub, a["date"], STALE_DAYS) == 1),
                                  url=edgar.filing_url(cik, a["accession"]), first_seen=iso(at)) for a in edgar.amendments(sub, rows[0]["date"])])


def _read_amendments(at: datetime, errors: list[str]) -> None:
    live, qualified = live_offers(at)
    offers = live.set_index("accession")
    read = set(T.READS.read()["accession"])
    for a in T.AMENDMENTS.read().sort_values("date").to_dict("records"):
        acc = a["offer_accession"]
        if acc not in offers.index or a["accession"] in read or not edgar.can_read_documents():
            continue
        t = qualified.get(acc)
        try:
            low, high = (float(t["price_low"]), float(t["price_high"])) if t else (None, None)
            found, price = extract.result(edgar.filing_text(a["url"], at), low, high)
        except Exception as e:
            errors.append(f"{offers.loc[acc, 'ticker']} amendment: {type(e).__name__}: {e}")
            continue
        if found == "paid" and (a["sole_offer"] != "1" or a["date"] < t["expires"]):
            found = "check"
        if found == "paid":
            T.OUTCOMES.append([dict(date=a["date"], accession=acc, status="paid", price=price, source="auto", source_url=a["url"], recorded_at=iso(at))])
        _mark(a["accession"], a["date"], found, at)


def unread_amendments(at: datetime) -> list[dict]:
    """Amendments of live offers that nobody, script or person, has cleared."""
    live = live_offers(at)[0].set_index("accession")
    reads = T.READS.read()
    cleared = set(reads[reads["result"].isin(READ_OK)]["accession"])
    return [a | dict(ticker=live.loc[a["offer_accession"], "ticker"]) for a in T.AMENDMENTS.read().to_dict("records")
            if a["offer_accession"] in live.index and a["accession"] not in cleared]


def _prices(at: datetime, errors: list[str]) -> int:
    """Closes from filing until the trade is settled, or until the entry window has passed without a trade."""
    offers, stored, outcomes = T.OFFERS.read(), T.PRICES.read(), T.OUTCOMES.read()
    trades = paper.simulate(offers, T.TERMS.read(), outcomes, stored)
    entered, unsettled = {r["accession"] for r in trades}, {r["accession"] for r in trades if r["status"] == "open"}
    ended = paper.latest(outcomes).set_index("accession")["date"].to_dict() if len(outcomes) else {}
    n = 0
    for acc, t in live_offers(at)[1].items():
        o = offers[offers["accession"] == acc].iloc[0].to_dict()
        have = paper.closes_for(o, t, stored)
        last = min(paper.last_entry_date(t["expires"]), ended.get(acc, "9999-12-31"))
        if acc not in unsettled and (acc in entered or (len(have) and have.index[-1] >= last)):
            continue
        try:
            n += T.PRICES.append(prices.fetch(paper.ticker(o, t), o["date"], at))
        except Exception as e:
            errors.append(f"{o['ticker']} prices: {type(e).__name__}: {e}")
    return n


def run(at: datetime | None = None, since: str | None = None) -> dict:
    at = at or now()
    start = since or (at - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    errors: list[str] = []
    subs: dict = {}
    before = {a["accession"] for a in unread_amendments(at)}
    new = _discover(start, at.strftime("%Y-%m-%d"), at, subs, errors)
    _fill_terms(at, errors)
    _record_amendments(at, subs, errors)
    _read_amendments(at, errors)
    closes = _prices(at, errors)
    filled = set(T.TERMS.read()["accession"])
    todo = [f"{o['ticker']} {o['accession']} {o['url']}" for o in new if o["accession"] not in filled and o["domicile"] in edgar.US_STATES]
    check = [f"{a['ticker']} {a['date']} {a['url']}" for a in unread_amendments(at) if a["accession"] not in before]
    return dict(at=iso(at), new=[f"{o['ticker']} {o['date']}" for o in new], needs_terms=todo, check_amendments=check,
                closes=closes, documents=edgar.can_read_documents(), errors=errors)

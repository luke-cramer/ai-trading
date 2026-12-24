"""CLI: python -m strategies.oddlot <ingest|terms|outcome|seen|report|replay|status>"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from harness import alerts
from harness.clock import iso, now


def _ingest(a) -> int:
    from strategies.oddlot import ingest
    try:
        s = ingest.run(since=a.since)
    except Exception as e:
        alerts.send(f"oddlot ingest FAILED: {e}", level="error")
        raise
    print(json.dumps(s, indent=1))
    if a.quiet:
        return 0
    if s["needs_terms"]:
        alerts.send("oddlot: new offers need their terms filled in:\n" + "\n".join(s["needs_terms"]), level="warn")
    if s["check_amendments"]:
        alerts.send("oddlot: amendments to check for a result:\n" + "\n".join(s["check_amendments"]), level="warn")
    if s["errors"]:
        alerts.send("oddlot ingest: partial failure: " + "; ".join(s["errors"]), level="warn")
    return 0


def _day(s: str) -> str:
    return date.fromisoformat(s).isoformat()


def _offer(accession: str) -> dict:
    from strategies.oddlot import tables as T
    df = T.OFFERS.read()
    rows = df[df["accession"] == accession].to_dict("records")
    if not rows:
        sys.exit(f"unknown accession {accession}; run ingest first")
    return rows[0]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="oddlot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("ingest", help="find offers, read terms, follow amendments, pull closes (idempotent)")
    i.add_argument("--since", type=_day, help="search from this filing date instead of the last three weeks")
    i.add_argument("--quiet", action="store_true", help="print only, no alerts")
    t = sub.add_parser("terms", help="fill in the terms of one offer by hand")
    t.add_argument("accession")
    t.add_argument("--security", required=True, choices=["common", "preferred", "notes", "fund", "other"])
    t.add_argument("--kind", required=True, choices=["fixed", "dutch", "nav", "exchange"])
    t.add_argument("--low", type=float)
    t.add_argument("--high", type=float)
    t.add_argument("--expires", type=_day, required=True, help="YYYY-MM-DD, as first stated")
    t.add_argument("--odd-lot", required=True, choices=["0", "1"], help="1 = small holders accepted before proration")
    t.add_argument("--ticker", help="the common share's ticker, needed when the issuer lists several")
    t.add_argument("--held-since", type=_day, help="date odd-lot holders must have owned since, if any")
    t.add_argument("--url", required=True)
    t.add_argument("--note", default="", help="start with 'correction' to override earlier terms")
    o = sub.add_parser("outcome", help="record how one offer ended")
    o.add_argument("accession")
    o.add_argument("--status", required=True, choices=["paid", "terminated"])
    o.add_argument("--price", type=float, help="price paid per share, or the sale price if a terminated stock stopped trading")
    o.add_argument("--date", type=_day, required=True, help="date of the notice, YYYY-MM-DD")
    o.add_argument("--url", required=True)
    e = sub.add_parser("seen", help="mark an amendment as read, with no result in it")
    e.add_argument("accession")
    r = sub.add_parser("report", help="recompute the paper ledger, write reports/oddlot/latest.md, post changes")
    r.add_argument("--no-post", action="store_true", help="print only; writes nothing")
    sub.add_parser("replay", help="recompute from stored CSVs and print the evaluation")
    sub.add_parser("status", help="row counts per table")
    a = ap.parse_args(argv)

    from strategies.oddlot import tables as T
    if a.cmd == "ingest":
        return _ingest(a)
    if a.cmd == "terms":
        from strategies.oddlot import edgar, ingest, paper
        offer = _offer(a.accession)
        if a.ticker is None and not edgar.ticker_is_certain(offer["tickers"]):
            ap.error(f"--ticker is required, the issuer lists {offer['tickers']}")
        if a.accession in set(T.TERMS.read()["accession"]):
            if not paper.is_correction(a.note):
                ap.error("terms exist already; a change needs --note 'correction: <reason>'")
            if a.accession in set(T.OUTCOMES.read()["accession"]):
                ap.error("no corrections once the result is recorded")
        if a.kind in ("fixed", "dutch") and a.low is None:
            ap.error("--low is required for fixed and dutch offers")
        parsed = dict(ticker=a.ticker or offer["ticker"], security=a.security, kind=a.kind, price_low=a.low, price_high=a.high if a.high is not None else a.low,
                      expires=a.expires, odd_lot=a.odd_lot, held_since=a.held_since)
        T.TERMS.append([ingest.terms_row(offer, parsed, now(), "manual", a.url, a.note)])
        return 0
    if a.cmd == "outcome":
        if a.status == "paid" and a.price is None:
            ap.error("--price is required when status is paid")
        _offer(a.accession)
        T.OUTCOMES.append([dict(date=a.date, accession=a.accession, status=a.status, price=a.price, source="manual",
                                source_url=a.url, recorded_at=iso(now()))])
        return 0
    if a.cmd == "seen":
        rows = T.AMENDMENTS.read()
        rows = rows[rows["accession"] == a.accession].to_dict("records")
        if not rows:
            sys.exit(f"unknown amendment {a.accession}")
        T.READS.append([dict(date=rows[0]["date"], accession=a.accession, result="seen", read_at=iso(now()))])
        return 0
    if a.cmd == "report":
        from strategies.oddlot import report
        try:
            print(report.run(post=not a.no_post))
        except Exception as e:
            alerts.send(f"oddlot report FAILED: {e}", level="error")
            raise
        return 0
    if a.cmd == "replay":
        from strategies.oddlot import paper, report
        d = report.load()
        ev = report.evaluation(d, paper.simulate(**d), now())
        print(json.dumps(ev, indent=1), report.final_verdict(ev, now()), sep="\n")
        return 0
    for name in ("OFFERS", "TERMS", "AMENDMENTS", "READS", "OUTCOMES", "PRICES", "LEDGER", "VERDICTS"):
        df = getattr(T, name).read()
        print(f"{name:10s} rows={len(df):5d} newest={df['date'].max() if len(df) else '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

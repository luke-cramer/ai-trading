"""CLI: python -m strategies.oddlot <ingest|terms|outcome|report|replay|status>"""
from __future__ import annotations

import argparse
import json
import sys

from harness import alerts
from harness.clock import now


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
    i.add_argument("--since", help="search from this filing date instead of the last three weeks")
    i.add_argument("--quiet", action="store_true", help="print only, no alerts")
    t = sub.add_parser("terms", help="fill in the terms of one offer by hand")
    t.add_argument("accession")
    t.add_argument("--security", required=True, choices=["common", "preferred", "notes", "fund", "other"])
    t.add_argument("--kind", required=True, choices=["fixed", "dutch", "nav", "exchange"])
    t.add_argument("--low", type=float)
    t.add_argument("--high", type=float)
    t.add_argument("--expires", required=True, help="YYYY-MM-DD, as first stated")
    t.add_argument("--odd-lot", required=True, choices=["0", "1"], help="1 = small holders accepted before proration")
    t.add_argument("--held-since", default="", help="date odd-lot holders must have owned since, if any")
    t.add_argument("--url", required=True)
    t.add_argument("--note", default="", help="start with 'correction' to override earlier terms")
    o = sub.add_parser("outcome", help="record how one offer ended")
    o.add_argument("accession")
    o.add_argument("--status", required=True, choices=["paid", "terminated"])
    o.add_argument("--price", type=float, help="price paid per share")
    o.add_argument("--date", required=True, help="date of the notice, YYYY-MM-DD")
    o.add_argument("--url", required=True)
    r = sub.add_parser("report", help="recompute the paper ledger and write reports/oddlot/latest.md")
    r.add_argument("--no-post", action="store_true")
    sub.add_parser("replay", help="recompute from stored CSVs and print the evaluation")
    sub.add_parser("status", help="row counts per table")
    a = ap.parse_args(argv)

    from strategies.oddlot import tables as T
    if a.cmd == "ingest":
        return _ingest(a)
    if a.cmd == "terms":
        from strategies.oddlot import ingest
        if a.kind in ("fixed", "dutch") and a.low is None:
            ap.error("--low is required for fixed and dutch offers")
        parsed = dict(security=a.security, kind=a.kind, price_low=a.low, price_high=a.high if a.high is not None else a.low,
                      expires=a.expires, odd_lot=a.odd_lot, held_since=a.held_since)
        T.TERMS.append([ingest.terms_row(_offer(a.accession), parsed, now(), "manual", a.url, a.note)])
        return 0
    if a.cmd == "outcome":
        from harness.clock import iso
        if a.status == "paid" and a.price is None:
            ap.error("--price is required when status is paid")
        _offer(a.accession)
        T.OUTCOMES.append([dict(date=a.date, accession=a.accession, status=a.status, price=a.price, source="manual",
                                source_url=a.url, recorded_at=iso(now()))])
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
        from strategies.oddlot import paper, prereg, report
        d = report.load()
        ev = report.evaluation(d, paper.simulate(**d), now())
        print(json.dumps(ev, indent=1), prereg.verdict(ev, now().strftime("%Y-%m-%d")), sep="\n")
        return 0
    for name in ("OFFERS", "TERMS", "AMENDMENTS", "OUTCOMES", "PRICES", "LEDGER"):
        df = getattr(T, name).read()
        print(f"{name:10s} rows={len(df):5d} newest={df['date'].max() if len(df) else '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

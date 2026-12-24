"""Table schemas for the odd-lot tender build. `date` is the SEC filing date or the New York trading date."""
from __future__ import annotations

from harness.storage import Table

STRATEGY = "oddlot"

# One row per initial SC TO-I filing by an issuer with an exchange ticker.
OFFERS = Table(STRATEGY, "offers", ["date", "accession", "cik", "name", "ticker", "tickers", "exchange", "domicile", "url", "first_seen"],
               key=["accession"], partition="year")

# Every later SC TO-I/A by the same issuer while the offer is open or awaiting a result.
AMENDMENTS = Table(STRATEGY, "amendments", ["date", "accession", "offer_accession", "sole_offer", "url", "first_seen"],
                   key=["accession", "offer_accession"], partition="year")

# Append-only: the newest recorded_at per accession wins, so an amended offer keeps its history.
TERMS = Table(STRATEGY, "terms",
              ["date", "accession", "ticker", "security", "kind", "price_low", "price_high", "expires", "odd_lot", "held_since",
               "source", "source_url", "note", "recorded_at"],
              key=["accession", "recorded_at"], partition="year")

# Documents fetched successfully. result: terms | paid | nothing | check (a person should read it) | seen (a person did).
READS = Table(STRATEGY, "reads", ["date", "accession", "result", "read_at"], key=["accession", "result"], partition="year")

# How each offer ended. status: paid | terminated. price is what tendering holders received,
# or for a terminated offer an optional sale price when the stock stopped trading.
OUTCOMES = Table(STRATEGY, "outcomes", ["date", "accession", "status", "price", "source", "source_url", "recorded_at"],
                 key=["accession", "recorded_at"], partition="year")

# Unadjusted closes, only for tickers with an eligible offer.
PRICES = Table(STRATEGY, "prices", ["date", "ticker", "close", "split", "fetched_at"], key=["date", "ticker"], partition="year")

# Derived, replayable.
LEDGER = Table(STRATEGY, "ledger",
               ["date", "accession", "ticker", "arm", "shares", "entry_close", "cost_usd", "assumed_price", "expected_net_usd",
                "status", "exit_date", "exit_price", "net_usd", "net_pct", "computed_at"],
               key=["accession", "arm"], partition="year")

# The single final verdict, written once and never recomputed.
VERDICTS = Table(STRATEGY, "verdicts",
                 ["date", "verdict", "accessions", "resolved", "mean_net", "low_95", "share_positive", "net_per_year", "psr", "recorded_at"],
                 key=["date", "verdict"], partition="year")

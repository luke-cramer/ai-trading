"""Frozen parameters of PREREG.md v1. Do not change after the first registered offer is entered."""
from __future__ import annotations

REGISTERED = "2026-12-24"      # offers filed on or after this date count; earlier ones are a shakedown

SHARES = 99
SECURITIES = ("common",)
CUTOFF_DAYS = 7                # calendar days before expiry; covers a 2-business-day broker cutoff plus settlement
MAX_COST_USD = 10_000.0
MIN_NET_USD = 20.0
MIN_NET_PCT = 0.01

FEE_USD = 38.0                 # highest published voluntary-offer fee among six brokers
SLIPPAGE_PCT = 0.005
SLIPPAGE_MIN_USD = 0.01        # per share
CASH_RATE = 0.04               # yearly cost of tied-up cash
PAYMENT_DAYS = 14              # calendar days from expiry or notice to cash

DECIDE_AT_RESOLVED = 15
DECIDE_BY = "2028-12-31"
EARLY_CHECK = "2027-12-31"
EARLY_MIN_ENTRIES = 3
GO_MIN_RESOLVED = 8
GO_MIN_MEAN_USD = 25.0
GO_MIN_POSITIVE = 0.80
GO_MIN_YEARLY_USD = 300.0
GO_MIN_PSR = 0.95
OVERDUE_DAYS = 30              # after expiry with no result recorded
NW_LAGS = 1
T_CRIT = 2.36                  # 97.5% Student t with 7 degrees of freedom, the smallest sample a GO allows

FINAL = ("GO", "KILL")


def verdict(ev: dict, today: str) -> str:
    """Wording stays constant between runs so a change always means a new decision."""
    too_few = today >= EARLY_CHECK and ev["early_entries"] < EARLY_MIN_ENTRIES
    if not too_few and ev["resolved"] < DECIDE_AT_RESOLVED and today < DECIDE_BY:
        return "not yet, still collecting"
    if ev["gaps"]:
        return "on hold, records are incomplete"
    if too_few:
        return "KILL: too few qualifying offers"
    go = (ev["resolved"] >= GO_MIN_RESOLVED and ev["mean_net"] >= GO_MIN_MEAN_USD and ev["low_95"] > 0
          and ev["share_positive"] >= GO_MIN_POSITIVE and ev["net_per_year"] >= GO_MIN_YEARLY_USD and ev["psr"] >= GO_MIN_PSR)
    return "GO to a review with Luke, still no real money" if go else "KILL: registered criteria not met"

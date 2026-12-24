"""Eligibility, entry and exit rules (PREREG.md). Pure functions of the stored tables, so replay equals live."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from strategies.oddlot import costs, prereg
from strategies.oddlot.edgar import US_STATES

ARMS = ("worst", "mid")   # worst is the registered test; mid is descriptive only


def latest(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values("recorded_at").groupby("accession", as_index=False).last()


def entry_terms(terms: pd.DataFrame) -> pd.DataFrame:
    """Terms the entry decision may use: the first row recorded, or the newest row marked as a correction."""
    s = terms.sort_values("recorded_at")
    fixed = s[s["note"].str.startswith("correction")]
    first = s[~s["accession"].isin(fixed["accession"])].groupby("accession", as_index=False).first()
    return pd.concat([first, latest(fixed)], ignore_index=True) if len(fixed) else first


def ineligible(offer: dict, t: dict | None) -> str:
    """Why an offer is out, or '' when it qualifies. 'needs terms' means a human or the parser still has to fill it in."""
    if offer["domicile"] not in US_STATES:
        return f"not a US issuer: {offer['domicile'] or 'unknown'}"
    if t is None or any(t[k] == "" for k in ("security", "kind", "expires", "odd_lot")):
        return "needs terms"
    if t["security"] not in prereg.SECURITIES:
        return f"not common equity: {t['security']}"
    if t["kind"] not in ("fixed", "dutch"):
        return f"price type: {t['kind']}"
    if t["odd_lot"] != "1":
        return "no odd-lot priority"
    if t["held_since"]:
        return f"odd lots must be held since {t['held_since']}"
    if t["price_low"] == "" or t["price_high"] == "":
        return "needs terms"
    return ""


def assumed_price(t: dict, arm: str) -> float:
    low, high = float(t["price_low"]), float(t["price_high"])
    return low if arm == "worst" else (low + high) / 2


def last_entry_date(expires: str) -> str:
    return (date.fromisoformat(expires) - timedelta(days=prereg.CUTOFF_DAYS)).isoformat()


def find_entry(closes: pd.Series, filed: str, t: dict, arm: str, ended: str = "9999-12-31") -> dict | None:
    """First close after the filing date, up to the cutoff or the result notice, that clears the minimum expected profit."""
    target = assumed_price(t, arm)
    for d, close in closes[(closes.index > filed) & (closes.index <= min(ended, last_entry_date(t["expires"])))].items():
        cost = costs.buy_cost(close, prereg.SHARES)
        net = costs.tender_proceeds(target, prereg.SHARES) - cost - costs.cash_drag(cost, d, t["expires"])
        if cost <= prereg.MAX_COST_USD and net >= prereg.MIN_NET_USD and net >= prereg.MIN_NET_PCT * cost:
            return dict(date=d, close=close, cost=cost, target=target, expected=net)
    return None


def settle(entry: dict, outcome: dict | None, closes: pd.Series) -> dict:
    """Paid offers exit at the paid price; a terminated offer is sold at the next close after the notice."""
    if outcome is None:
        return dict(status="open")
    if outcome["status"] == "paid":
        proceeds, when, price = costs.tender_proceeds(float(outcome["price"]), prereg.SHARES), outcome["date"], float(outcome["price"])
    else:
        after = closes[closes.index > outcome["date"]]
        if after.empty:
            return dict(status="open")
        when, price = after.index[0], float(after.iloc[0])
        proceeds = costs.sell_proceeds(price, prereg.SHARES)
    net = proceeds - entry["cost"] - costs.cash_drag(entry["cost"], entry["date"], when)
    return dict(status=outcome["status"], exit_date=when, exit_price=price, net_usd=net, net_pct=net / entry["cost"])


def simulate(offers: pd.DataFrame, terms: pd.DataFrame, outcomes: pd.DataFrame, prices: pd.DataFrame) -> list[dict]:
    first = {r["accession"]: r for r in entry_terms(terms).to_dict("records")} if len(terms) else {}
    ended = {r["accession"]: r for r in latest(outcomes).to_dict("records")} if len(outcomes) else {}
    rows = []
    for o in offers.to_dict("records"):
        t = first.get(o["accession"])
        if ineligible(o, t):
            continue
        p = prices[prices["ticker"] == o["ticker"]]
        closes = pd.Series(p["close"].astype(float).to_numpy(), index=p["date"].to_numpy()).sort_index()
        end = ended.get(o["accession"])
        for arm in ARMS:
            e = find_entry(closes, o["date"], t, arm, end["date"] if end else "9999-12-31")
            if e is None:
                continue
            x = settle(e, end, closes)
            rows.append(dict(date=e["date"], accession=o["accession"], ticker=o["ticker"], arm=arm, shares=prereg.SHARES,
                             entry_close=round(e["close"], 6), cost_usd=round(e["cost"], 2), assumed_price=round(e["target"], 4),
                             expected_net_usd=round(e["expected"], 2), status=x["status"], exit_date=x.get("exit_date", ""),
                             exit_price=x.get("exit_price", ""), net_usd=round(x["net_usd"], 2) if "net_usd" in x else "",
                             net_pct=round(x["net_pct"], 6) if "net_pct" in x else ""))
    return rows

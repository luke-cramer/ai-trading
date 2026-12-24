"""Eligibility, entry and exit rules (PREREG.md). Pure functions of the stored tables, so replay equals live."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from strategies.oddlot import costs, prereg
from strategies.oddlot.edgar import US_STATES

ARMS = ("worst", "mid")   # worst is the registered test; mid is descriptive only


def latest(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values("recorded_at").groupby("accession", as_index=False).last()


def is_correction(note: str) -> bool:
    return note.strip().lower().startswith("correction")


def entry_terms(terms: pd.DataFrame, outcomes: pd.DataFrame) -> dict[str, dict]:
    """Terms the entry may use, by offer: the first row, or the newest correction recorded before the result was."""
    known = outcomes.groupby("accession")["recorded_at"].min().to_dict() if len(outcomes) else {}
    out: dict[str, dict] = {}
    for r in terms.sort_values("recorded_at").to_dict("records"):
        acc = r["accession"]
        if acc not in out or (is_correction(r["note"]) and r["recorded_at"] < known.get(acc, "9")):
            out[acc] = r
    return out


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


def ticker(offer: dict, t: dict) -> str:
    return t["ticker"] or offer["ticker"]


def closes_for(offer: dict, t: dict, prices: pd.DataFrame) -> pd.Series:
    p = prices[prices["ticker"] == ticker(offer, t)]
    return pd.Series(p["close"].astype(float).to_numpy(), index=p["date"].to_numpy(), dtype=float).sort_index()


def split_during(offer: dict, t: dict, prices: pd.DataFrame, end: dict | None) -> bool:
    """A split makes the offer price and later closes incomparable, so the offer is left out."""
    p = prices[(prices["ticker"] == ticker(offer, t)) & (prices["split"] != "")]
    last = (date.fromisoformat(end["date"]) + timedelta(days=7)).isoformat() if end else "9999-12-31"
    return bool(((p["date"] > offer["date"]) & (p["date"] <= last)).any())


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
    when, price = outcome["date"], outcome["price"]
    if outcome["status"] == "paid":
        proceeds = costs.tender_proceeds(float(price), prereg.SHARES)
    else:
        after = closes[closes.index > when]
        if after.empty and not price:
            return dict(status="open")
        when, price = (after.index[0], after.iloc[0]) if len(after) else (when, price)
        proceeds = costs.sell_proceeds(float(price), prereg.SHARES) - prereg.FEE_USD
    net = proceeds - entry["cost"] - costs.cash_drag(entry["cost"], entry["date"], when)
    return dict(status=outcome["status"], exit_date=when, exit_price=float(price), net_usd=net, net_pct=net / entry["cost"])


def simulate(offers: pd.DataFrame, terms: pd.DataFrame, outcomes: pd.DataFrame, prices: pd.DataFrame) -> list[dict]:
    first = entry_terms(terms, outcomes)
    ended = {r["accession"]: r for r in latest(outcomes).to_dict("records")} if len(outcomes) else {}
    rows = []
    for o in offers.to_dict("records"):
        t, end = first.get(o["accession"]), ended.get(o["accession"])
        if ineligible(o, t) or split_during(o, t, prices, end):
            continue
        closes = closes_for(o, t, prices)
        for arm in ARMS:
            e = find_entry(closes, o["date"], t, arm, end["date"] if end else "9999-12-31")
            if e is None:
                continue
            x = settle(e, end, closes)
            rows.append(dict(date=e["date"], accession=o["accession"], ticker=ticker(o, t), arm=arm, shares=prereg.SHARES,
                             entry_close=round(e["close"], 6), cost_usd=round(e["cost"], 2), assumed_price=round(e["target"], 4),
                             expected_net_usd=round(e["expected"], 2), status=x["status"], exit_date=x.get("exit_date", ""),
                             exit_price=x.get("exit_price", ""), net_usd=round(x["net_usd"], 2) if "net_usd" in x else "",
                             net_pct=round(x["net_pct"], 6) if "net_pct" in x else ""))
    return rows

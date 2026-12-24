"""Cost model (sources in PREREG.md). Every figure is on the expensive side."""
from __future__ import annotations

from datetime import date

from strategies.oddlot import prereg


def slippage(price: float) -> float:
    return max(prereg.SLIPPAGE_MIN_USD, prereg.SLIPPAGE_PCT * price)


def buy_cost(close: float, shares: int) -> float:
    return shares * (close + slippage(close))


def sell_proceeds(close: float, shares: int) -> float:
    return shares * (close - slippage(close))


def tender_proceeds(price: float, shares: int) -> float:
    return shares * price - prereg.FEE_USD


def cash_drag(cost: float, start: str, end: str) -> float:
    """Interest forgone from purchase until the cash is back."""
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + prereg.PAYMENT_DAYS
    return cost * prereg.CASH_RATE * days / 365

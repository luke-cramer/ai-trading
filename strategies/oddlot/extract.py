"""Pull offer terms and results out of filing text with fixed patterns. Anything ambiguous returns None and goes to a human."""
from __future__ import annotations

import html
import re
from datetime import datetime

MONEY = r"(?:U\.?S\.?)?\s?\$\s?([\d,]+(?:\.\d+)?)"
DATE = r"((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4})"

RANGES = (
    re.compile(rf"not (?:greater|more) than {MONEY}(?: per \w+)?,? (?:nor|and not|or) less than {MONEY}", re.I),
    re.compile(rf"not less than {MONEY}(?: per \w+)?,? (?:nor|and not|or) (?:greater|more) than {MONEY}", re.I),
)
FIXED = re.compile(rf"(?:at a|for a|at the) (?:fixed )?(?:cash )?(?:purchase )?price (?:of|equal to) {MONEY}(?: net)? per", re.I)
EXPIRY = re.compile(rf"\bexpires? (?:at|on|one minute|,).{{0,90}}?{DATE}", re.I)
ODD_LOT = re.compile(r"odd lots?\b", re.I)
PRIORITY = re.compile(r"(?:not (?:be )?subject to proration|without proration|priority|first,? (?:from )?all)", re.I)
NO_PRIORITY = re.compile(
    r"\b(?:no|not give any|not provide(?: any)?|not receive(?: any)?|without) (?:odd lot )?(?:priority|preference|preferential)"
    r"|odd lots?\W+(?:\w+ ){0,6}(?:will|are|shall) (?:also )?(?:be )?(?:subject to proration|prorated)"
    r"|(?:not|nor) (?:be )?exempt(?:ed)? from proration", re.I)
HELD_SINCE = re.compile(rf"(?:odd lots?|fewer than 100)[^.]{{0,200}}?as of (?:the close of business on )?{DATE}", re.I)
PAID = re.compile(rf"(?:accepted for (?:purchase|payment)|has purchased|will purchase|purchased).{{0,300}}?price of {MONEY}", re.I)
FINAL = re.compile(r"final results", re.I)
TERMINATED = re.compile(r"(?:has|have) (?:terminated|withdrawn) the (?:tender )?offer|(?:tender )?offer (?:has been|was) (?:terminated|withdrawn)", re.I)
NAV_PRICED = re.compile(r"\d(?:\.\d+)?% of (?:the )?(?:\w+'s )?(?:net asset value|NAV)", re.I)
COMMON = re.compile(r"common stock|common shares|ordinary shares|american depositary", re.I)
PREFERRED = re.compile(r"preferred (?:stock|shares)", re.I)
TITLE_CHARS = 6000   # the cover page names the security sought
NEAR = 400   # characters around "odd lot" searched for the priority language


def plain(raw: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"\s+", " ", text.replace("“", '"').replace("”", '"').replace("’", "'"))


def _money(s: str) -> float:
    return float(s.replace(",", ""))


def _single(values: list):
    """The value only when every match agrees."""
    return values[0] if values and len(set(values)) == 1 else None


def _iso(s: str) -> str:
    return datetime.strptime(s, "%B %d, %Y").strftime("%Y-%m-%d")


def odd_lot_priority(text: str) -> bool | None:
    near = [text[max(0, m.start() - NEAR):m.end() + NEAR] for m in ODD_LOT.finditer(text)]
    if not near:
        return False
    if any(NO_PRIORITY.search(n) for n in near):
        return None
    return True if any(PRIORITY.search(n) for n in near) else None


def security(text: str) -> str | None:
    head = text[:TITLE_CHARS]
    if PREFERRED.search(head):
        return None
    return "common" if COMMON.search(head) else None


def terms(raw: str, filed: str) -> dict:
    """security, kind, price_low, price_high, expires, odd_lot, held_since. Missing or conflicting fields are None."""
    text = plain(raw)
    ranges = [tuple(sorted((_money(a), _money(b)))) for p in RANGES for a, b in p.findall(text)]
    fixed = [_money(x) for x in FIXED.findall(text)]
    span, price = _single(ranges), _single(fixed)
    if NAV_PRICED.search(text[:TITLE_CHARS]):
        kind, low, high = "nav", None, None
    elif ranges:
        kind, low, high = ("dutch", *span) if span else (None, None, None)
    else:
        kind, low, high = ("fixed", price, price) if price else (None, None, None)
    dates = [_iso(d) for d in EXPIRY.findall(text)]
    expires = _single([d for d in dates if d > filed])
    held = [d for d in map(_iso, HELD_SINCE.findall(text)) if not expires or d < expires]
    return dict(security=security(text), kind=kind, price_low=low, price_high=high, expires=expires,
                odd_lot=odd_lot_priority(text), held_since=min(held) if held else "")


def outcome(raw: str) -> dict | None:
    """Status and price from a final-results or termination amendment, else None."""
    text = plain(raw)
    if FINAL.search(text):
        price = _single([_money(x) for x in PAID.findall(text)])
        return dict(status="paid", price=price) if price else None
    return dict(status="terminated", price=None) if TERMINATED.search(text) else None

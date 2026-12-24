"""Pull offer terms and results out of filing text. A wrong value is worse than none, so any doubt returns None for a person."""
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
LOOSE_RANGE = re.compile(rf"(?:between|from) {MONEY}(?: per \w+)? (?:and|to) {MONEY}", re.I)
FIXED = re.compile(rf"(?:at a|for a|at the) (?:fixed )?(?:cash )?(?:purchase )?price (?:of|equal to) {MONEY}(?: net)? per", re.I)
PER_SHARE = re.compile(rf"{MONEY}(?: net)? per (?:share|ordinary share|common share|ADS)", re.I)
# Par values and market quotes in the introduction are not offer prices.
NOT_OFFER_PRICE = re.compile(r"par value(?: of)? \$[\d.,]+ per share|(?:closing|last|reported)[^$]{0,200}\$[\d.,]+ per share", re.I)
EXPIRY = re.compile(rf"\bexpires? (?:at|on|one minute|,).{{0,90}}?{DATE}", re.I)
ODD_LOT = re.compile(r"odd[- ]lots?\b|(?:fewer|less) than (?:100|one hundred) shares", re.I)
PRIORITY = re.compile(r"not (?:be )?subject to proration|without proration|(?:before|prior to) (?:any )?proration|(?:purchased?|accepted|buy) first"
                      r"|first,? (?:from )?all", re.I)
NO_PRIORITY = re.compile(
    r"\b(?:no|not|nor|neither|never|without)\b(?:\W+\w+){0,6}?\W+(?:priority|preference|preferential|exempt\w*)"
    r"|(?:odd[- ]lots?|(?:fewer|less) than 100 shares)\W+(?:\w+\W+){0,8}?(?:subject to|will be|are|be) (?:pro[- ]?ration|prorated)", re.I)
# Standard wording that limits a priority that does exist.
BENIGN = re.compile(r"not qualify for this (?:priority|preference)|because of the odd[- ]lot priority", re.I)
HELD = re.compile(rf"\b(?:as of|since|on or before|prior to|at) (?:the )?(?:close of business )?(?:on )?{DATE}", re.I)
FINAL = re.compile(r"final results", re.I)
NOT_FINAL = re.compile(r"preliminary|(?:will|to|expects? to|intends? to) (?:be )?announced?|(?:has|have|been|hereby) (?:been )?extend(?:s|ed)", re.I)
ENDED = re.compile(r"(?:has|have) (?:terminated|withdrawn)|termination of the (?:tender )?offer|offer (?:has been|was) (?:terminated|withdrawn)", re.I)
NAV_PRICED = re.compile(r"\d(?:\.\d+)?% of (?:the )?(?:\w+'s )?(?:net asset value|NAV)", re.I)
COMMON = re.compile(r"common stock|common shares|ordinary shares|american depositary", re.I)
PREFERRED = re.compile(r"preferred (?:stock|shares)", re.I)
COVER = 6000    # characters of cover page that name the security sought
HEAD = 14000    # cover plus introduction, where the offer price is stated; later prices may be old deals or examples
NEAR = 400      # characters around an odd-lot mention searched for priority and holding dates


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


def _near_odd_lots(text: str) -> list[str]:
    return [text[max(0, m.start() - NEAR):m.end() + NEAR] for m in ODD_LOT.finditer(text)]


def odd_lot_priority(text: str) -> bool | None:
    near = _near_odd_lots(text)
    if not near:
        return False
    if any(NO_PRIORITY.search(BENIGN.sub(" ", n)) for n in near):
        return None
    return True if any(PRIORITY.search(n) for n in near) else None


def held_since(text: str, expires: str | None) -> str | None:
    """'' when no date before expiry sits near the odd-lot wording; None when one does, because its meaning needs reading."""
    dates = [_iso(d) for n in _near_odd_lots(text) for d in HELD.findall(n)]
    return None if any(not expires or d < expires for d in dates) else ""


def security(text: str) -> str | None:
    cover = text[:COVER]
    if PREFERRED.search(cover):
        return None
    return "common" if COMMON.search(cover) else None


def _price(text: str) -> tuple[str | None, float | None, float | None]:
    head = text[:HEAD]
    if NAV_PRICED.search(head[:COVER]):
        return "nav", None, None
    ranges = [tuple(sorted((_money(a), _money(b)))) for p in RANGES for a, b in p.findall(head)]
    if ranges:
        span = _single(ranges)
        return ("dutch", *span) if span else (None, None, None)
    price = _single([_money(x) for x in FIXED.findall(head)])
    if price is None or LOOSE_RANGE.search(head) or any(_money(x) != price for x in PER_SHARE.findall(NOT_OFFER_PRICE.sub(" ", head))):
        return None, None, None
    return "fixed", price, price


def terms(raw: str, filed: str) -> dict:
    """security, kind, price_low, price_high, expires, odd_lot, held_since. Missing or doubtful fields are None."""
    text = plain(raw)
    kind, low, high = _price(text)
    expires = _single([d for d in map(_iso, EXPIRY.findall(text)) if d > filed])
    return dict(security=security(text), kind=kind, price_low=low, price_high=high, expires=expires,
                odd_lot=odd_lot_priority(text), held_since=held_since(text, expires))


def result(raw: str, low: float | None, high: float | None) -> tuple[str, float | None]:
    """('paid', price), ('nothing', None), or ('check', None) for anything that may be a result but is not beyond doubt."""
    text = plain(raw)
    if not FINAL.search(text):
        return ("check" if ENDED.search(text) else "nothing"), None
    price = _single([_money(x) for x in PER_SHARE.findall(NOT_OFFER_PRICE.sub(" ", text))])
    sure = price is not None and low is not None and low <= price <= high and not NOT_FINAL.search(text) and not ENDED.search(text)
    return ("paid", price) if sure else ("check", None)

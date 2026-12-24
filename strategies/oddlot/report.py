"""Recompute the paper ledger, write reports/oddlot/latest.md, and post only when something changed.
Without posting nothing is written either, so a look on a laptop cannot swallow an alert."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from harness import alerts
from harness.clock import iso, now
from harness.stats import newey_west_mean, probabilistic_sharpe
from strategies.oddlot import ingest, paper, prereg
from strategies.oddlot import tables as T

REPORT = Path("reports/oddlot/latest.md")
VERDICT_PREFIX = "**Verdict:** "


def load() -> dict[str, pd.DataFrame]:
    return dict(offers=T.OFFERS.read(), terms=T.TERMS.read(), outcomes=T.OUTCOMES.read(), prices=T.PRICES.read())


def gaps(d: dict[str, pd.DataFrame], ledger: list[dict], at: datetime) -> list[tuple[dict, str]]:
    """Records a person has to complete. Unfilled losers would flatter the result, so these block a verdict."""
    first = paper.entry_terms(d["terms"], d["outcomes"])
    ended = {r["accession"]: r for r in paper.latest(d["outcomes"]).to_dict("records")} if len(d["outcomes"]) else {}
    entered = {r["accession"] for r in ledger}
    waiting = {r["accession"] for r in ledger if r["arm"] == "worst" and r["status"] == "open"}
    today, overdue = at.strftime("%Y-%m-%d"), (at - timedelta(days=prereg.OVERDUE_DAYS)).strftime("%Y-%m-%d")
    out = []
    for o in d["offers"].to_dict("records"):
        t, end = first.get(o["accession"]), ended.get(o["accession"])
        why = paper.ineligible(o, t)
        if why == "needs terms":
            out.append((o, why))
        if why or paper.split_during(o, t, d["prices"], end):
            continue
        closes = paper.closes_for(o, t, d["prices"])
        seen = closes.index[-1] if len(closes) else o["date"]
        last = min(paper.last_entry_date(t["expires"]), end["date"] if end else "9999-12-31", overdue)
        if o["accession"] not in entered and seen < last and last > o["date"] and today > o["date"]:
            out.append((o, "closes missing"))
        if o["accession"] in waiting and end and end["date"] < overdue:
            out.append((o, "terminated, no later close"))
        if o["accession"] in waiting and not end and t["expires"] < overdue:
            out.append((o, "result overdue"))
    return out


def evaluation(d: dict[str, pd.DataFrame], ledger: list[dict], at: datetime) -> dict:
    """Primary arm, offers filed since registration. Frozen at the decision point, so later data cannot move a verdict."""
    filed = d["offers"].set_index("accession")["date"].to_dict() if len(d["offers"]) else {}
    rows = [r for r in ledger if r["arm"] == "worst" and filed[r["accession"]] >= prereg.REGISTERED]
    done = sorted((r for r in rows if r["status"] != "open" and r["exit_date"] <= prereg.DECIDE_BY), key=lambda r: (r["exit_date"], r["accession"]))
    done = done[:prereg.DECIDE_AT_RESOLVED]
    end = done[-1]["exit_date"] if len(done) == prereg.DECIDE_AT_RESOLVED else min(prereg.DECIDE_BY, at.strftime("%Y-%m-%d"))
    years = max((date.fromisoformat(end) - date.fromisoformat(prereg.REGISTERED)).days, 1) / 365
    nets = [r["net_usd"] for r in done]
    mean, nw, _ = newey_west_mean(nets, prereg.NW_LAGS)
    se = max(nw, float(np.std(nets, ddof=1)) / math.sqrt(len(nets))) if len(nets) > 1 else math.nan
    return dict(entries=len(rows), early_entries=sum(r["date"] <= prereg.EARLY_CHECK for r in rows), resolved=len(done),
                mean_net=mean, low_95=mean - prereg.T_CRIT * se, share_positive=sum(n > 0 for n in nets) / len(nets) if nets else math.nan,
                total_net=sum(nets), net_per_year=sum(nets) / years, psr=probabilistic_sharpe(nets)[1],
                gaps=sum(prereg.REGISTERED <= o["date"] <= end for o, _ in gaps(d, ledger, at)), accessions=[r["accession"] for r in done])


def _money(v) -> str:
    return "" if v == "" else f"{float(v):,.2f}"


def final_verdict(ev: dict, at: datetime) -> str:
    """The stored verdict once there is one, otherwise today's."""
    stored = T.VERDICTS.read()
    return stored.iloc[0]["verdict"] if len(stored) else prereg.verdict(ev, at.strftime("%Y-%m-%d"))


def _store_verdict(verdict: str, ev: dict, at: datetime) -> None:
    if verdict.startswith(prereg.FINAL) and not len(T.VERDICTS.read()):
        T.VERDICTS.append([{k: ev[k] for k in ("resolved", "mean_net", "low_95", "share_positive", "net_per_year", "psr")}
                           | dict(date=at.strftime("%Y-%m-%d"), verdict=verdict, accessions=" ".join(ev["accessions"]), recorded_at=iso(at))])


def _status(o: dict, t: dict | None, entered: set, ended: set, split: bool, today: str) -> str:
    why = paper.ineligible(o, t)
    if why:
        return why
    if split:
        return "left out: share split during the offer"
    if o["accession"] in entered:
        return "paper position"
    closed = o["accession"] in ended or today > paper.last_entry_date(t["expires"])
    return "no entry: never cheap enough in time" if closed else "watching: not cheap enough yet"


def render(d: dict[str, pd.DataFrame], ledger: list[dict], ev: dict, verdict: str, todo: list, unread: list, at: datetime) -> str:
    first = paper.entry_terms(d["terms"], d["outcomes"])
    last = {r["accession"]: r for r in paper.latest(d["outcomes"]).to_dict("records")} if len(d["outcomes"]) else {}
    entered = {r["accession"] for r in ledger if r["arm"] == "worst"}
    ended = set(d["outcomes"]["accession"])
    na = lambda v, f: "n/a" if v != v else format(v, f)
    out = [f"# Odd-lot tender paper report, {iso(at)}", "", f"{VERDICT_PREFIX}{verdict}", "",
           "Paper only. Rules and criteria: `strategies/oddlot/PREREG.md`.", "",
           f"## Registered test (offers filed from {prereg.REGISTERED})", "",
           f"- Entries: {ev['entries']}, resolved: {ev['resolved']}",
           f"- Mean net per offer: ${na(ev['mean_net'], ',.2f')}, 95% lower bound ${na(ev['low_95'], ',.2f')}",
           f"- Offers with a profit: {na(ev['share_positive'], '.0%')}, total net ${ev['total_net']:,.2f}", "",
           "## Needs a person", ""]
    out += [f"- {o['ticker']} filed {o['date']}: {why}. [{o['accession']}]({o['url']})" for o, why in todo]
    out += [f"- {a['ticker']} amendment of {a['date']}: check for a result. [{a['accession']}]({a['url']})" for a in unread]
    out += [] if todo or unread else ["Nothing."]
    out += ["", "## Paper positions", "",
           "`worst` assumes the lowest price in the range and is the registered test. `mid` is descriptive only.", "",
           "| Entry | Ticker | Arm | Close | Cost | Expected net | Status | Net |", "|---|---|---|---|---|---|---|---|"]
    out += [f"| {r['date']} | {r['ticker']} | {r['arm']} | {r['entry_close']} | {_money(r['cost_usd'])} | {_money(r['expected_net_usd'])} | {r['status']} | {_money(r['net_usd'])} |"
            for r in sorted(ledger, key=lambda r: (r["date"], r["ticker"], r["arm"]), reverse=True)]
    out += ["", "## Offers", "", "| Filed | Ticker | Price | Expires | Status | Filing |", "|---|---|---|---|---|---|"]
    for o in sorted(d["offers"].to_dict("records"), key=lambda o: o["date"], reverse=True):
        t = first.get(o["accession"])
        span = "" if not t or not t["price_low"] else t["price_low"] if t["price_low"] == t["price_high"] else f"{t['price_low']} to {t['price_high']}"
        out.append(f"| {o['date']} | {o['ticker']} | {span} | {t['expires'] if t else ''} | {_status(o, t, entered, ended, bool(t) and paper.split_during(o, t, d["prices"], last.get(o["accession"])), iso(at)[:10])} | [{o['accession']}]({o['url']}) |")
    return "\n".join(out) + "\n"


def previous_verdict() -> str:
    if not REPORT.exists():
        return ""
    return next((x.removeprefix(VERDICT_PREFIX) for x in REPORT.read_text().splitlines() if x.startswith(VERDICT_PREFIX)), "")


def run(at: datetime | None = None, post: bool = True) -> Path:
    at = at or now()
    d = load()
    before = {(r["accession"], r["arm"]): r["status"] for r in T.LEDGER.read().to_dict("records")}
    ledger = paper.simulate(**d)
    ev, todo = evaluation(d, ledger, at), gaps(d, ledger, at)
    unread = ingest.unread_amendments(at)
    verdict = final_verdict(ev, at)
    text = render(d, ledger, ev, verdict, todo, unread, at)
    if not post:
        print(text)
        return REPORT
    changed = [r for r in ledger if r["arm"] == "worst" and before.get((r["accession"], "worst")) != r["status"]]
    was = previous_verdict()
    T.LEDGER.replace([r | dict(computed_at=iso(at)) for r in ledger])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text)
    _store_verdict(verdict, ev, at)
    for r in changed:
        alerts.send(f"oddlot paper: {r['ticker']} {r['status']}, cost ${r['cost_usd']:,.2f}, "
                    + (f"expected net ${r['expected_net_usd']:,.2f}" if r["status"] == "open" else f"net ${r['net_usd']:,.2f}"))
    # A final verdict repeats every Monday until the build is closed: carry's KILL went unread for six weeks.
    if verdict != was or (verdict.startswith(prereg.FINAL) and at.weekday() == 0):
        alerts.send(f"oddlot verdict: {verdict}", level="warn" if verdict.startswith(prereg.FINAL) else "info")
    if todo and at.weekday() == 0:
        alerts.send("oddlot: records to complete:\n" + "\n".join(f"{o['ticker']} {o['accession']} {why}" for o, why in todo), level="warn")
    return REPORT

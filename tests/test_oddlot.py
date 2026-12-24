import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from strategies.oddlot import costs, edgar, extract, ingest, paper, prereg, report
from strategies.oddlot import tables as T

AT = datetime(2027, 3, 1, 22, tzinfo=timezone.utc)
ACC = "0000000001-27-000001"
OFFER = dict(date="2027-01-04", accession=ACC, cik="1", name="Acme", ticker="ACME", tickers="ACME", exchange="NYSE", domicile="DE",
             url="u", first_seen="x")
TERMS = dict(date="2027-01-04", accession=ACC, security="common", kind="dutch", price_low="10", price_high="12", expires="2027-02-02",
             odd_lot="1", held_since="", source="manual", source_url="u", note="", recorded_at="2027-01-05T00:00:00Z")


def _closes(values, start="2027-01-04"):
    return pd.DataFrame(dict(date=pd.bdate_range(start, periods=len(values)).strftime("%Y-%m-%d"), ticker="ACME",
                             close=[str(v) for v in values], fetched_at="x"))


def _outcome(**kw):
    return dict(date="2027-02-04", accession=ACC, status="paid", price="10", source="manual", source_url="u", recorded_at="z") | kw


def _data(closes, terms=(TERMS,), outcomes=(), offer=OFFER):
    return dict(offers=pd.DataFrame([offer]), terms=pd.DataFrame(list(terms), columns=T.TERMS.columns),
                outcomes=pd.DataFrame(list(outcomes), columns=T.OUTCOMES.columns), prices=closes)


def _worst(d):
    return [r for r in paper.simulate(**d) if r["arm"] == "worst"]


# ---------- costs ----------

def test_costs_are_worked_by_hand():
    assert costs.buy_cost(10, 99) == pytest.approx(99 * 10.05)          # 0.5% slippage
    assert costs.buy_cost(0.5, 99) == pytest.approx(99 * 0.51)          # one-cent floor
    assert costs.tender_proceeds(11, 99) == pytest.approx(99 * 11 - 38)
    assert costs.cash_drag(1000, "2027-01-01", "2027-01-31") == pytest.approx(1000 * 0.04 * 44 / 365)


# ---------- entry ----------

def test_filing_day_close_is_never_used():
    r = _worst(_data(_closes([5, 9, 9])))[0]
    assert r["date"] == "2027-01-05" and r["entry_close"] == 9


def test_waits_for_a_close_that_clears_the_minimum_profit():
    r = _worst(_data(_closes([9.9, 9.9, 9.8, 9.0])))[0]
    assert r["date"] == "2027-01-07"


def test_no_entry_inside_the_cutoff_or_after_a_result_notice():
    late = [9.95] * 17 + [8] * 5                    # first cheap close is 2027-01-27, after the 01-26 cutoff
    assert _worst(_data(_closes(late))) == []
    cheap_after_notice = _closes([9.95, 9.95, 9.95, 5, 5])
    assert _worst(_data(cheap_after_notice, outcomes=[_outcome(date="2027-01-06", status="terminated", price="")])) == []


def test_worst_arm_uses_the_low_end_and_mid_the_middle():
    rows = {r["arm"]: r for r in paper.simulate(**_data(_closes([9, 9, 9])))}
    assert rows["worst"]["assumed_price"] == 10 and rows["mid"]["assumed_price"] == 11


def test_position_above_the_cost_cap_is_skipped():
    assert _worst(_data(_closes([150, 150]), terms=[TERMS | dict(price_low="200", price_high="200", kind="fixed")])) == []


# ---------- exit ----------

def test_paid_offer_settles_at_the_paid_price():
    r = _worst(_data(_closes([9, 9, 9]), outcomes=[_outcome(price="11")]))[0]
    cost = 99 * 9.045
    assert r["status"] == "paid"
    assert r["net_usd"] == pytest.approx(99 * 11 - 38 - cost - cost * 0.04 * (30 + 14) / 365, abs=0.01)


def test_terminated_offer_sells_at_the_next_close_and_stays_open_until_there_is_one():
    ended = _outcome(date="2027-01-06", status="terminated", price="")
    assert _worst(_data(_closes([9, 9, 9]), outcomes=[ended]))[0]["status"] == "open"
    r = _worst(_data(_closes([9, 9, 9, 6]), outcomes=[ended]))[0]
    assert r["exit_date"] == "2027-01-07" and r["exit_price"] == 6 and r["net_usd"] < -290


# ---------- eligibility ----------

@pytest.mark.parametrize("change,why", [
    (dict(security="preferred"), "not common equity: preferred"), (dict(kind="nav"), "price type: nav"),
    (dict(odd_lot="0"), "no odd-lot priority"), (dict(held_since="2026-12-01"), "odd lots must be held since 2026-12-01"),
    (dict(expires=""), "needs terms"), (dict(price_low=""), "needs terms"), ({}, "")])
def test_eligibility(change, why):
    assert paper.ineligible(OFFER, TERMS | change) == why


def test_foreign_issuers_are_out_before_anyone_fills_in_terms():
    assert paper.ineligible(OFFER | dict(domicile="L3"), None).startswith("not a US issuer")


def test_entry_keeps_first_terms_unless_a_row_is_marked_correction():
    raised = TERMS | dict(price_low="15", recorded_at="2027-01-20T00:00:00Z", note="amended")
    fixed = raised | dict(note="correction: typo")
    assert paper.entry_terms(pd.DataFrame([TERMS, raised]))["price_low"].tolist() == ["10"]
    assert paper.entry_terms(pd.DataFrame([TERMS, fixed]))["price_low"].tolist() == ["15"]


# ---------- parsing ----------

DUTCH = ('Offer to purchase up to $80,000,000 of its Common Stock at a price not less than $9.95 nor greater than $10.95 per share. '
         'The offer will expire at 5:00 P.M., New York City time, on January 19, 2027, unless extended. ')
ODD = 'Holders of “odd lots” of fewer than 100 shares who tender all of them will be purchased first, without proration. '


def test_dutch_offer_terms():
    assert extract.terms(f"<p>{DUTCH}</p><b>{ODD}</b>", "2026-12-18") == dict(
        security="common", kind="dutch", price_low=9.95, price_high=10.95, expires="2027-01-19", odd_lot=True, held_since="")


def test_required_holding_date_is_caught_but_expiry_date_is_not_one():
    held = ODD + 'An odd lot holder must own fewer than 100 shares as of the close of business on September 22, 2026 and tender all.'
    assert extract.terms(DUTCH + held, "2026-12-18")["held_since"] == "2026-09-22"
    assert extract.terms(DUTCH + ODD + "An odd lot holder is one who owns fewer than 100 shares as of January 19, 2027.", "2026-12-18")["held_since"] == ""


def test_ambiguity_goes_to_a_person():
    assert extract.odd_lot_priority("There is no odd lot priority in the offer.") is None
    assert extract.odd_lot_priority("Odd lots will be subject to proration like all other shares. Purchased first in priority.") is None
    assert extract.odd_lot_priority("We buy shares pro rata.") is False
    two = DUTCH + "at a price not less than $8.00 nor greater than $9.00 per share. " + ODD
    assert not ingest.complete(extract.terms(two, "2026-12-18"))


def test_nav_priced_fund_is_complete_but_out():
    t = extract.terms("The Fund offers to purchase its common shares at 98% of net asset value. " + DUTCH[90:] + ODD, "2026-12-18")
    assert t["kind"] == "nav" and ingest.complete(t)


def test_outcomes():
    assert extract.outcome("Final results: the Company accepted for purchase 1,000 shares at a purchase price of $10.25 per share.") == dict(status="paid", price=10.25)
    assert extract.outcome("The Company has terminated the Offer.")["status"] == "terminated"
    assert extract.outcome("The Company has extended the Offer.") is None


# ---------- EDGAR ----------

def test_search_hits_and_domicile_fallback():
    body = json.dumps(dict(hits=dict(total=dict(value=1), hits=[dict(_source=dict(
        adsh="a", form="SC TO-I", file_date="2026-12-14", ciks=["1"], display_names=["Bark, Inc.  (BARK, BARK-WT)  (CIK 0000000001)"]))]))).encode()
    hits, total = edgar.parse_hits(body)
    assert total == 1 and hits[0]["name"] == "Bark, Inc." and hits[0]["tickers"] == ["BARK", "BARK-WT"]
    assert edgar.domicile(dict(stateOfIncorporation="", addresses=dict(business=dict(stateOrCountry="NY")))) == "NY"
    assert edgar.domicile({}) == ""


# ---------- evaluation ----------

def _ledger(nets, status="paid"):
    return [dict(date="2027-02-01", accession=str(i), ticker="X", arm="worst", status=status, net_usd=n,
                 exit_date=(pd.Timestamp("2027-03-01") + pd.Timedelta(days=20 * i)).strftime("%Y-%m-%d")) for i, n in enumerate(nets)]


def _eval(ledger, at=AT, filed="2027-01-04"):
    d = _data(_closes([9]), terms=[]) | dict(offers=pd.DataFrame([OFFER | dict(accession=r["accession"], domicile="L3", date=filed) for r in ledger]))
    return report.evaluation(d, ledger, at)


def test_verdict_goes_only_on_steady_profit():
    good = _eval(_ledger(list(np.tile([60, 80, 70], 5))))
    assert prereg.verdict(good, "2028-03-01").startswith("GO")
    assert prereg.verdict(_eval(_ledger([900] + [-5] * 14)), "2028-03-01").startswith("KILL")
    assert prereg.verdict(_eval(_ledger([70, 80])), "2027-04-01").startswith("not yet")


def test_verdict_is_frozen_after_the_fifteenth_result():
    nets = list(np.tile([60, 80, 70], 5))
    a, b = _eval(_ledger(nets)), _eval(_ledger(nets + [-900] * 5))
    assert a["mean_net"] == b["mean_net"] and b["resolved"] == 15


def test_offers_before_registration_never_count():
    assert _eval(_ledger([70] * 15), filed="2026-12-18")["entries"] == 0


def test_too_few_entries_kills_and_gaps_hold():
    few = _eval(_ledger([70, 80]))
    assert prereg.verdict(few, "2027-12-31").startswith("KILL")
    assert prereg.verdict(few | dict(gaps=1), "2028-12-31").startswith("on hold")


def test_gaps_list_missing_terms_closes_and_results():
    why = lambda d: [w for _, w in report.gaps(d, paper.simulate(**d), datetime(2027, 4, 1, tzinfo=timezone.utc))]
    assert why(_data(_closes([9]), terms=[])) == ["needs terms"]
    assert why(_data(_closes([9])[:0])) == ["no closes stored"]
    assert why(_data(_closes([9, 9, 9]))) == ["result overdue"]
    assert why(_data(_closes([9, 9, 9]), outcomes=[_outcome()])) == []


# ---------- end to end ----------

@pytest.fixture
def store(tmp_path, monkeypatch):
    for t in (T.OFFERS, T.AMENDMENTS, T.TERMS, T.OUTCOMES, T.PRICES, T.LEDGER):
        monkeypatch.setattr(t, "dir", tmp_path / t.dir.name)
    monkeypatch.setattr(report, "REPORT", tmp_path / "latest.md")
    sent = []
    monkeypatch.setattr(report.alerts, "send", lambda text, level="info": sent.append(text))
    hit = dict(accession=ACC, form="SC TO-I", date="2027-01-04", cik="1", name="Acme", tickers=["ACME"])
    sub = dict(tickers=["ACME"], exchanges=["NYSE"], stateOfIncorporation="DE",
               filings=dict(recent=dict(form=["SC TO-I/A"], filingDate=["2027-02-04"], accessionNumber=["amend-1"])))
    docs = {ACC: DUTCH.replace("January 19", "February 2") + ODD, "amend-1": "Final results. It accepted for purchase 10 shares at a price of $10.50 per share."}
    monkeypatch.setattr(ingest.edgar, "search", lambda *a: [hit])
    monkeypatch.setattr(ingest.edgar, "submissions", lambda *a: sub)
    monkeypatch.setattr(ingest.edgar, "filing_text", lambda url, at: docs[url.rsplit("/", 1)[-1].removesuffix(".txt")])
    monkeypatch.setattr(ingest.prices, "fetch", lambda *a: _closes([9, 9, 9]).to_dict("records"))
    return sent


def test_pipeline_is_idempotent_and_reaches_a_settled_trade(store, monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "test")
    first, second = ingest.run(at=AT), ingest.run(at=AT)
    assert first["new"] == ["ACME 2027-01-04"] and first["needs_terms"] == [] and first["errors"] == []
    assert second["new"] == [] and second["closes"] == 0
    assert [len(t.read()) for t in (T.OFFERS, T.TERMS, T.AMENDMENTS, T.OUTCOMES)] == [1, 1, 1, 1]
    report.run(at=AT)
    ledger = T.LEDGER.read()
    assert ledger[ledger["arm"] == "worst"]["status"].tolist() == ["paid"]
    n = len(store)
    report.run(at=AT)
    assert len(store) == n      # nothing changed, nothing posted
    assert "Nothing." in report.REPORT.read_text()


def test_without_a_declared_contact_offers_wait_for_a_person(store, monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    s = ingest.run(at=AT)
    assert len(s["needs_terms"]) == 1 and len(s["check_amendments"]) == 1 and len(T.TERMS.read()) == 0

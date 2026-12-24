# Pre-registration — Build #2, hypothesis H2: BTC cash-and-carry on Coinbase Derivatives

**CLOSED 2026-12-23 · never registered, never approved.** Kept as a record. An informational check on the H1 dataset
gave a mean of -0.70 pp against the +2 pp hurdle, so it was dropped along with H1.

**Original draft status: not yet registered.** On registration this line becomes "Version 1 · registered YYYY-MM-DD (UTC)".
Changing anything below after that date requires a "Version 2" section with the reason; the original stays.

This is the second pre-registered trial on the build #2 dataset. The first is `PREREG.md` (H1). Both are
evaluated with a deflated Sharpe ratio for **N = 2 trials**.

## Why this exists, and what was seen before writing it

H1's first seven days (2026-09-04 → 2026-09-10) showed BIP funding at 4–5% APR against a BIT front-month
basis of 6–8% APR: the dated future, not the perp, carried the premium. This file was written after seeing
that. To keep the test honest, **those seven days are disclosed here and excluded from H2's evaluation
window**; H2 counts complete days from 2026-09-11 (UTC) onward only. Nothing about H1 changes.

## Hypothesis

H2: On Coinbase Derivatives (CDE), the annualized basis of the nano BTC dated future (BIT front month) over
spot exceeds the 4-week Treasury bill rate by at least 2 percentage points per year **after costs and after
the extra capital the short leg ties up**, persistently over 60 complete days.

Null: the net excess is ≤ 2 pp, or not distinguishable from zero, or positive on fewer than 60% of days.

Pre-registered prediction, stated so it can be wrong: at the basis seen during the disclosed week (6–8%
APR) the metric below is −0.4 to +0.6 pp. **H2 passes only if the front-month basis averages ≥ ~10% APR
over the window** (break-even arithmetic in "Definitions"). The base case is KILL.

## Universe

- Long leg: spot BTC. Measurement uses the same index as H1 (the perp's `index_price`, MarketVector Coinbase
  BRR). Any real position would be IBKR spot BTC (Paxos/Zero Hash custody) or a spot ETF; both are
  outside this measurement and outside the clearinghouse.
- Short leg: nearest `BIT-*-CDE` expiry with ≥ 7 days to expiry (identical roll rule to H1, so the two
  hypotheses share one `basis_apr` column and no new parameter is introduced).
- Risk-free: 4-week Treasury bill coupon-equivalent rate, the `rf_apr` column already stored.
- ETH is logged but not part of H2. No other symbol is evaluated.

## Data sources

All already ingested for H1; nothing new is fetched. See `PREREG.md` for the source table and evidence grades.

## Definitions (fixed)

- `basis_apr(d)`: as in H1. Mean over hours of ln(F/S) / T, F = BIT front mid, S = perp index price.
- `rf_apr(d)`: 4-week bill rate for day d (carried forward over weekends, as today).
- `cost_drag_h2`, annualized on one leg's notional, from `costs.py`:
  - spot round trip **36 bps** (IBKR 0.18%/side, verified: research/crypto-us-venues.md §2 table), bought
    once and held, amortized over 365 days → **0.36% APR**;
  - dated leg: the H1 dated-leg round trip ($0.10 exchange + $0.30 broker per side, 2 ticks slippage per
    side, verified/assumption as in H1), rolled every 30 days → **1.58% APR** at $77k BTC;
  - total **≈ 1.94% APR**. Recomputed daily at the day's spot close, same as H1.
- `capital_ratio` = **1.40**: full spot notional (1.00) plus short-future initial margin (**0.25**,
  assumption: CME micro BTC maintenance is 22–24% of notional, verified in research/crypto-us-venues.md
  §2; CDE/Nodal's BIT margin was not retrievable and is [unconfirmed]) plus a variation-margin buffer
  (**0.15**, assumption: survives a 15% adverse move between top-ups). Margin and buffer cash are assumed
  to earn **zero**, conservatively.
- `carry_net_h2(d)` = (`basis_apr(d)` − `cost_drag_h2`) / `capital_ratio` − `rf_apr(d)`.
  This is the annualized excess return on total capital over just holding bills.
  Break-even for +2 pp at rf = 3.72%: basis_apr ≥ 1.40 × (0.02 + 0.0372) + 0.0194 = **9.95%**.
  Break-even for +1 pp: **8.55%**.
- A day is **complete** with ≥ 20 of 24 basis hours (same `hours_observed` rule as H1).

## Evaluation (one look, at the decision date)

- Window: 60 complete days counted from 2026-09-11 (UTC). If more than 20% of expected hours are missing
  at day 60, extend to 90 before deciding. No intermediate decision; the daily report is monitoring.
- Statistic: mean of `carry_net_h2` over complete days with a Newey-West (Bartlett, 5 lags) standard error;
  fraction of days with `carry_net_h2 > 0`; probabilistic Sharpe ratio of the daily series against SR* = 0,
  then the deflated Sharpe ratio for N = 2 trials (H1 and H2). H1's evaluation is deflated the same way from
  the date this file is registered; that makes H1 stricter, not looser, and changes no H1 parameter.
- **GO** (proceed to a *paper* phase 2 design) requires all of: mean net ≥ 2 pp, NW 95% CI lower bound > 0,
  ≥ 60% of days positive, DSR > 0.95.
- **KILL** otherwise: publish the dataset, do not trade, close H2.
- No parameter in this file changes after the first out-of-sample look.

## Diagnostic logged but not load-bearing: is the BIT premium real?

CME's same-expiry BTC future, sampled by the existing Yahoo cross-check, has shown a basis near zero on days
when BIT showed 6–8%. The two are sampled at different times of day, so the gap may be timing. The report
will log the median (BIT basis − CME basis) over the window using the BIT hour nearest the CME close.
A persistent gap ≥ 3 pp at matched stamps means one of: the CDE premium is real and venue-specific (that is
the edge), or the BIT mid is not executable at size (there is no trade). Either way it goes in the decision
write-up as context. It gates nothing.

## Capital and leverage

Phase 1 (this file): zero capital, no accounts touched, no orders of any kind.
Any phase 2 must be fully collateralized: spot bought with cash, short future's notional ≤ the spot held,
margin posted in cash. 1x. No leverage, ever.

## Known limitations recorded up front

- The next-month BIT contract is nearly empty until it becomes front (Oct-26 OI 355 on 2026-09-10). Every
  monthly roll crosses a thin book; the 2-tick slippage assumption may be optimistic there.
- Long spot (property) against a short §1256 future is a mixed straddle for tax; §1092/§1256(d) apply and
  need a practitioner before any real size (research/crypto-us-venues.md §4). H1's structure avoids this.
- The spot leg cannot be cross-margined with the Nodal-cleared short; a 10% BTC rally is a 10% variation
  call on the short with no offset. The 0.15 buffer is the modeling of that; it is not a guarantee.
- The index used for `basis_apr` is CDE's; IBKR spot fills would be at Paxos/Zero Hash prices. The
  difference is basis risk on entry and exit only, not on carry, and is not modeled.
- Front-month basis annualized from 7–30 days to expiry is noisy day to day; the Newey-West error is the
  intended handling, not a fix.

## Changelog

- Draft written 2026-09-10 after seeing 7 days of H1 data (disclosed above). Not yet registered.

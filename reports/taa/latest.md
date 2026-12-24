# TAA paper report — 2026-12-24 (computed 2026-12-24T01:56:25Z)

Long-only HAA-Balanced rotation, paper only, no leverage. Rules and criteria: `strategies/taa/PREREG.md` v1.

## Latest signal (2026-11-30) — canary RISK-OFF

| symbol | momentum | weight |
|---|---|---|
| BIL | +1.69% | 100% |
| DBC | +3.12% | 0% |
| VNQ | +2.52% | 0% |
| SPY | -0.36% | 0% |
| IWM | -0.74% | 0% |
| IEF | -0.85% | 0% |
| TIP | -1.21% | 0% |
| VEA | -1.36% | 0% |
| TLT | -2.02% | 0% |
| VWO | -3.46% | 0% |

## Forward paper record (from PREREG PAPER_START, $10000 notional)

- 2026-10-01 → 2026-12-22: NAV $9,687.20, 2 complete months
- CAGR -12.9% vs 60/40 -6.6%; max drawdown -9.1% vs -6.1%
- Monthly excess vs 60/40: n/a (need ≥3 months)

### Last rebalance 2026-12-01

| symbol | weight | price | shares | traded | cost |
|---|---|---|---|---|---|
| BIL | 100% | 91.07 | 106.1262 | +9,665.09 | 4.83 |
| DBC | 0% | 29.92 | 0.0000 | -2,308.67 | 1.15 |
| IWM | 0% | 274.41 | 0.0000 | -2,472.18 | 1.24 |
| SPY | 0% | 736.65 | 0.0000 | -2,461.20 | 1.23 |
| VEA | 0% | 67.61 | 0.0000 | -2,432.70 | 1.22 |

## Pre-registered criteria

- [ ] forward record: 2/36 months
- [x] drawdown within envelope: forward -9.1% vs limit -18.2%
- [ ] not underperforming 60/40 without drawdown benefit: CAGR gap -6.3%
- [ ] verdict: not yet — keep paper trading

## Implementation-check backtest (reference only, not a selection step)

- 2008-06-02 → 2026-09-30: CAGR +9.1%, max drawdown -14.6%, vol +11.1%; 60/40 CAGR +8.5%, max drawdown -30.4%
- Monthly excess vs 60/40 +0.0% ± +0.2%, PSR 0.56

Data: 8533 trading days, 10 symbols, newest close 2026-12-22.

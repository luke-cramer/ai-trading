# Parked ideas

Not on the build order (carry → TAA → xs_gbm). Each entry records what was checked so it isn't re-researched.

## Reddit crowd sentiment (parked 2026-10-06)

**Idea:** LLM extracts ticker + direction from r/wallstreetbets / r/stocks posts, aggregate daily, test whether
consensus predicts 1–20 day returns. Evolved from "trade on aggregate live-trader / streamer calls".

**Prior evidence (REPORT.md):** copy trading is a do-not-build; LLM sentiment is real but small (~3.3%/yr, decaying,
small caps); crowd positioning tends to be contrarian at extremes. Best fit is as a feature in build #4, not a standalone bot.

**Data check (no returns looked at):**
- Streams: no reliable timestamped history (Twitch VODs expire), heavy transcription, ToS issues. Dropped.
- Arctic Shift API: ~2–3 req/min under load; Jan 2021 WSB fails with "Timeout. Maybe slow down a bit". Not a backtest source.
- WSB 2019-06-04 14–20 UTC: 69 posts, 35 not removed, 1 cashtag post. Pre-2020 signal is thin.
- Bulk history needs the Arctic Shift per-subreddit dumps (size unchecked, likely GBs; needs Luke's OK to download).

**To revive:** TAA running unattended first; PREREG before any return look; confirm LLM extraction stays $0.

## Review of the original ideas (2026-12-23)

- **#2 carry:** dead. It was ranked on a 44-hour sample, and 105 days of data reversed the sign.
- **#1 TAA:** no evidence of an edge. HAA vs 60/40 by period, from the frozen backtest (these slices are descriptive only):

  | Period | Months | HAA CAGR | 60/40 CAGR | HAA max DD | 60/40 max DD | Excess per year, t |
  |---|---|---|---|---|---|---|
  | 2008-2009 | 18 | 9.2% | -0.6% | -8.6% | -24.6% | +9.3 pp, 0.64 |
  | 2010 to Jan 2023 | 157 | 8.9% | 9.0% | -11.3% | -20.4% | -0.1 pp, -0.05 |
  | Since publication, Feb 2023 on | 47 | 9.0% | 11.0% | -7.7% | -7.3% | -1.8 pp, -0.44 |

  Drawdowns use month-end values. Tracking error is about 10%, so detecting a 2 pp edge takes about 200 years. The
  36-month forward test cannot settle it. Turnover is about 7x NAV a year, which hurts in a taxable account.
- **#4 GBM + LLM features:** the most crowded problem on the list, with the worst data at $0. REPORT.md itself expects a flat result.
- **Shared flaw:** the ranking favoured famous, scalable effects. A small account's advantage is in trades too small for funds.

## Odd-lot tender offers (checked 2026-12-23, no returns looked at)

**Picked by Luke and built 2026-12-23:** `strategies/oddlot/`, rules in its `PREREG.md`.

**Idea:** some issuer buybacks accept holders of fewer than 100 shares in full while larger holders are prorated.
Track every such offer from EDGAR, extract the terms, and paper-trade a 99-share position.

- EDGAR full-text search is free and needs no key. Issuers with an exchange ticker matching the search: 13 (2023), 11 (2024), 11 (2025),
  18 (2026 to 12-23). This is an upper bound: the filings were not read, and some are preferred stock or lack the priority.
- Risks: Dutch auctions can clear low, offers get cancelled or amended, and some brokers charge or miss deadlines.
- Capacity is 99 shares per offer, so profit is small by construction. No recent rigorous return study was found.

## Kalshi calibration (checked 2026-12-23, no returns looked at)

**Idea:** log prices and LLM forecasts on fast-resolving contracts, and test whether resting orders on favourites beat fees.

- The public API works without a key but rate-limits (HTTP 429). A partial scan returned 84,502 open markets. Among those resolving within
  30 days, median spreads were about 10c in Financials, Economics and Entertainment and 5c in Politics and Sports.
- Bürgi, Deng and Whelan (CESifo 12122, data to April 2025): makers buying at 50c or more earned 1.9% after fees; takers averaged
  -31%. That counts filled orders only, and the authors see some evidence of the bias shrinking.
- TimeSeek (arXiv 2604.04220): all ten LLMs scored worse than the market price overall. Some did better early in a market's life.
- Open questions: maker fill rates, state-level legality, LLM cost at $0.

## Smaller ones (checked 2026-12-23)

- **SPACs below trust value:** 147 matching proxy filings in 2026. No free data on the discount to trust found yet. Likely close to a T-bill return.
- **Reverse-split round-ups:** 313 matching 8-Ks in 2026. Gains are one share at a time and broker handling varies. High effort.
- **Closed-end fund discounts:** free prices and NAVs work on Yahoo for the funds tried. The one small-investor study read
  (Reichert and Timmons, 1998) found costs and taxes removed the gain. Not recommended.

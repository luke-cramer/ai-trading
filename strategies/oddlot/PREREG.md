# Pre-registration: odd-lot tender offers

**Version 1, registered 2026-12-24 (UTC), before any price or result was fetched by this build.**
A change below needs a "Version 2" section with the reason. The original stays.

## Hypothesis

H1: When a US company offers to buy back its own listed common stock and accepts holders of fewer than 100 shares in
full, buying 99 shares after the filing and tendering all of them earns at least $25 per offer after conservative costs.

Null: the profit is not above zero, or qualifying offers are too rare to matter.

Why it could exist: SEC Rule 13e-4(f)(3)(i) lets the issuer take small holders ahead of everyone else, and 99 shares is
too small for a fund. Why it may not: the market closes the gap within a day, or auctions clear at the low end.

## What was seen before registering

- A deck, "Odd Lot Portfolio", reporting positive average returns for 2010 to 2018. Its method is unclear.
- A blog headline claiming about $145 on the 2026 OPTU offer. A blog post putting WebMD's premium at about 1%.
- The terms of 25 offers from 2025-12-22 to 2026-12-18. In 2026, 13 offers for listed common stock had the priority.
- Results of many 2026 offers appeared in research agents' searches. They were not passed on and shaped no rule here.

Because of this, **offers filed before 2026-12-24 never count**. They may be run as a shakedown and are labelled as such.

## Universe

An offer qualifies when all of these hold:

- Form SC TO-I found by EDGAR full-text search for "odd lots", "odd lot" or "fewer than 100 shares".
- The issuer has a ticker on NYSE, Nasdaq, NYSE American, NYSE Arca or Cboe BZX, and is incorporated in a US state or DC.
  Where EDGAR leaves the state of incorporation blank, the business address decides.
- The security sought is common stock. Preferred stock, notes and exchange offers are out.
- The price is fixed or a Dutch auction range, in cash. Offers priced off net asset value are out.
- Holders of fewer than 100 shares are accepted before proration, with no required holding date before expiry.

## Trading rule (fixed)

- **Assumed price:** the fixed price, or the **lowest** price of the range.
- **Entry:** the first daily close strictly after the filing date, and at least 7 calendar days before the first stated
  expiry and no later than a result notice, where the expected net profit is at least $20 and at least 1% of cost.
  One entry per offer. Maximum cost $10,000.
- **Size:** 99 shares, fully paid. No leverage, no options, no shorting.
- **Exit, offer completed:** 99 shares at the price paid. **Exit, offer terminated:** the first close after the notice.
- Entry uses the terms as first filed. A row marked `correction` may fix a parsing or typing error, only from the
  original offer document and only before the result is known.
- A second arm, `mid`, assumes the middle of the range. It is descriptive and cannot trigger a GO.

## Costs

| Item | Value | Source |
|---|---|---|
| Voluntary offer fee | $38 per offer | E*Trade's published fee, the highest found. Fidelity, IBKR and Robinhood list $0 |
| Slippage | larger of 0.5% and $0.01 per share, each way | assumption |
| Tied-up cash | 4% a year until 14 days after expiry or notice | near the 4-week bill rate logged by build #2; Fidelity says 7 to 10 business days to payment |
| Tax | not modelled | tendering every share is normally a sale under section 302(b)(3) |

## Evaluation

Only the `worst` arm and offers filed on or after 2026-12-24 count.

- **Early check, 2027-12-31:** fewer than 3 entries is a KILL.
- **Decision:** at 15 resolved entries, or on 2028-12-31, whichever comes first. One look, frozen at that point.
- **GO** needs all of: at least 8 resolved, mean net at least $25, mean minus 2.36 standard errors above 0, at least 80%
  profitable, at least $300 net a year, probabilistic Sharpe ratio at least 0.95.
- **KILL** otherwise. The standard error is the larger of the plain one and Newey-West with 1 lag. One trial, so the
  deflated Sharpe ratio equals the probabilistic one.
- **On hold:** no verdict while an offer in the window lacks terms, closes, or a result 30 days after expiry. Unfilled
  losers would flatter the result.
- A GO leads to a review with Luke. It does not permit real money.
- The verdict is posted when it changes. A GO or KILL is repeated every Monday until the build is closed.

## Known limits

- The result will be small: 99 shares cap the profit, and on 2026 terms about 8 offers a year fit the
  universe before the profit test. That is why the test runs two years.
- Few offers means weak statistics. The dollar and hit-rate tests carry most of the weight.
- Paper cannot test the broker. A missed odd-lot instruction would leave the shares prorated.
- An offer the parser cannot read waits for a person. Reports list these so they are not dropped silently.

# Version 2, 2026-12-24, before any price was fetched

An independent review of the code found cases Version 1 left open. No threshold changed. Offers filed from 2026-12-24
still count, because none had been found, priced or entered when this was written.

- **Terminated offers** pay the $38 fee as well. If the stock never trades again, a person records the sale price and source.
- **Splits:** an offer with a share split between filing and exit is left out and listed as such.
- **Ticker:** when an issuer lists several securities, a person confirms the common share's ticker.
- **Corrections** recorded after the result are ignored.
- **Automatic results** count only when a final-results filing dated on or after the first stated expiry gives one
  price per share inside the offer range and the issuer has no other recent offer. Everything else, including every
  termination, goes to a person.
- **On hold** also covers a terminated offer with no later close and the early check. Only offers filed up to the
  decision point can hold a verdict.
- **The first GO or KILL is stored** with its statistics and never recomputed.

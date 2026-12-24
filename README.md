# ai-trading

Personal trading research harness. Phase 1 (`REPORT.md`) ranked 20 strategy × market combinations and
picked three parallel builds. Phase 2 builds them one at a time on a shared harness.

| Build | Status | What it does |
|---|---|---|
| Odd-lot tender tracker | **running, paper (2026-12-24)** | Finds company buybacks that accept holders of under 100 shares in full, and paper-trades 99 shares of each. Rules in `strategies/oddlot/PREREG.md`. |
| #2 Crypto carry measurement | **closed: KILL (2026-12-23)** | Logged Coinbase Derivatives hourly funding vs the same venue's dated-future basis. Net spread was -2.4 pp over the 60-day decision window against a +2 pp hurdle. Dataset kept in `data/carry/`; result in `strategies/carry/PREREG.md`. |
| #1 ETF dual-momentum / TAA | **built, schedule off** | HAA-Balanced monthly rotation (8 offensive ETFs, IEF/BIL defensive, TIP canary), $10k paper ledger, pre-registered in `strategies/taa/PREREG.md`. Never ran unattended; review in `IDEAS.md`. |
| #4 Cross-sectional GBM + LLM features | not started | Daily ranking of liquid US names, forward-only, paper first. |

Paper and logging only. No live brokerage, no real money, no leverage.

## How it runs

GitHub Actions runs the jobs, cron-job.org triggers them, the repo is the database.

- `oddlot-daily` finds new tender offers on EDGAR, reads terms and results, pulls closes, updates the paper ledger and
  `reports/oddlot/latest.md`. It posts new offers, entries, results, anything a person must fill in, and the verdict.
  Missed days heal themselves: search looks back 21 days and closes backfill.

**`carry-ingest` and `carry-report` have been disabled since 2026-12-23.** Re-enable with `gh workflow enable <name>`.

- `carry-ingest` ran every 15 minutes (dispatched by cron-job.org, see below). It pulls all sources, appends deduped rows under
  `data/carry/`, gzips the raw responses under `data/raw/carry/`, fails loudly if the newest funding print is
  more than 3 hours old, and commits.
- `carry-report` ran daily at 00:25 UTC (17:25 Pacific). It recomputes `data/carry/daily/`, writes
  `reports/carry/YYYY-MM-DD.md` (also `latest.md`), posts a one-line summary to the webhook, and commits.
- `taa-daily` (build #1) runs weekdays at 22:45 UTC after the NY close once enabled: pulls closes, recomputes
  signals and the paper NAV, writes `reports/taa/latest.md`, posts to the webhook only on rebalance days.
- `tests` runs pytest on every code push.

Any failure posts to the webhook and shows up in the Actions tab. A missed hour is a permanent gap
(the venue publishes no history), which is why ingest runs so often.

### External scheduler and a dead man's switch

GitHub's `schedule:` trigger is best-effort and here it fired about 7 times a day against 144 slots, with
the daily report landing 4.5 h late. It was removed on 2026-09-10; workflows are `workflow_dispatch` only.

1. **cron-job.org** (free) dispatches the workflows through the GitHub API. Setup:
   - Token: <https://github.com/settings/personal-access-tokens/new>. Name `carry-dispatch`, expiration
     1 year, Repository access → *Only select repositories* → `ai-trading`, Repository permissions →
     *Actions: Read and write*. Copy it; it lives only in cron-job.org.
   - One cronjob, timezone **UTC**, method **POST**, body `{"ref":"main"}`, headers
     `Accept: application/vnd.github+json` and `Authorization: Bearer <token>`:

     | Title | URL | Schedule (UTC) |
     |---|---|---|
     | oddlot-daily | `https://api.github.com/repos/luke-cramer/ai-trading/actions/workflows/oddlot-daily.yml/dispatches` | 00:25 daily |

   - A test run returns HTTP 204 (empty body) and a `workflow_dispatch` run appears in the Actions tab.
     Duplicate runs are harmless: rows dedupe on timestamp and the concurrency group serializes commits.
   - Calendar the token expiry. When it lapses nothing runs, and only healthchecks will tell you.
   - Status: jobs 8426776 and 8426809 ran 2026-09-10 to 2026-12-23. Their workflows are disabled. Switch 8426776 off and point 8426809
     at `oddlot-daily.yml`; the saved token keeps working. Token `carry-dispatch` expires 2027-09-10.
     The cron-job.org URL field ignores browser autofill: click it and type. Test run is on the job edit page.
2. **healthchecks.io** (free) as a dead man's switch. `oddlot-daily` pings a URL after every success;
   if a day passes without one, healthchecks messages you. This is what catches
   scheduler silence, which the in-job stale check cannot. Setup: create a check with period 1 day,
   grace 6 hours, add your Slack (or email) integration, then set the ping URL as the repo secret
   `HEALTHCHECK_URL`.

## Run locally

```bash
python3 -m venv .venv && .venv/bin/pip install pandas numpy pytest
.venv/bin/python -m pytest -q
.venv/bin/python -m strategies.oddlot ingest
.venv/bin/python -m strategies.oddlot report --no-post
.venv/bin/python -m strategies.oddlot replay
.venv/bin/python -m strategies.oddlot terms --help     # fill in an offer by hand
.venv/bin/python -m strategies.oddlot outcome --help   # record how an offer ended
.venv/bin/python -m strategies.oddlot seen <accession>  # amendment read, no result in it
.venv/bin/python -m strategies.carry ingest
.venv/bin/python -m strategies.carry report --no-post
.venv/bin/python -m strategies.carry replay
.venv/bin/python -m strategies.carry status
.venv/bin/python -m strategies.taa ingest --full     # first run: full ETF history (needs TIINGO_TOKEN or a laptop IP for Yahoo)
.venv/bin/python -m strategies.taa report --no-post  # signals, paper ledger, NAV, reports/taa/latest.md
.venv/bin/python -m strategies.taa replay            # evaluation + pre-registered criteria
```

Copy `.env.example` to `.env` and export `ALERT_WEBHOOK_URL` to test alerts locally.

### Laptop backup writer (optional)

A third writer if you want one. `bin/carry-local.sh` runs the same ingest from this
checkout and pushes; rows dedupe on timestamp, so two writers are safe. Install it as a user launchd job
(runs at :22 and :52 while the laptop is awake):

```bash
cp launchd/com.lukecramer.carry-ingest.plist ~/Library/LaunchAgents/ && launchctl load ~/Library/LaunchAgents/com.lukecramer.carry-ingest.plist
```

Remove with `launchctl unload` on the same path. Log: `reports/carry-local.log` (gitignored).

## What to watch

- `reports/oddlot/latest.md`: verdict, paper positions, and a "Needs a person" list. An empty list means nothing to do.
- `reports/carry/latest.md`: latest complete day, running mean net spread with a Newey-West 95% CI, hours
  missing, and the kill/go criteria checklist from `strategies/carry/PREREG.md`.
- The webhook channel: one summary line per day, plus any failure or stale-data alert.
- The Actions tab if the channel goes quiet for a day.
- healthchecks.io will message you if the daily job stops, once its secret is set.

Carry is closed, so its report no longer updates.

## What you must do manually

1. **Set the webhook secret** in the repo (Settings → Secrets → Actions → `ALERT_WEBHOOK_URL`), a Slack or
   Discord incoming-webhook URL. Until then alerts print into the workflow log only.
2. **Set the healthchecks secret** `HEALTHCHECK_URL` as described above. (cron-job.org dispatcher: done 2026-09-10.)
3. The repo is public: never commit `.env`, tokens, or account details. Secrets live in GitHub settings only.
4. **Set `SEC_USER_AGENT`**, for example `Name email@example.com`. The SEC refuses scripts that do not declare a contact.
   Without it, offers are found but you fill in terms by hand.
5. **Set `TIINGO_TOKEN`** for prices. Free account at <https://www.tiingo.com>, copy the API token, add it as
   repo secret `TIINGO_TOKEN`. Yahoo returns 429 to GitHub runner IPs, so without it the odd-lot job gets no closes and `taa-daily` fails.
6. Later builds will need accounts (Alpaca paper for #1 and #4). Nothing here needs one.

## Data sources

| Table | Source | Cadence |
|---|---|---|
| `oddlot/offers`, `oddlot/amendments` | SEC EDGAR full-text search and company submissions API (free, no key) | daily |
| `oddlot/terms`, `oddlot/outcomes` | SEC filing text, or filled in by hand | per offer |
| `oddlot/prices` | Tiingo; Yahoo on a laptop | daily |
| `oddlot/ledger` | derived paper trades | replayable |
| `funding` | Coinbase Advanced Trade public products endpoint (all CDE perpetual-style futures) | hourly |
| `dated` | same endpoint, BIT/ET dated futures | hourly |
| `spot` | Coinbase Exchange ticker BTC-USD, ETH-USD | hourly |
| `cboe` | Cboe continuous-futures funding CSV (cross-check) | daily |
| `treasury` | Treasury daily bill rates (4-week coupon equivalent = risk-free) | daily |
| `cme` | CME BTC monthly closes via Yahoo Finance (unofficial, cross-check only) | daily |
| `daily` | derived: funding APR, front-month basis APR, gross and net spread, cross-checks | daily, replayable |
| `taa/prices`, `taa/events` | Tiingo daily prices API (primary, free token); Yahoo chart API (laptop fallback) | daily |
| `taa/signals`, `taa/ledger`, `taa/nav` | derived: month-end momentum and weights, paper fills, daily NAV vs 60/40 and SPY | replayable |

cmegroup.com itself blocks automation and its terms prohibit it; it is not used.

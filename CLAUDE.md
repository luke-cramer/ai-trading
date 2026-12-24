# ai-trading — project instructions

Personal research harness for the three builds ranked in `REPORT.md` (phase-1 research spike; its
conclusions were re-opened by Luke on 2026-12-23, see `IDEAS.md`). Goals: learn, run a real system, small chance of modest profit.
Build complexity is free (built with Claude); recurring cost, capital at risk, and babysitting time are not.

## Hard rules (override everything else)

- **Paper / logging only.** Nothing touches a live brokerage or real money until Luke says so in a later
  session. **No leverage anywhere in the design, ever** (any future position must be fully collateralized at 1x).
- **Never handle secrets.** Tell Luke which env vars / repo secrets to set. `.env` is gitignored; keep `.env.example` current.
- **Build one thing to "running unattended" before touching the next.** #2 carry is closed (KILL, 2026-12-23). Odd-lot tenders is the active build (Luke's pick, 2026-12-23).
- **Commit small logical batches straight to `main`.** No PRs. Data commits come from the `carry-bot` workflows.
- **Scheduled jobs are idempotent**, store UTC, dedupe by timestamp, backfill what sources allow on restart. Gaps are recorded, never interpolated.
- **Small logged data (CSV) is committed** so the dataset survives. Raw I/O of every automated run is gzipped under `data/raw/`.
- **Tests for cost models and signal logic; a replay mode** so the pipeline can be checked against stored history.
- **Pre-registration before the first backtest/report** (`strategies/<name>/PREREG.md`): hypothesis, universe,
  costs with sources, evaluation, kill criteria. No parameter changes after the first out-of-sample look.
  Evaluation is forward-only with Newey-West errors and PSR/deflated Sharpe.
- **$0/mo recurring.** Ask before any paid tier or API. Verify live that a source is free and reachable before designing around it.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install pandas numpy pytest   # once
.venv/bin/python -m pytest -q
.venv/bin/python -m strategies.carry ingest        # pull all sources once (idempotent)
.venv/bin/python -m strategies.carry report        # recompute daily table, write reports/carry/, post summary
.venv/bin/python -m strategies.carry report --no-post
.venv/bin/python -m strategies.carry check-stale   # exit 1 + alert if newest funding print > 3h old
.venv/bin/python -m strategies.carry replay        # recompute daily table from stored CSVs, print stats
.venv/bin/python -m strategies.carry status        # row counts and newest timestamps
.venv/bin/python -m strategies.oddlot ingest       # new tender offers, terms, amendments, closes (idempotent)
.venv/bin/python -m strategies.oddlot terms|outcome|seen --help  # fill in by hand what the parser could not read
.venv/bin/python -m strategies.oddlot report       # paper ledger, verdict, reports/oddlot/; posts on changes
.venv/bin/python -m strategies.oddlot replay       # evaluation + verdict from stored CSVs
.venv/bin/python -m strategies.taa ingest [--full] # ETF closes/dividends (Tiingo if TIINGO_TOKEN set, else Yahoo)
.venv/bin/python -m strategies.taa report          # signals, paper ledger, NAV, reports/taa/; posts on rebalance days
.venv/bin/python -m strategies.taa replay          # evaluation + PREREG criteria
```

Env: `ALERT_WEBHOOK_URL` (Slack or Discord incoming webhook; unset → alerts print to stderr), `TIINGO_TOKEN` (build #1 prices),
`HEALTHCHECK_URL` (workflow heartbeat), `SEC_USER_AGENT` (contact the SEC requires before it serves filing documents).
Local timezone is America/Los_Angeles; everything stored is UTC.

## Layout

```
harness/            shared, strategy-agnostic: clock (UTC), http (retries), rawlog (gz raw I/O),
                    storage (month-partitioned CSV tables deduped on key), alerts (one webhook)
strategies/carry/   build #2: tables.py (schemas) → ingest.py → signal.py (daily spread) → report.py
                    costs.py (cost model), prereg.py + PREREG.md (frozen evaluation), check.py (stale)
strategies/taa/     build #1: tables → ingest (Tiingo/Yahoo) → signal (HAA) → paper (fills, NAV) → report; PREREG.md
strategies/oddlot/  active: edgar (search, filings) → extract (terms, results) → paper (rules) → report; prereg.py + PREREG.md
strategies/xs_gbm/  build #4 (not started)
data/carry/<table>/YYYY-MM.csv   committed datasets      data/raw/carry/YYYY/MM/DD/   gz raw responses
reports/carry/YYYY-MM-DD.md      daily reports (+ latest.md)
.github/workflows/  carry-ingest, carry-report (both disabled 2026-12-23), taa-daily (no scheduler yet), oddlot-daily: all workflow_dispatch only; tests
bin/carry-local.sh  laptop backup writer (launchd/ has the plist); same store, dedupes with the GHA job
research/           phase-1 corpus (read-only)
```

Every build follows the same shape: ingestion → signal → paper/live execution → nightly report, with
`harness.storage.Table` for data and `harness.alerts.send` for anything a human should see.

## Conventions

- Python 3.12, stdlib HTTP, pandas only for analysis. Keep dependencies minimal.
- Table first column is the UTC timestamp/date used for month partitioning; `key` columns define dedupe.
- Cross-check sources (Yahoo/CME, Cboe) never fail a run; primary sources (CDE, spot) do.
- Comments: one line, only for a non-obvious *why*. Sources for cost assumptions go in PREREG.md.
- Workflows push data with `git pull --rebase` + retry under the `carry-data` concurrency group.

## Data-source status (verified 2026-09-04)

- Coinbase Advanced Trade public products endpoint: free, no key, gives hourly funding + dated futures. Primary.
- SEC: `efts.sec.gov` search and `data.sec.gov` work with a generic client name. `www.sec.gov/Archives` returns 403 without a
  declared contact, which is Luke's to set (`SEC_USER_AGENT`). Never fake a browser there. (2026-12-23)
- cmegroup.com: blocks scripts and its terms prohibit automation. Never scrape it. CME closes come from Yahoo (unofficial, cross-check only).
- Coinbase funding-history web page: 403 to scripts. We build our own history; outages lose hours permanently.
- Yahoo Finance chart API: works from a laptop, returns 429 to GitHub runner IPs. Tiingo (free token) is build #1's primary.
- GitHub `schedule:` is best-effort (~7 fires/day of 144 here) and was removed 2026-09-10. Never add it back; every
  workflow is `workflow_dispatch` only, fired by cron-job.org (Luke's account) and watched by the healthchecks heartbeat in README.

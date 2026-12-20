# Tickerman: notes for Claude

Tickerman is Muku's personal stock-research website, built in the style of StockNest. It is for personal use only and runs on free tiers. Two Claude accounts work on this repo. **Pull before you start, push small commits often, and keep this file current** (update "Status" when you finish something).

## Workflow between the two accounts
- Run `git pull --rebase origin main` first. Commit straight to `main` in small commits, then push with `git pull -q --rebase origin main && git push origin HEAD:main`. Each push deploys through the Deploy Hook workflow (see below).
- Before starting a feature, check "In progress" below. Claim it by editing this file and pushing that change first, so the other account doesn't build the same thing.
- Commit author: `-c user.name="Muku" -c user.email="31735733+Mukundhan1@users.noreply.github.com"`. Don't put model names in commits.
- Deploys: Vercel Hobby blocks git deploys of commits whose author isn't on the Vercel project (the Claude sessions' `Mukundhan1` identity and the nightly bot). Muku chose a Deploy Hook: `.github/workflows/deploy.yml` deploys every push to main through it (repo secret `VERCEL_DEPLOY_HOOK`), and the nightly workflow calls it too. On Dec 20 2026 Muku made the repo **public** (private repos had run out of free Actions minutes, and public repos also aren't blocked by Hobby's author check). So never commit secrets or personal data. Older blocked entries still show in Vercel; ignore them. Trigger a deploy by hand with `gh api -X POST repos/mukundhanraj/Tickerman/actions/workflows/deploy.yml/dispatches -f ref=main`.

## Muku's rules
- Use free data sources only and stay on free tiers (Vercel Hobby, Upstash free). Personal use only.
- The product is called **Tickerman** everywhere in the UI. Keep the env names `GAINS_*` and the localStorage keys `gains.*` on purpose, because Muku's settings and saved data depend on them.
- Every release zip carries its version in the filename (`Tickerman-website-vX.Y.zip`), and the `VERSION` file is bumped to match. Zips and a source copy go in Muku's project files, not in the repo.
- It should feel like a website, not a desktop app.
- Muku often writes by voice, so wording can be garbled. Read for intent.
- Read and write files with `encoding="utf-8"` (Windows mojibake bit us before).

## Architecture
- **Backend**: Python standard library only, plus optional `pypdf` in the nightly Action.
  - `app.py` provides `handle(method, path, query, auth_header, cookie, body, ctype)`. It runs as a local server (`python app.py`, also via `Start Tickerman.bat`) and on Vercel through `wsgi.py` and `api/index.py`, with `vercel.json` routing everything to it.
  - `/api/<route>` endpoints come from `@route("group/name")` functions in `sources/*.py`, which are auto-loaded through `core/registry.py`. Copy `sources/_template.py` to add one.
  - `core/http.py` provides `fetch`, `get_json` and `get_text`, with a disk cache under `.cache/` and TTLs `live` (10 minutes), `daily`, `slow` and `forever`. `FetchError` shows the host only: **never leak API keys in errors**.
  - `core/account.py` handles Google sign-in (an ID token checked at tokeninfo), an HMAC `tm_session` cookie, the `ALLOWED_EMAILS` gate, and syncing the `gains.*` localStorage keys to Upstash Redis (or `.cache/accounts.json` locally).
- **Frontend**: vanilla JS, no build step. `web/index.html`, `web/core.js` (path router `Tickerman.page({path,nav,title,render})`, sidebar/nav, `ctx` helpers, account sync), `web/charts.js` (SVG charts), `web/pages/*.js` (stock, compare, screener, supply, calendar, smart, portfolio, account, home) and `web/sections/*.js` (the older research sections). The styling is a dark StockNest-like theme with a light toggle (`web/app.css`).
- **Nightly data**: `.github/workflows/nightly-data.yml` runs `tools/build_market.py`, which builds `data/market.json` (the screener universe), `data/superinvestors_book.json` (13F) and `data/politicians.json` (House PTR PDFs via pypdf), then commits them. The Action needs the repo secret `GAINS_CONTACT_EMAIL`. You can dispatch it with `gh api -X POST repos/mukundhanraj/Tickerman/actions/workflows/nightly-data.yml/dispatches -f ref=main`.
- **Diagnose**: `.github/workflows/diagnose.yml` runs `tools/diagnose.py` on GitHub runners, so you can see real API responses there. Cloud Claude containers usually can't reach SEC, FINRA, Yahoo or FRED.

## Tests
- `python3 tests/test_app.py` runs every route against offline fixtures (`tests/fixtures.py`, `tests/fixtures_v2.py`). It must print ALL PASSED.
- Browser check: run `python3 tests/test_app.py --serve` (port 8765) in one shell, then `node tests/browser_check.js` (Playwright). It must print BROWSER OK.
- When you add a route, add a fixture, a CALLS entry and assertions.

## Env vars (Vercel → Settings → Environment Variables)
- `GAINS_CONTACT_EMAIL`: needed, because SEC returns 403 without a contact in the User-Agent.
- `GAINS_PASSWORD`: optional basic-auth gate.
- `GOOGLE_CLIENT_ID`, `ALLOWED_EMAILS`, `KV_REST_API_URL`, `KV_REST_API_TOKEN` (or `UPSTASH_REDIS_REST_*`), and optional `TICKERMAN_SECRET`: sign-in and sync.
- Optional free keys: `TIINGO_KEY` (prices fallback), `ALPHAVANTAGE_API_KEY` (main analyst source: OVERVIEW target/ratings/ForwardPE plus EARNINGS_ESTIMATES; 25 calls/day, cached 6 h), `FINNHUB_API_KEY` (recommendation trend, news), `FMP_API_KEY` (the free plan returns 402 for most symbols, so it's only a fallback), `FRED_API_KEY` (economic release calendar), and an AI summaries key (see `sources/ai_summary.py`).

## Data source quirks
- SEC: send a User-Agent with a contact email. getcurrent `count` must be 10, 20, 40, 80 or 100. 13F lists come from the browse-edgar getcompany atom feed.
- Prices: Yahoo chart API, then Stooq, then Tiingo. **Never spoof browser headers or use cookie/crumb tricks**: this was refused as access bypass. The same applies to PIB (pib.gov.in returns 403, so the site links to it instead).
- FINRA consolidatedShortInterest: `sortFields` is rejected unless `settlementDate` is filtered. Send compareFilters only and sort locally.
- House PTR PDFs: the built-in parser fails on embedded fonts, so they're parsed with pypdf in the nightly Action.
- stocknest.app's robots.txt disallows Claude, so don't crawl it.
- Yahoo chart: `range=max` silently returns monthly bars. Ask with `period1=0&period2=<tomorrow>&interval=1d` (fixed in v2.5; before that, anything built on daily prices was really using monthly ones).
- FRED's `fredgraph.csv` download answers 403 to datacenter servers after a few calls (seen on GitHub runners, probably Vercel too). With `FRED_API_KEY` set, `macro._fred_raw` uses the official API instead. The yield curve uses the US Treasury's own daily CSV (home.treasury.gov), which needs no key.
- BLS: the `.ics` calendar only covers the current year. The per-release schedule pages (`/schedule/news_release/cpi.htm`, empsit, ppi, jolts, eci) already list next year's dates.
- India UPI category data has no API: it's kept as monthly CSVs in `data/upi_mcc/`.
- Analyst data: FMP's free plan returns HTTP 402 for most tickers (seen for LLY), and Yahoo quoteSummary needs a crumb/cookie (not allowed), so Alpha Vantage EARNINGS_ESTIMATES (still free, 1 request a second) gives forward EPS and P/E. Its OVERVIEW (targets, rating counts) answered "premium endpoint" on Dec 20 2026. Ratings come from Finnhub recommendation trends. No free price-target source is known. Diagnose reads the keys from repo secrets of the same names, if Muku adds them.
- Executive-branch trades (`sources/officials.py`): the President's and VP's 278-T reports are linked from whitehouse.gov/disclosures (not in OGE's index, and OGE's database isn't full-text searchable). Cabinet and senior officials come from OGE's `Presiden.nsf/PAS+Index?ReadViewEntries&outputformat=JSON` (categories "Last, First, Dept, Title"; expand with `Start=&Expand=`; links sit in column `$17`). Many of the President's PDFs are image-only scans, so the nightly Action installs tesseract + poppler and OCRs blank pages. OCR'd type words are garbled ("ourchaso" = purchase), and amounts sometimes sit in a separate block per page; names are matched to SEC tickers in `officials.match`. Most of the President's 2025-26 trades are municipal bonds (no ticker).
- Senate: Muku said to skip it for now (eFD needs ticking a terms agreement).
- Earnings call transcripts have no free legitimate source, so link to company IR pages instead.

## Status
Done:
- v2.0: website, stock pages, score, DCF, compare, screener, smart money.
- v2.1: Tickerman rename and UI.
- v2.2: portfolio risk score and forecast.
- v2.3: Google sign-in sync.
- v2.4: Congress trades (the nightly run read 495 House reports with 7,497 trades), FINRA fix, Holdings Trades/Buys/Sells tabs, supply-chain flowchart `/supply/:ticker`.

- v2.5: `sources/markets.py` (markets/overview, markets/yield-curve, stock/technicals, quant/analysis) and `sources/research.py` (stock/news, stock/analyst, calendar/economy). Pages `/markets`, `/quant`, stock tabs Analysts/Technicals/News, and the calendar Economy tab. Analyst data stays off until `FMP_API_KEY`/`FINNHUB_API_KEY` are set; the economic calendar adds FRED releases with `FRED_API_KEY`.

- v2.6: `/politicians` list with search and `/politician/:id` portfolio pages (estimated from trades), all House PTRs from this year and last (nightly, incremental), President/VP/cabinet 278-T trades (the first OCR run read 4,855 of Trump's trades, including ASTS buys and sells), Crypto tab and `/asset/:sym` pages, crypto/indices in the main search.

- v2.7: "Who owns what" (`sources/stakes.py`, `web/pages/owners.js`, `/owners`, `/owners/ipos`, `/owners/investor/:id`, `/owners/company/:q`, plus a holders panel on stock pages). Three layers: 13F books of companies/VC firms in `data/stake_investors.json` (nightly into `data/stakes_book.json`); the hand-checked `data/private_stakes.json` (every entry needs source URL, date and confidence: update it by hand when new stakes are reported); VC portfolio pages (nightly into `data/vc_portfolios.json`, robots.txt checked each run; Founders Fund and Kleiner Perkins disallow, so skipped). a16z and Sequoia pages only expose ~20 featured companies in their HTML. IPO watch matches new S-1/F-1 filings against layers 2 and 3.

In progress: nothing claimed.

Checked live through the Diagnose workflow on Dec 20 2026: news feeds, Fed calendar, BLS schedules, Treasury yield curve, markets, technicals and quant. Not checked yet: FMP and Finnhub, because no key is set yet. If something breaks, add it to `tools/diagnose.py` and run the Diagnose workflow.

Backlog / ideas: free AI summaries (Ollama or Gemini free key), live EU funding calls, alerts.

# Tickerman: notes for Claude

Muku's personal stock-research website (StockNest-style), on free tiers. Two Claude accounts work on this repo.

## Muku's rules
- Free data sources and free tiers only (Vercel Hobby, Upstash free). Personal use only.
- The repo is **public**: never commit API keys, secrets, emails, or personal/portfolio data.
- Release zips carry the version in the filename (`Tickerman-website-vX.Y.zip`); bump `VERSION` to match. Zips and a source copy go in Muku's project files, not the repo.
- Replies about code: return only the diff/code and essential caveats. No intro, no recap, no filler.
- Use Graphify for code lookups when it is loaded. EGM is for design reviews (enabled in `.claude/settings.json`).
- One fresh thread per feature, to save tokens.
- Name: **Tickerman** in the UI. Keep env names `GAINS_*` and localStorage keys `gains.*` (Muku's data depends on them).
- It's a website, not a desktop app. Muku writes by voice, so read for intent.
- Read and write files with `encoding="utf-8"`.
- Never spoof browser headers or use cookie/crumb tricks. Respect robots.txt (don't crawl stocknest.app; Founders Fund and Kleiner Perkins are skipped).
- Senate trades: skipped for now (Muku's call).

## Workflow
- `git pull --rebase origin main` first. Claim a feature under "In progress" and push that before you build it.
- Small commits straight to `main`: `git pull -q --rebase origin main && git push origin HEAD:main`. Each push deploys through `.github/workflows/deploy.yml` (Deploy Hook, secret `VERCEL_DEPLOY_HOOK`).
- Commit author: `-c user.name="Muku" -c user.email="31735733+Mukundhan1@users.noreply.github.com"`. No model names in commits.
- Changes to `.claude/` or plugins go through a PR that Muku approves.
- Update "Status" here when something lands.

## Architecture
- Backend: Python stdlib only (pypdf/tesseract only in the nightly Action). `app.py` `handle(...)` runs locally (`python app.py`) and on Vercel via `wsgi.py`/`api/index.py`/`vercel.json`.
- Routes: `@route("group/name")` in `sources/*.py`, auto-loaded by `core/registry.py`. Copy `sources/_template.py`.
- `core/http.py`: `fetch`/`get_json`/`get_text` return `(content, at)` with a disk cache (`live`, `daily`, `slow`, `forever`). Errors show the host only: never leak keys.
- `core/account.py`: Google sign-in, `tm_session` cookie, `ALLOWED_EMAILS`, sync of `gains.*` keys to Upstash.
- Frontend: vanilla JS, no build. `web/ui.js` (icons, glossary), `web/core.js` (router `Tickerman.page`, `MENU`), `web/charts.js`, `web/pages/*.js`, `web/app.css`.
- Nightly: `.github/workflows/nightly-data.yml` runs `tools/build_market.py` into `data/*.json` (market, 13F books, politicians, stakes, VC portfolios). Dispatch: `gh api -X POST repos/mukundhanraj/Tickerman/actions/workflows/nightly-data.yml/dispatches -f ref=main`.
- Diagnose: `.github/workflows/diagnose.yml` runs `tools/diagnose.py` on GitHub runners. Cloud containers can't reach SEC/FINRA/Yahoo/FRED, so check live APIs this way.

## Tests
- `python3 tests/test_app.py` must print ALL PASSED. New route = fixture + CALLS entry + assertions.
- `python3 tests/test_app.py --serve` (port 8765), then `node tests/browser_check.js` must print BROWSER OK.
- UI changes: follow `docs/DESIGN.md`; after a color change `node tests/contrast_check.js` must print CONTRAST OK.

## Env vars (Vercel)
`GAINS_CONTACT_EMAIL` (required for SEC), `GAINS_PASSWORD`, `GOOGLE_CLIENT_ID`, `ALLOWED_EMAILS`, `KV_REST_API_URL`/`KV_REST_API_TOKEN`, `TICKERMAN_SECRET`. Optional free keys: `TIINGO_KEY`, `ALPHAVANTAGE_API_KEY`, `FINNHUB_API_KEY`, `FMP_API_KEY`, `FRED_API_KEY`.

## Data source quirks
- SEC: a User-Agent with a contact is required. getcurrent `count` must be 10/20/40/80/100. 13F lists come from the browse-edgar getcompany atom.
- SEC frames return the value from the newest filing, which can be a proxy statement with net income in the wrong scale. `market._repair` re-reads those from the 10-K. Screener market caps use the share count on the latest 10-Q/10-K cover (`market.share_count`). Known gap: foreign companies whose US certificate (ADR) stands for several shares (BABA, PDD, ONC) show caps that are too high.
- Yahoo chart: use `period1=0&period2=<tomorrow>&interval=1d` (`range=max` gives monthly bars). Price fallback order: Yahoo, Stooq, Tiingo.
- FINRA short interest: no `sortFields` unless `settlementDate` is filtered; sort locally.
- FRED CSV returns 403 on datacenter IPs; use `FRED_API_KEY`. The yield curve comes from the home.treasury.gov CSV.
- BLS: use the per-release schedule pages (the .ics only covers the current year).
- House PTRs: pypdf in the nightly. Executive 278-T: whitehouse.gov/disclosures (President/VP) and the OGE PAS Index JSON. Scanned PDFs are OCR'd (tesseract 300 dpi `--psm 4`), and names are matched to tickers in `officials.match`.
- Analysts: FMP free returns 402. Alpha Vantage EARNINGS_ESTIMATES is free; OVERVIEW is premium. Ratings come from Finnhub. There is no free price-target source.
- 13F people live in `data/superinvestors.json` (used by Funds & insiders and Smart money; `aka` = search aliases, `about` = note on the fund page, `closed` = note + left out of the nightly book). Some managers still file in thousands; `parse_info_table` detects it.
- 13F: Microsoft/Meta/Apple/Oracle/Comcast file none. `data/private_stakes.json` is hand-checked (source, date and confidence on every entry).
- No free sources: PIB (403, link instead), UPI category data (monthly CSVs in `data/upi_mcc/`), earnings transcripts (link to IR pages).

## Status
Done: v2.0–v2.7 (stock pages/score/DCF/compare/screener, rename + UI, portfolio risk, Google sync, Congress + executive trades, supply chain, markets/quant/analysts/news/economy calendar, crypto, "Who owns what" + IPO watch); Dec 22: Funds & insiders lists and finds famous investors by name.

Smart money > Famous investors: pick a person for a detailed view at `/smart/investors/:cik` (route `smart/investor`, read from the nightly book, no live SEC call except the History button).

Holdings on "Who owns what" and Famous investors link to stock pages: `sources/cusips.py` maps CUSIP to ticker from the SEC fails-to-deliver files, nightly into `data/cusip_tickers.json` (`tools/build_market.py cusips`). ETFs and delisted companies have no ticker there and stay plain text. Don't link holdings with `officials.match`: it is loose (built for OCR) and picks wrong companies.

v3.0 (Dec 22): UI redesign. The version before it is on branch `backup/v2.7-before-redesign`.

In progress: nothing claimed.

Open:
- PR #1 (EGM plugin) waits for Muku's OK.
- Analyst ratings (Finnhub) are live, checked Dec 22 2026. FMP's free plan doesn't cover ASTS, RKLB, SUNB or LLY.

Backlog: free AI summaries (Ollama or Gemini free key), live EU funding calls, alerts, Senate (when Muku asks).

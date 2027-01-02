# Tickerman: your stock research website

Tickerman (formerly Gains) is a personal stock research website. Version 3.0 has a redesigned look: one menu grouped by task (a bottom bar on phones), dark and light themes, a text-size control, and plain-English explanations for finance terms. Press `/` to search. Design rules are in `docs/DESIGN.md`. Every stock has its own address, such as `/stock/LLY`, with these tabs:

- **Overview**: price chart (1 day to all time), the Multiples & Size panel (market cap, P/E, 5-year median P/E, EV/EBITDA, P/OCF, P/FCF, P/B, P/S, PEG, growth, margins, dividend, 52-week range, next earnings), 5-year valuation bands (undervalued, fair or overvalued against the stock's own history), the score card, smart-money verdicts, trailing-twelve-month bar charts and recent events.
- **Score**: six categories (profitability, growth, management, financial health, dividends, valuation) from about 50 metrics, each rated 0-5 against industry peers, plus a score history chart back to 2017.
- **Financials**: charts, full statements and 60+ ratios by quarter, year or TTM, up to 15 years.
- **Holdings**: insider trades, about 40 famous investors (13F), Congress trades (House reports), and 13D/13G stakes both ways.
- **Shorts**: short interest (FINRA) and fails-to-deliver (SEC).
- **Events**: 8-Ks tagged and explained in plain English, with the opening paragraphs.
- **Supply chain** (`/supply/NVDA`): a flowchart of the suppliers, customers and partners a company names in its 10-K and material-agreement 8-Ks, with each one's 1-month price move. Click a box to see the sentence it came from or to map that company next.
- **Portfolio**: your holdings with a 1-10 risk score (volatility, worst fall, concentration, industry mix, financial health) and good, middle and bad cases for 1, 3 and 5 years, including dividends.
- **DCF**: fair value with an exit multiple and your target return. The settings stay in the link.

There's also a **Screener** (every listed US company, any filters, no 50-row cap), **Compare** (up to 5 stocks on any line item or ratio), an **Earnings calendar** (estimated from each company's own rhythm), **Smart money**, a **Portfolio** tracker, and a home page that lists **what changed since your last visit**. The earlier sections (new filings, funds, ETFs, countries, where money is moving, starred) are under **More**.

## Put it online (free, Vercel)

1. The code lives in your private GitHub repository. On vercel.com, sign up with GitHub (Hobby plan, free), choose **Add New → Project**, import the repository and press **Deploy**. No build settings are needed.
2. In the Vercel project, open **Settings → Environment Variables** and add:
   - `GAINS_CONTACT_EMAIL`: your email (the SEC asks every tool to identify itself; it's only sent to sec.gov).
   - `GAINS_PASSWORD`: a password, so only you can open the site. The browser asks for it once (any user name works).
   Then redeploy (Deployments → ⋯ → Redeploy).
3. In GitHub, open the repository's **Settings → Secrets and variables → Actions** and add the secret `GAINS_CONTACT_EMAIL` with your email. Then open **Actions → Nightly data → Run workflow** once. This builds the screener, peer scores, calendar and famous-investor data (about 15-30 minutes) and repeats every night. Vercel republishes the site by itself after each run.

Optional: if the free price sources stop answering from Vercel, add a free `TIINGO_KEY` (tiingo.com) as an environment variable and Tickerman uses it instead.

## Or run it on your PC

Double-click **Start Tickerman.bat**, exactly as before. It opens the same website at http://127.0.0.1:8000. On a PC the screener and famous-investor data build in the background the first time (5-15 minutes).

## PC setup details (Windows)

1. Unzip the folder somewhere permanent, e.g. `Documents\Tickerman`.
2. Double-click **Start Tickerman.bat** once (it creates `settings.bat`), close it, then open `settings.bat` in Notepad, put your email after `set GAINS_CONTACT_EMAIL=`, save. (The SEC asks tools to identify themselves; it is only sent to sec.gov.)
3. Double-click **Start Tickerman.bat**. The first time, if Python is missing, it installs it (free) and asks you to run it again. Your browser opens at http://127.0.0.1:8000.
4. Optional: **Make desktop shortcut.bat** puts a Tickerman icon on your desktop.
5. Optional: **Turn on AI summaries.bat**, then add a Claude API key in `settings.bat` (from console.anthropic.com, billed per use; a summary of a long 10-K costs roughly tens of cents).

Keep the black window open while you use it. Mac/Linux: `python3 app.py`.

## Updating to a new version

Unzip the new version over the old folder. Your `settings.bat`, stars and watchlist are kept.

## How "live" it is

The app re-checks sources while it is open (filings every 15 minutes, economies hourly). How new the data can be depends on the publisher: filings and Form 4s within minutes of being filed, FRED on release day, 13F holdings 45 days after each quarter, ETF holdings 2–5 months old, IMF twice a year. The Data & setup tab lists each one.

## Adding things

- **A data source**: copy `sources/_template.py`, write a function, decorate it with `@route("name/thing")`. It is served at `/api/name/thing`.
- **A page**: copy a file in `web/pages/` (`Tickerman.page({path, title, render})`) or `web/sections/`, then add one `<script>` line in `web/index.html`.
- **Funds, ETFs, technologies, news feeds**: edit `data/funds.json`, `data/etfs.json`, `data/technologies.json`, `data/feeds.json`.
- **Headline numbers** (hand-checked): `data/headlines.json`.
- **India UPI months**: add `data/upi_mcc/YYYY-MM.csv` (see the README in that folder).

## Files

```
app.py            web server: serves web/ and /api/...
config.py         settings (env vars override)
core/http.py      cached, polite fetching for all sources
core/registry.py  @route plug-in registry
sources/          one file per data source (SEC, 13F, N-PORT, macro, government, consumer, money, AI)
data/             editable lists and hand-checked numbers
wsgi.py, api/      the hosted website's entry point (Vercel)
web/              the site: core.js (router), charts.js, pages/ (stock, screener, ...), sections/
tools/build_market.py   builds data/market.json and data/superinvestors_book.json (nightly GitHub Action)
tests/            offline tests: python3 tests/test_app.py, then node tests/browser_check.js with --serve running
```

Not investment advice. Data can be revised by its publishers.


## Markets, technicals, quant, news, analysts and the economic calendar (v2.5)
- **Markets** (`/markets`): indices, crypto, forex, commodities and futures from Yahoo's free chart data, plus the US Treasury yield curve and 10y-2y spread from FRED.
- **Stock tabs**: *Technicals* (RSI, MACD, 20/50/200-day averages, Bollinger Bands, worked out from daily prices), *News* (Yahoo Finance and Google News feeds), and *Analysts*.
- **Quant** (`/quant`): correlation matrix, yearly return, volatility, Sharpe, worst fall, beta and a regression between two tickers.
- **Calendar → Economy**: Fed rate decisions (from the Fed's own calendar) and BLS releases (CPI, jobs, PPI, JOLTS).
- Optional free keys switch on more. Add them in Vercel → Settings → Environment Variables, then redeploy:
  - `FMP_API_KEY` (financialmodelingprep.com): analyst price targets, ratings, forward EPS and forward P/E.
  - `SENTISENSE_API_KEY` (sentisense.ai): average, low and high price targets for about 1,500 US stocks.
  - `FINNHUB_API_KEY` (finnhub.io): rating trend and more news.
  - `FRED_API_KEY` (fred.stlouisfed.org): GDP, PCE, retail sales and other release dates in the economic calendar.
- Earnings call transcripts have no free source we may use, so the News tab links to the company's investor-relations page.

## Sign in with Google (optional, free)

Signing in saves your portfolio, watchlist, stars and screener settings to your own database, so they are there on any device.
In your Vercel project add these, then redeploy:

1. **Database:** Storage > Create Database > **Upstash for Redis** (free plan) > connect it to this project. This adds `KV_REST_API_URL` and `KV_REST_API_TOKEN`.
2. **Google client ID:** in Google Cloud Console > APIs & Services > Credentials > Create credentials > OAuth client ID > Web application. Under *Authorized JavaScript origins* add your site address (for example `https://tickerman.vercel.app`, and `http://localhost:8000` for the PC version). Copy the client ID into Vercel as `GOOGLE_CLIENT_ID`.
3. **Who may sign in:** add `ALLOWED_EMAILS` with your Google email (several emails: separate them with commas).

Then open `/account` on the site and press *Sign in with Google*. On the PC version, data is saved in `.cache/accounts.json` instead of a database.


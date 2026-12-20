"""Share prices: daily history and latest quotes, free.

Order tried: Yahoo Finance's public chart data (no key), then Stooq's CSV download (no key, or a free
STOOQ_KEY), then Tiingo (free key in TIINGO_KEY). The first one that answers wins; the page says which.
Prices are only used for valuation (P/E, market cap, DCF, portfolio), never traded on.
"""
import csv
import io
import time
from datetime import date, datetime, timezone

import config
from core.http import FetchError, get_json, get_text
from core.registry import route

RANGES = {"1d": 1, "5d": 7, "1m": 31, "6m": 183, "ytd": None, "1y": 366, "5y": 1827, "max": None}


def _yahoo_symbol(t):
    import urllib.parse
    t = t.upper()
    if not any(c in t for c in "=^") and not t.endswith(".NYB"):   # BRK.B -> BRK-B, but leave EURUSD=X, GC=F, ^GSPC and DX-Y.NYB alone
        t = t.replace(".", "-")
    return urllib.parse.quote(t, safe="=-.")


def _yahoo(ticker):
    data, at = get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{_yahoo_symbol(ticker)}", ttl="daily",
                        params={"period1": "0", "period2": str(int(time.time() // 86400 * 86400 + 86400)), "interval": "1d", "events": "div,split"})
    # range=max makes Yahoo silently switch to monthly bars, so ask for an explicit date span with daily bars instead.
    res = (data.get("chart") or {}).get("result") or []
    if not res:
        raise FetchError("Yahoo: no data for " + ticker)
    r = res[0]
    ts = r.get("timestamp") or []
    q = (r.get("indicators") or {}).get("quote", [{}])[0]
    adj = ((r.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")
    rows = []
    for i, t in enumerate(ts):
        c = (q.get("close") or [None] * len(ts))[i]
        if c is None:
            continue
        rows.append({"d": datetime.fromtimestamp(t, timezone.utc).date().isoformat(), "c": round(c, 4),
                     "v": (q.get("volume") or [0] * len(ts))[i] or 0})
    meta = r.get("meta") or {}
    divs = [{"d": datetime.fromtimestamp(int(k), timezone.utc).date().isoformat(), "amount": v["amount"]}
            for k, v in ((r.get("events") or {}).get("dividends") or {}).items()]
    return {"source": "Yahoo Finance", "rows": rows, "currency": meta.get("currency", "USD"),
            "price": meta.get("regularMarketPrice"), "prev_close": meta.get("chartPreviousClose"),
            "dividends": sorted(divs, key=lambda x: x["d"]), "fetched_at": at, "adjusted": adj is not None}


def _stooq(ticker):
    params = {"s": ticker.lower().replace(".", "-") + ".us", "i": "d"}
    if config.STOOQ_KEY:
        params["apikey"] = config.STOOQ_KEY
    text, at = get_text("https://stooq.com/q/d/l/", ttl="daily", params=params)
    if not text.lstrip().lower().startswith("date"):
        raise FetchError("Stooq: " + text.strip()[:80])
    rows = [{"d": r["Date"], "c": float(r["Close"]), "v": int(float(r.get("Volume") or 0))}
            for r in csv.DictReader(io.StringIO(text)) if r.get("Close")]
    if not rows:
        raise FetchError("Stooq: no rows for " + ticker)
    return {"source": "Stooq", "rows": rows, "currency": "USD", "price": rows[-1]["c"], "dividends": [],
            "prev_close": rows[-2]["c"] if len(rows) > 1 else None, "fetched_at": at}


def _tiingo(ticker):
    if not config.TIINGO_KEY:
        raise FetchError("Tiingo: no key set")
    data, at = get_json(f"https://api.tiingo.com/tiingo/daily/{ticker.lower()}/prices", ttl="daily",
                        params={"startDate": "1990-01-01", "token": config.TIINGO_KEY})
    rows = [{"d": r["date"][:10], "c": r["close"], "v": r.get("volume") or 0} for r in data]
    return {"source": "Tiingo", "rows": rows, "currency": "USD", "price": rows[-1]["c"] if rows else None,
            "prev_close": rows[-2]["c"] if len(rows) > 1 else None, "dividends": [], "fetched_at": at}


_memo = {}


def history(ticker):
    """Full daily close history for a US ticker, oldest first. Raises FetchError if every source fails."""
    t = ticker.upper().strip()
    hit = _memo.get(t)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    errors = []
    for fn in (_yahoo, _stooq, _tiingo):
        try:
            h = fn(t)
            if h["rows"]:
                if h.get("price") is None:
                    h["price"] = h["rows"][-1]["c"]
                _memo[t] = (time.time(), h)
                return h
        except Exception as exc:  # try the next source
            errors.append(str(exc)[:120])
    raise FetchError("no price source answered (" + "; ".join(errors) + ")")


def close_on(rows, day):
    """Last close on or before day (ISO string). rows oldest first."""
    lo, hi, best = 0, len(rows) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if rows[mid]["d"] <= day:
            best = rows[mid]["c"]
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def quote(ticker):
    h = history(ticker)
    rows = h["rows"]
    last_year = [r["c"] for r in rows if r["d"] >= (date.today().replace(year=date.today().year - 1)).isoformat()]
    price = h["price"]
    prev = rows[-2]["c"] if len(rows) > 1 else None
    if rows and price is not None and abs(rows[-1]["c"] - price) > 1e-9:
        prev = rows[-1]["c"]
    return {"ticker": ticker.upper(), "price": price, "prev_close": prev,
            "change_pct": (price / prev - 1) * 100 if price and prev else None,
            "high_52w": max(last_year) if last_year else None, "low_52w": min(last_year) if last_year else None,
            "as_of": rows[-1]["d"] if rows else None, "source": h["source"]}


@route("prices/history", "Daily closing prices for a ticker over a range (1d, 5d, 1m, 6m, ytd, 1y, 5y, max)")
def price_history(ticker, range="1y"):
    h = history(ticker)
    rows = h["rows"]
    if range == "ytd":
        start = f"{date.today().year}-01-01"
    elif RANGES.get(range):
        start = date.fromordinal(date.today().toordinal() - RANGES[range]).isoformat()
    else:
        start = "0000"
    pts = [r for r in rows if r["d"] >= start] or rows[-2:]
    if len(pts) > 1500:  # keep the page light: weekly points for long ranges
        step = len(pts) // 1000 + 1
        pts = pts[::step] + ([pts[-1]] if pts[-1] is not pts[::step][-1] else [])
    return {"ticker": ticker.upper(), "range": range, "source": h["source"], "points": pts, "quote": quote(ticker)}


@route("prices/quotes", "Latest price and day change for several tickers (comma separated)")
def quotes(tickers):
    out = {}
    for t in [x.strip().upper() for x in tickers.split(",") if x.strip()][:60]:
        try:
            out[t] = quote(t)
        except Exception as exc:
            out[t] = {"ticker": t, "error": str(exc)[:200]}
    return out

"""Markets beyond US stocks (indices, crypto, forex, futures and commodities, all from Yahoo's free chart data),
the Treasury yield curve (FRED, no key), technical indicators and quant statistics worked out from daily prices."""
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from core.registry import route
from core.http import get_text
from sources import macro, prices

ASSETS = [
    ("Indices", [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq Composite"), ("^DJI", "Dow Jones"), ("^RUT", "Russell 2000"),
                 ("^VIX", "VIX (fear index)"), ("^NSEI", "Nifty 50 (India)"), ("^BSESN", "Sensex (India)"), ("^FTSE", "FTSE 100"),
                 ("^N225", "Nikkei 225"), ("000001.SS", "Shanghai Composite")]),
    ("Crypto", [("BTC-USD", "Bitcoin"), ("ETH-USD", "Ethereum"), ("SOL-USD", "Solana"), ("XRP-USD", "XRP"),
                ("BNB-USD", "BNB"), ("DOGE-USD", "Dogecoin"), ("ADA-USD", "Cardano"), ("TRX-USD", "TRON"),
                ("AVAX-USD", "Avalanche"), ("LINK-USD", "Chainlink"), ("DOT-USD", "Polkadot"), ("LTC-USD", "Litecoin"),
                ("BCH-USD", "Bitcoin Cash"), ("XLM-USD", "Stellar"), ("SHIB-USD", "Shiba Inu")]),
    ("Forex", [("DX-Y.NYB", "US dollar index"), ("EURUSD=X", "Euro / dollar"), ("GBPUSD=X", "Pound / dollar"),
               ("USDJPY=X", "Dollar / yen"), ("USDINR=X", "Dollar / rupee"), ("USDCNY=X", "Dollar / yuan"), ("AUDUSD=X", "Aussie / dollar")]),
    ("Commodities", [("GC=F", "Gold"), ("SI=F", "Silver"), ("CL=F", "Crude oil (WTI)"), ("BZ=F", "Brent oil"),
                     ("NG=F", "Natural gas"), ("HG=F", "Copper"), ("PL=F", "Platinum"), ("ZC=F", "Corn"), ("ZW=F", "Wheat")]),
    ("Futures", [("ES=F", "S&P 500 futures"), ("NQ=F", "Nasdaq 100 futures"), ("YM=F", "Dow futures"),
                 ("RTY=F", "Russell 2000 futures"), ("ZN=F", "10-year T-note futures"), ("ZB=F", "30-year T-bond futures")]),
]


def _chg(rows, days):
    if not rows:
        return None
    last = rows[-1]["c"]
    p = prices.close_on(rows, (date.fromisoformat(rows[-1]["d"]) - timedelta(days=days)).isoformat())
    return (last / p - 1) * 100 if p else None


def _summary(sym, name):
    try:
        h = prices.history(sym)
    except Exception as exc:
        return {"symbol": sym, "name": name, "error": str(exc)[:120]}
    rows = h["rows"]
    ytd = prices.close_on(rows, f"{date.today().year - 1}-12-31")
    spark = rows[-66:]
    return {"symbol": sym, "name": name, "price": h["price"] or rows[-1]["c"], "currency": h.get("currency"),
            "d1": _chg(rows, 1) if len(rows) > 1 and rows[-2]["c"] else None, "w1": _chg(rows, 7), "m1": _chg(rows, 30),
            "ytd": (rows[-1]["c"] / ytd - 1) * 100 if ytd else None, "y1": _chg(rows, 365),
            "spark": [r["c"] for r in spark], "as_of": rows[-1]["d"] if rows else None}


@route("markets/overview", "Indices, crypto, forex, commodities and futures with 1-day to 1-year changes")
def overview(group=""):
    groups = [g for g in ASSETS if not group or g[0].lower() == group.lower()]
    jobs = [(g, s, n) for g, items in groups for s, n in items]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda j: (j[0], _summary(j[1], j[2])), jobs))
    out = {}
    for g, r in res:
        out.setdefault(g, []).append(r)
    return {"groups": [{"name": g, "rows": out.get(g, [])} for g, _ in groups],
            "note": "Prices from Yahoo Finance's free chart data, usually delayed. Futures are the front-month contract."}


CURVE = [("1M", "DGS1MO"), ("3M", "DGS3MO"), ("6M", "DGS6MO"), ("1Y", "DGS1"), ("2Y", "DGS2"), ("3Y", "DGS3"),
         ("5Y", "DGS5"), ("7Y", "DGS7"), ("10Y", "DGS10"), ("20Y", "DGS20"), ("30Y", "DGS30")]


TREASURY_COLS = {"1 Mo": "1M", "3 Mo": "3M", "6 Mo": "6M", "1 Yr": "1Y", "2 Yr": "2Y", "3 Yr": "3Y", "5 Yr": "5Y",
                 "7 Yr": "7Y", "10 Yr": "10Y", "20 Yr": "20Y", "30 Yr": "30Y"}


def _treasury_year(year):
    """Daily par yield curve rates for one year from the US Treasury's own CSV (free, no key)."""
    import csv
    import io
    url = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all")
    text, _ = get_text(url, ttl="daily" if year == date.today().year else "forever",
                       params={"type": "daily_treasury_yield_curve", "field_tdr_date_value": str(year), "page": "", "_format": "csv"})
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        d = row.get("Date") or ""
        try:
            m, dd, y = d.split("/")
            iso = f"{y}-{int(m):02d}-{int(dd):02d}"
        except ValueError:
            continue
        vals = {}
        for col, mat in TREASURY_COLS.items():
            try:
                vals[mat] = float(row[col])
            except (KeyError, TypeError, ValueError):
                pass
        if vals:
            out[iso] = vals
    return out


def _curve_series():
    """{maturity: [(date, yield)]} plus the 10y-2y spread, from the Treasury (no key) or FRED (fallback)."""
    errors, series = [], {}
    try:
        days = {}
        this = date.today().year
        for y in range(this - 2, this + 1):
            try:
                days.update(_treasury_year(y))
            except Exception as exc:
                if y >= this - 1:
                    raise
                errors.append(f"Treasury {y}: {str(exc)[:60]}")
        for m, _ in CURVE:
            series[m] = [(d, v[m]) for d, v in sorted(days.items()) if m in v]
        series["spread"] = [(d, round(v["10Y"] - v["2Y"], 2)) for d, v in sorted(days.items()) if "10Y" in v and "2Y" in v]
        if any(series.values()):
            return series, "US Treasury", errors
    except Exception as exc:
        errors.append(f"Treasury: {str(exc)[:100]}")
    for k, sid in CURVE + [("spread", "T10Y2Y")]:
        try:
            series[k] = macro._fred_raw(sid)[0]
        except Exception as exc:
            series[k] = []
            errors.append(f"FRED {sid}: {str(exc)[:60]}")
    return series, "FRED", errors


@route("markets/yield-curve", "US Treasury yield curve today, a month ago and a year ago, plus the 10y-2y spread")
def yield_curve():
    series, source, errors = _curve_series()
    last = max((pts[-1][0] for k, pts in series.items() if k != "spread" and pts), default=None)
    if not last:
        return {"error": "Treasury yields could not be loaded (" + "; ".join(errors)[:200] + ")"}

    def at(day):
        out = []
        for m, _ in CURVE:
            pts = [p for p in series.get(m, []) if p[0] <= day]
            out.append({"maturity": m, "yield": pts[-1][1] if pts else None})
        return out
    d0 = date.fromisoformat(last)
    spread = [{"date": d, "value": v} for d, v in series.get("spread", []) if d >= (d0 - timedelta(days=365 * 10)).isoformat()]
    s_now = spread[-1]["value"] if spread else None
    return {"as_of": last, "curves": {"Today": at(last), "1 month ago": at((d0 - timedelta(days=30)).isoformat()),
                                      "1 year ago": at((d0 - timedelta(days=365)).isoformat())},
            "spread": spread[::5] + spread[-1:], "spread_now": s_now,
            "inverted": s_now is not None and s_now < 0, "errors": errors, "source": source,
            "note": f"Daily Treasury par yield curve rates ({source}). When the 10-year yields less than the 2-year "
                    "(an inverted curve), a recession has often followed within one to two years."}


# ---------- technical indicators ----------

def _sma(v, n):
    out, s = [], 0.0
    for i, x in enumerate(v):
        s += x
        if i >= n:
            s -= v[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def _ema(v, n):
    k, out, e = 2 / (n + 1), [], None
    for x in v:
        e = x if e is None else x * k + e * (1 - k)
        out.append(e)
    return out


def _rsi(v, n=14):
    out, gain, loss = [None] * len(v), 0.0, 0.0
    for i in range(1, len(v)):
        ch = v[i] - v[i - 1]
        g, l = max(ch, 0), max(-ch, 0)
        if i <= n:
            gain += g / n
            loss += l / n
            if i == n:
                out[i] = 100 - 100 / (1 + gain / loss) if loss else 100
        else:
            gain = (gain * (n - 1) + g) / n
            loss = (loss * (n - 1) + l) / n
            out[i] = 100 - 100 / (1 + gain / loss) if loss else 100
    return out


def technicals(rows, days=365):
    c = [r["c"] for r in rows]
    sma20, sma50, sma200 = _sma(c, 20), _sma(c, 50), _sma(c, 200)
    ema12, ema26 = _ema(c, 12), _ema(c, 26)
    macd = [a - b for a, b in zip(ema12, ema26)]
    signal = _ema(macd, 9)
    rsi = _rsi(c)
    sd = []
    for i in range(len(c)):
        if i < 19:
            sd.append(None)
            continue
        w = c[i - 19:i + 1]
        m = sum(w) / 20
        sd.append(math.sqrt(sum((x - m) ** 2 for x in w) / 20))
    start = max(0, len(c) - days)
    pts = [{"d": rows[i]["d"], "c": c[i], "sma20": sma20[i], "sma50": sma50[i], "sma200": sma200[i],
            "bb_up": sma20[i] + 2 * sd[i] if sd[i] is not None else None, "bb_dn": sma20[i] - 2 * sd[i] if sd[i] is not None else None,
            "macd": macd[i], "signal": signal[i], "hist": macd[i] - signal[i], "rsi": rsi[i]} for i in range(start, len(c))]
    last = pts[-1] if pts else {}
    sig = []
    if last.get("rsi") is not None:
        sig.append(("RSI (14)", round(last["rsi"], 1), "Overbought (above 70)" if last["rsi"] > 70 else "Oversold (below 30)" if last["rsi"] < 30 else "Neutral",
                    "bad" if last["rsi"] > 70 else "good" if last["rsi"] < 30 else ""))
    if last.get("sma50") and last.get("sma200"):
        cross = None
        for i in range(len(pts) - 1, 0, -1):
            a, b = pts[i - 1], pts[i]
            if None in (a["sma50"], a["sma200"]):
                break
            if (a["sma50"] - a["sma200"]) * (b["sma50"] - b["sma200"]) < 0:
                cross = ("Golden cross" if b["sma50"] > b["sma200"] else "Death cross", b["d"])
                break
        up = last["sma50"] > last["sma200"]
        sig.append(("50 vs 200-day average", f"{last['sma50']:.2f} / {last['sma200']:.2f}",
                    ("Uptrend: 50-day above 200-day" if up else "Downtrend: 50-day below 200-day") + (f" ({cross[0]} on {cross[1]})" if cross else ""),
                    "good" if up else "bad"))
    if last.get("sma200"):
        gap = (last["c"] / last["sma200"] - 1) * 100
        sig.append(("Price vs 200-day", f"{gap:+.1f}%", "Above the long-term trend" if gap > 0 else "Below the long-term trend", "good" if gap > 0 else "bad"))
    if last.get("macd") is not None:
        sig.append(("MACD (12, 26, 9)", f"{last['macd']:.2f}", "Momentum rising (MACD above signal)" if last["hist"] > 0 else "Momentum falling (MACD below signal)",
                    "good" if last["hist"] > 0 else "bad"))
    if last.get("bb_up"):
        pos = (last["c"] - last["bb_dn"]) / ((last["bb_up"] - last["bb_dn"]) or 1) * 100
        sig.append(("Bollinger position", f"{pos:.0f}%", "Near the upper band (stretched)" if pos > 90 else "Near the lower band (washed out)" if pos < 10 else "Inside the bands",
                    "bad" if pos > 90 else "good" if pos < 10 else ""))
    return {"points": pts, "signals": [{"name": a, "value": b, "reading": c2, "tone": d} for a, b, c2, d in sig]}


@route("stock/technicals", "RSI, MACD, moving averages and Bollinger Bands from daily prices (any symbol)")
def stock_technicals(ticker, days="365"):
    h = prices.history(ticker)
    out = technicals(h["rows"], int(days))
    out.update(ticker=ticker.upper(), note="Worked out from daily closing prices. Indicators describe past price moves; they don't predict.")
    return out


# ---------- quant statistics ----------

def _rets(rows, start):
    out = {}
    for i in range(1, len(rows)):
        if rows[i]["d"] >= start and rows[i - 1]["c"]:
            out[rows[i]["d"]] = rows[i]["c"] / rows[i - 1]["c"] - 1
    return out


def _corr(a, b):
    n = len(a)
    if n < 20:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb) if va and vb else None


@route("quant/analysis", "Correlation matrix, volatility, beta, Sharpe, drawdown and a regression for 2-12 tickers")
def quant(tickers, years="3", bench="^GSPC"):
    syms = [t.strip().upper() for t in tickers.split(",") if t.strip()][:12]
    if not syms:
        raise ValueError("Give at least one ticker")
    start = (date.today() - timedelta(days=int(float(years) * 365))).isoformat()
    data, errors = {}, []
    def load(s):
        try:
            return s, _rets(prices.history(s)["rows"], start)
        except Exception as exc:
            return s, exc
    with ThreadPoolExecutor(6) as ex:
        for s, r in ex.map(load, syms + [bench]):
            if isinstance(r, Exception):
                errors.append(f"{s}: {str(r)[:80]}")
            else:
                data[s] = r
    names = [s for s in syms if s in data]
    b = data.get(bench, {})
    stats = []
    for s in names:
        r = data[s]
        ds = sorted(r)
        xs = [r[d] for d in ds]
        n = len(xs)
        if n < 20:
            continue
        mean = sum(xs) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1))
        level, peak, dd = 1.0, 1.0, 0.0
        for x in xs:
            level *= 1 + x
            peak = max(peak, level)
            dd = min(dd, level / peak - 1)
        cagr = (level ** (252 / n) - 1) * 100
        common = [d for d in ds if d in b]
        beta = None
        if len(common) > 20:
            x2, y2 = [b[d] for d in common], [r[d] for d in common]
            mx, my = sum(x2) / len(x2), sum(y2) / len(y2)
            vx = sum((v - mx) ** 2 for v in x2)
            beta = sum((u - mx) * (v - my) for u, v in zip(x2, y2)) / vx if vx else None
        stats.append({"ticker": s, "cagr": cagr, "vol": sd * math.sqrt(252) * 100, "sharpe": (mean * 252 - 0.04) / (sd * math.sqrt(252)) if sd else None,
                      "max_drawdown": -dd * 100, "beta": beta, "days": n})
    matrix = []
    for a in names:
        row = []
        for c in names:
            common = [d for d in data[a] if d in data[c]]
            row.append(1.0 if a == c else _corr([data[a][d] for d in common], [data[c][d] for d in common]))
        matrix.append(row)
    reg = None
    if len(names) >= 2:
        y, x = data[names[0]], data[names[1]]
        common = sorted(d for d in y if d in x)
        if len(common) > 20:
            xs, ys = [x[d] for d in common], [y[d] for d in common]
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            vx = sum((v - mx) ** 2 for v in xs)
            slope = sum((u - mx) * (v - my) for u, v in zip(xs, ys)) / vx if vx else 0
            alpha = my - slope * mx
            ss_res = sum((v - (alpha + slope * u)) ** 2 for u, v in zip(xs, ys))
            ss_tot = sum((v - my) ** 2 for v in ys)
            step = max(1, len(common) // 400)
            reg = {"y": names[0], "x": names[1], "beta": slope, "alpha_yearly": alpha * 252 * 100,
                   "r2": 1 - ss_res / ss_tot if ss_tot else None, "points": [[xs[i] * 100, ys[i] * 100] for i in range(0, len(xs), step)]}
    return {"tickers": names, "matrix": matrix, "stats": stats, "regression": reg, "errors": errors, "since": start,
            "bench": bench, "note": "Daily returns since the start date. Sharpe uses a 4% risk-free rate. Beta is against the S&P 500. "
                                    "Regression: daily returns of the first ticker against the second."}

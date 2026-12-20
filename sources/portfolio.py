"""Portfolio risk score and 1/3/5-year scenarios, from the holdings a person keeps in their browser.

Risk: volatility and worst fall of the portfolio over the last 5 years (monthly closes, today's weights), how
concentrated it is in single stocks and in one industry, and the financial health of the companies.
Forecast: an expected yearly return per stock (cash yield + revenue growth, blended half-and-half with the long-run
stock market average), spread into bad / middle / good cases with the portfolio's own volatility.
"""
import math
from collections import defaultdict

from core.registry import route
from sources import financials, market, prices

MARKET_RETURN = 8.0     # long-run US stock market return, % a year, used to temper each stock's own estimate
BENCH = "SPY"
Z10 = 1.2816            # 10th / 90th percentile of a normal distribution


def _monthly(rows, months=61):
    """Last close of each month, newest `months` months, as {YYYY-MM: close}."""
    out = {}
    for r in rows:
        out[r["d"][:7]] = r["c"]
    keys = sorted(out)[-months:]
    return {k: out[k] for k in keys}


def _returns(closes):
    ks = sorted(closes)
    return {ks[i]: closes[ks[i]] / closes[ks[i - 1]] - 1 for i in range(1, len(ks)) if closes[ks[i - 1]]}


def _std(xs):
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def _clip(v, lo, hi):
    return max(lo, min(hi, v))


def _scale(v, lo, hi):
    """Map v from [lo, hi] onto a 1-10 risk scale."""
    return round(_clip(1 + 9 * (v - lo) / (hi - lo), 1, 10), 1)


def _expected(fin, price):
    """Expected yearly return (%) for one stock and how it was worked out."""
    ttm = (fin or {}).get("ttm") or []
    if not ttm or not price:
        return MARKET_RETURN, "market average (no company figures)", None, None
    last = ttm[-1]
    ratios = last.get("ratios") or {}
    shares = fin.get("shares_outstanding") or last.get("shares_diluted")
    mcap = price * shares if shares else None
    cash = last.get("free_cash_flow") if (last.get("free_cash_flow") or 0) > 0 else last.get("net_income")
    yld = _clip(cash / mcap * 100, 0, 10) if mcap and cash and cash > 0 else 0.0
    g = ratios.get("revenue_cagr_3y")
    g = 4.0 if g is None else _clip(g, -5, 15)
    raw = yld + g
    mu = _clip((raw + MARKET_RETURN) / 2, -5, 20)
    dps = ratios.get("dps")
    dg = ratios.get("dividend_growth")
    return round(mu, 2), f"cash yield {yld:.1f}% + revenue growth {g:.1f}%, averaged with the market's {MARKET_RETURN:.0f}%", dps, dg


@route("portfolio/analysis", "Risk score (1-10) and 1/3/5-year scenarios for holdings given as TICKER:shares,TICKER:shares")
def analysis(holdings):
    pos = defaultdict(float)
    for part in holdings.split(","):
        if ":" in part:
            t, n = part.split(":", 1)
            try:
                if float(n) > 0 and t.strip():
                    pos[t.strip().upper()] += float(n)
            except ValueError:
                pass
    tickers = list(pos)[:40]
    if not tickers:
        return {"error": "No holdings"}
    scored = {}
    t = market.table()
    if t:
        scored = {r["ticker"]: r for r in market._scored_rows(t)}

    stocks, errors = [], []
    for tk in tickers:
        try:
            h = prices.history(tk)
        except Exception as exc:
            errors.append(f"{tk}: no prices ({str(exc)[:80]})")
            continue
        fin = None
        try:
            fin = financials.load(tk)
        except Exception:
            pass
        price = h["price"]
        mu, how, dps, dg = _expected(fin, price)
        rets = _returns(_monthly(h["rows"]))
        vol = _std(list(rets.values()))
        row = scored.get(tk) or {}
        stocks.append({"ticker": tk, "shares": pos[tk], "price": price, "value": price * pos[tk],
                       "industry": (fin or {}).get("industry") or "Unknown", "expected": mu, "expected_how": how,
                       "vol": None if vol is None else vol * math.sqrt(12) * 100, "returns": rets,
                       "health": row.get("score_health"), "score": row.get("score"),
                       "dps": dps, "dividend_growth": dg})
    total = sum(s["value"] for s in stocks)
    if not total:
        return {"error": "None of the holdings has a price", "errors": errors}
    for s in stocks:
        s["weight"] = s["value"] / total

    # portfolio monthly returns with today's weights (weights re-spread over the stocks that existed that month)
    months = sorted({m for s in stocks for m in s["returns"]})
    port = {}
    for m in months:
        have = [s for s in stocks if m in s["returns"]]
        w = sum(s["weight"] for s in have)
        if w >= 0.5:
            port[m] = sum(s["weight"] * s["returns"][m] for s in have) / w
    pr = [port[m] for m in sorted(port)]
    vol = _std(pr)
    vol = vol * math.sqrt(12) * 100 if vol is not None and len(pr) >= 12 else None
    peak, dd, level = 1.0, 0.0, 1.0
    for r in pr:
        level *= 1 + r
        peak = max(peak, level)
        dd = min(dd, level / peak - 1)
    max_dd = -dd * 100 if pr else None
    past = ((level ** (12 / len(pr)) - 1) * 100) if len(pr) >= 12 else None

    beta = bench_ret = None
    try:
        b = _returns(_monthly(prices.history(BENCH)["rows"]))
        common = [m for m in port if m in b]
        if len(common) >= 12:
            xs, ys = [b[m] for m in common], [port[m] for m in common]
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            var = sum((x - mx) ** 2 for x in xs)
            beta = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var if var else None
            lv = 1.0
            for x in xs:
                lv *= 1 + x
            bench_ret = (lv ** (12 / len(xs)) - 1) * 100
    except Exception:
        pass

    hhi = sum(s["weight"] ** 2 for s in stocks)
    eff_n = 1 / hhi
    top = max(stocks, key=lambda s: s["weight"])
    sectors = defaultdict(float)
    for s in stocks:
        sectors[s["industry"]] += s["weight"]
    top_sector = max(sectors.items(), key=lambda kv: kv[1])
    rated = [s for s in stocks if s["health"] is not None]
    health = sum(s["health"] * s["weight"] for s in rated) / sum(s["weight"] for s in rated) if rated else None

    parts = []
    if vol is not None:
        parts.append(("Volatility", _scale(vol, 10, 40), 0.30, f"{vol:.0f}% a year (the S&P 500 is usually 15-20%)"))
    if max_dd is not None:
        parts.append(("Worst fall", _scale(max_dd, 10, 60), 0.20, f"{max_dd:.0f}% from peak to bottom in the last 5 years"))
    parts.append(("Single-stock concentration", _scale(1 / eff_n, 0.05, 1), 0.20,
                  f"like holding {eff_n:.1f} equal stocks; biggest is {top['ticker']} at {top['weight'] * 100:.0f}%"))
    parts.append(("Industry concentration", _scale(top_sector[1], 0.2, 1), 0.15,
                  f"{top_sector[1] * 100:.0f}% in {top_sector[0]}"))
    if health is not None:
        parts.append(("Financial health", _scale(5 - health, 0, 5), 0.15, f"weighted health score {health:.1f} of 5"))
    wsum = sum(p[2] for p in parts)
    risk = round(sum(p[1] * p[2] for p in parts) / wsum, 1)
    label = "Low" if risk <= 3.5 else "Moderate" if risk <= 5.5 else "High" if risk <= 7.5 else "Very high"

    mu = sum(s["expected"] * s["weight"] for s in stocks)
    sigma = (vol if vol is not None else 20.0) / 100
    m = math.log(1 + mu / 100)
    forecast = []
    for yrs in (1, 3, 5):
        mid = total * math.exp((m - sigma ** 2 / 2) * yrs)
        spread = Z10 * sigma * math.sqrt(yrs)
        cases = {"bad": mid * math.exp(-spread), "middle": mid, "good": mid * math.exp(spread)}
        income = 0.0
        for s in stocks:
            if s["dps"]:
                g = _clip(s["dividend_growth"] or 0, 0, 10) / 100
                income += s["dps"] * s["shares"] * (1 + g) ** yrs
        forecast.append({"years": yrs, **{k: round(v, 2) for k, v in cases.items()},
                         **{f"{k}_gain": round(v - total, 2) for k, v in cases.items()},
                         **{f"{k}_yearly": round(((v / total) ** (1 / yrs) - 1) * 100, 2) for k, v in cases.items()},
                         "dividends_that_year": round(income, 2)})

    for s in stocks:
        s.pop("returns")
    return {"total": total, "risk": risk, "risk_label": label,
            "parts": [{"name": n, "score": sc, "weight": w, "detail": d} for n, sc, w, d in parts],
            "vol": vol, "max_drawdown": max_dd, "beta": beta, "past_yearly": past, "bench_yearly": bench_ret,
            "months": len(pr), "effective_n": eff_n, "sectors": sorted(sectors.items(), key=lambda kv: -kv[1]),
            "expected": mu, "forecast": forecast, "stocks": stocks, "errors": errors,
            "note": "Not a prediction. The middle case grows the portfolio at its expected return; the bad and good "
                    "cases are the 10th and 90th percentile outcomes if prices swing as much as they have over the last "
                    "5 years. Expected returns come from each company's cash yield and revenue growth, averaged with "
                    "the long-run market return. Past volatility and growth may not repeat."}

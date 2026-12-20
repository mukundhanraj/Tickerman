"""One stock, StockNest-style: price, the Multiples & Size panel, 5-year valuation bands, the 6-part score
compared with industry peers (and its history), and the 8-K event list in plain English."""
import html
import re
from datetime import date, timedelta

from core.http import get_text
from core.registry import route
from sources import financials, market, prices
from sources.sec_edgar import EIGHT_K_ITEMS, IMPORTANT_8K, SEC, recent_filings, resolve, submissions

BAND_KEYS = [("pe", "P/E", "net_income"), ("ps", "P/S", "revenue"), ("pocf", "P/OCF", "operating_cash_flow"),
             ("pfcf", "P/FCF", "free_cash_flow"), ("pb", "P/B", "equity"), ("ev_ebitda", "EV/EBITDA", "ebitda")]


def _shares(row, fin, current=False):
    if current and fin.get("shares_outstanding"):
        return fin["shares_outstanding"]  # the cover-page count from the newest filing
    return row.get("shares_outstanding") or row.get("shares_diluted") or fin.get("shares_outstanding")


def valuation_at(row, price, fin, current=False):
    """Price multiples for one TTM row at one price. current=True uses today's share count."""
    sh = _shares(row, fin, current)
    if not price or not sh:
        return {}
    mcap = price * sh
    ev = mcap + (row.get("total_debt") or 0) - (row.get("cash") or 0) - (row.get("short_term_investments") or 0)
    out = {"market_cap": mcap, "ev": ev}
    for key, _, base in BAND_KEYS:
        v = row.get(base)
        num = ev if key == "ev_ebitda" else mcap
        out[key] = num / v if v and v > 0 else None
    out["dividend_yield"] = (row.get("dividends_paid") or 0) / mcap * 100 if row.get("dividends_paid") else None
    out["buyback_yield"] = (row.get("buybacks") or 0) / mcap * 100 if row.get("buybacks") else None
    sy = (row.get("dividends_paid") or 0) + (row.get("buybacks") or 0)
    out["shareholder_yield"] = sy / mcap * 100 if sy else None
    out["fcf_yield"] = row["free_cash_flow"] / mcap * 100 if row.get("free_cash_flow") is not None else None
    out["earnings_yield"] = row["net_income"] / mcap * 100 if row.get("net_income") is not None else None
    return out


def _ttm_known_at(ttm, day, lag=45):
    """The latest TTM figures the market could have known on a day (results come out about 45 days after quarter end)."""
    cutoff = (date.fromisoformat(day) - timedelta(days=lag)).isoformat()
    best = None
    for r in ttm:
        if r["end"] <= cutoff:
            best = r
    return best


def _pctile(values, v):
    if v is None or not values:
        return None
    return sum(1 for x in values if x < v) / len(values)


def bands(fin, hist, price):
    """Where today's multiples sit in their own 5-year range."""
    ttm, rows = fin["ttm"], hist["rows"]
    if not ttm or not rows:
        return []
    today = date.today()
    series = {k: [] for k, _, _ in BAND_KEYS}
    for m in range(60, 0, -1):
        day = date(today.year, today.month, 1) - timedelta(days=1)
        y, mo = day.year, day.month - (m - 1)
        while mo <= 0:
            mo += 12
            y -= 1
        d = date(y, mo, 28).isoformat()
        r = _ttm_known_at(ttm, d)
        p = prices.close_on(rows, d)
        if not r or not p:
            continue
        v = valuation_at(r, p, fin)
        for k in series:
            if v.get(k):
                series[k].append({"d": d, "v": v[k]})
    now = valuation_at(ttm[-1], price, fin, True)
    out = []
    for key, label, _ in BAND_KEYS:
        vals = sorted(x["v"] for x in series[key])
        cur = now.get(key)
        if len(vals) < 12 or cur is None:
            out.append({"key": key, "label": label, "current": cur, "enough": False})
            continue
        q = lambda f: vals[min(len(vals) - 1, int(f * (len(vals) - 1)))]
        pct = _pctile(vals, cur)
        tag = "Undervalued" if pct <= 0.33 else "Overvalued" if pct >= 0.67 else "Fairly valued"
        out.append({"key": key, "label": label, "current": cur, "enough": True, "p0": vals[0], "p25": q(0.25),
                    "p50": q(0.5), "p75": q(0.75), "p100": vals[-1], "percentile": pct, "tag": tag,
                    "series": series[key]})
    return out


def _company_values(row, val):
    v = dict(row.get("ratios") or {})
    v.update({k: val.get(k) for k in ("pe", "ps", "pb", "pocf", "pfcf", "ev_ebitda", "dividend_yield",
                                       "buyback_yield", "shareholder_yield", "fcf_yield")})
    return v


def scorecard(fin, hist, price, band_list):
    t = market.table()
    rows = (t or {}).get("rows", [])
    if rows:
        dists, label = market.group_dists(t, fin.get("sic"), fin["cik"])
    else:
        dists, label = {}, "market table still building"
    own = {b["key"]: round((1 - b["percentile"]) * 5, 1) for b in band_list if b.get("enough")}
    ttm = fin["ttm"]
    if not ttm:
        return None, []
    val = valuation_at(ttm[-1], price, fin, True)
    now = market.score(_company_values(ttm[-1], val), dists, own)
    now["peers"] = label
    now["peer_note"] = ("Each number is rated 0-5 by where it falls among peers: 5 means better than all of them. "
                        "Valuation is rated against peers when their prices are known, otherwise against the "
                        "stock's own 5-year range.")
    history = []
    for r in ttm:
        if r["end"] < "2017-01-01":
            continue
        p = prices.close_on(hist["rows"], r["end"]) if hist else None
        s = market.score(_company_values(r, valuation_at(r, p, fin)), dists)
        history.append({"end": r["end"], "price": p, "overall": s["overall"],
                        **{cid: c["score"] for cid, c in s["categories"].items()}})
    return now, history


def multiples(fin, hist, quote, val):
    ttm = fin["ttm"]
    r = ttm[-1] if ttm else {}
    x = r.get("ratios") or {}
    eps = r.get("eps_diluted")
    pe = val.get("pe")
    peg = lambda g: pe / g if pe and g and g > 0 else None
    return {
        "market_cap": val.get("market_cap"), "ev": val.get("ev"), "pe": pe, "ps": val.get("ps"), "pb": val.get("pb"),
        "pocf": val.get("pocf"), "pfcf": val.get("pfcf"), "ev_ebitda": val.get("ev_ebitda"),
        "eps_ttm": eps, "eps_cagr_3y": x.get("eps_cagr_3y"), "peg_3y": peg(x.get("eps_cagr_3y")),
        "peg_5y": peg(x.get("eps_cagr_5y")), "revenue_ttm": r.get("revenue"), "revenue_growth": x.get("revenue_growth"),
        "revenue_cagr_3y": x.get("revenue_cagr_3y"), "fcf_growth": x.get("fcf_growth"), "fcf_margin": x.get("fcf_margin"),
        "net_margin": x.get("net_margin"), "gross_margin": x.get("gross_margin"), "dividend_yield": val.get("dividend_yield"),
        "dps": x.get("dps"), "fcf_payout": x.get("fcf_payout"), "dividend_growth": x.get("dividend_growth"),
        "fcf_yield": val.get("fcf_yield"), "high_52w": quote.get("high_52w"), "low_52w": quote.get("low_52w"),
        "shares": _shares(r, fin, True), "ttm_end": r.get("end"),
    }


@route("stock/overview", "A stock's price, multiples, 5-year valuation bands and peer-compared score")
def overview(ticker):
    fin = financials.load(ticker)
    price_error, hist, quote = None, None, {}
    try:
        hist = prices.history(fin["ticker"] or ticker)
        quote = prices.quote(fin["ticker"] or ticker)
    except Exception as exc:
        price_error = str(exc)
    price = quote.get("price")
    band_list = bands(fin, hist, price) if hist else []
    val = valuation_at(fin["ttm"][-1], price, fin, True) if fin["ttm"] and price else {}
    mult = multiples(fin, hist, quote, val)
    pe_band = next((b for b in band_list if b["key"] == "pe" and b.get("enough")), None)
    mult["pe_median_5y"] = pe_band["p50"] if pe_band else None
    t = market.table()
    row = next((r for r in (t or {}).get("rows", []) if r["cik"] == fin["cik"]), {})
    if not row.get("next_earnings"):
        try:
            sub, _ = submissions(fin["cik"])
            row = dict(row, **market.earnings_dates(sub))
        except Exception:
            pass
    sc, history = scorecard(fin, hist, price, band_list)
    q = fin["quarterly"][-12:]
    return {"ticker": fin["ticker"], "name": fin["name"], "cik": fin["cik"], "industry": fin["industry"],
            "sic": fin["sic"], "exchange": fin["exchange"], "website": fin["website"], "quote": quote,
            "price_error": price_error, "price_source": hist["source"] if hist else None,
            "multiples": mult, "bands": band_list, "score": sc, "score_history": history,
            "next_earnings": row.get("next_earnings"), "last_earnings": row.get("last_earnings"),
            "quarters": [{"end": r["end"], "revenue": r.get("revenue"), "net_income": r.get("net_income"),
                          "operating_cash_flow": r.get("operating_cash_flow"), "free_cash_flow": r.get("free_cash_flow")}
                         for r in q],
            "ttm": fin["ttm"][-20:], "market_ready": bool(t)}


# ---------- events (8-K) ----------

ITEM_EXPLAIN = {
    "1.01": "The company signed an important contract (a big customer deal, loan, partnership or merger agreement).",
    "1.02": "An important contract ended early.",
    "1.03": "The company filed for bankruptcy or receivership.",
    "1.05": "The company had a cybersecurity incident serious enough to report.",
    "2.01": "The company finished buying or selling a significant business or assets.",
    "2.02": "Quarterly or yearly results were released (the press release is usually attached).",
    "2.03": "The company took on significant new debt or a lease.",
    "2.04": "Something triggered faster repayment of debt (often a covenant breach).",
    "2.05": "The company announced restructuring, layoffs or exit costs.",
    "2.06": "The company wrote down the value of an asset (an impairment).",
    "3.01": "The stock exchange warned the company it may be delisted, or it is moving listing.",
    "3.02": "The company sold shares privately (dilutes existing owners).",
    "3.03": "Shareholders' rights changed.",
    "4.01": "The company changed its auditor.",
    "4.02": "Past financial statements should no longer be relied on (a restatement is coming). A serious warning sign.",
    "5.01": "Control of the company changed hands.",
    "5.02": "A director or senior executive joined, left, or got a new pay deal.",
    "5.03": "The company changed its charter, bylaws or fiscal year.",
    "5.07": "Results of a shareholder vote (usually the annual meeting).",
    "5.08": "Shareholders can nominate directors (date set).",
    "7.01": "Information shared under fair-disclosure rules, such as an investor presentation.",
    "8.01": "Other news the company chose to report.",
    "9.01": "Exhibits attached (press releases, contracts, financial statements).",
}


@route("stock/events", "A stock's 8-K events, tagged and explained in plain English")
def events(ticker, count="40"):
    who = resolve(ticker)
    sub, at = submissions(who["cik"])
    out = []
    for f in recent_filings(sub, {"8-K", "8-K/A"}, int(count)):
        codes = [c.strip() for c in (f["items"] or "").split(",") if c.strip()]
        f["tags"] = [{"code": c, "label": EIGHT_K_ITEMS.get(c, f"Item {c}"), "explain": ITEM_EXPLAIN.get(c, "")}
                     for c in codes if c != "9.01"] or [{"code": "9.01", "label": "Exhibits", "explain": ITEM_EXPLAIN["9.01"]}]
        f["important"] = any(c in IMPORTANT_8K for c in codes)
        out.append(f)
    return {"fetched_at": at, "ticker": who["ticker"], "events": out}


def _text(html_src):
    s = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", html_src)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", line).strip() for line in s.split("\n") if line.strip()]


@route("stock/event-text", "The opening paragraphs of one 8-K, after its first Item heading")
def event_text(url):
    if not url.startswith(SEC + "/Archives/"):
        raise ValueError("Only SEC filing documents can be read")
    text, _ = get_text(url, ttl="forever")
    lines = _text(text)
    start = next((i for i, l in enumerate(lines) if re.match(r"(?i)^item\s*\d\.\d\d", l)), 0)
    paras = [l for l in lines[start:] if len(l) > 60 and not re.match(r"(?i)^(item\s*9\.01|signature)", l)]
    return {"paragraphs": paras[:4]}

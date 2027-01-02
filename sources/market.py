"""The market table: one row of yearly fundamentals for every listed US company, from the SEC's XBRL "frames"
(one file per line item covering every company), plus each large company's industry code (SIC), its estimated
next earnings date, and a recent share price.

It powers the screener, peer comparison in the scores, and the earnings calendar. Building it from scratch takes
5-15 minutes, so it is built in the background and kept for a day. On the hosted site a nightly GitHub Action
builds data/market.json (tools/build_market.py) so pages never wait for it.
"""
import bisect
import json
import math
import re
import statistics
import threading
import time
from collections import Counter
from datetime import date, timedelta

import config
from core.http import get_json
from core.registry import route
from sources import prices
from sources.sec_edgar import _tickers, cik10, submissions

REV_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense"]
NI_TAGS = ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"]
DURATION = {  # field: tags (first found per company wins)
    "revenue": REV_TAGS, "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    "gross_profit": ["GrossProfit"], "operating_income": ["OperatingIncomeLoss"], "net_income": NI_TAGS,
    "ocf": ["NetCashProvidedByUsedInOperatingActivities"], "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "sbc": ["ShareBasedCompensation"], "dividends": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"],
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"], "interest": ["InterestExpense", "InterestExpenseNonoperating"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization"],
    "eps": ["EarningsPerShareDiluted"], "income_tax": ["IncomeTaxExpenseBenefit"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"],
}
SHARE_TAGS = ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"]
CHECKED = ("revenue", "net_income", "operating_income", "ocf", "eps")   # line items a proxy statement can repeat
PREV = {"revenue", "gross_profit", "operating_income", "net_income", "ocf", "capex", "eps", "dividends"}
INSTANT = {
    "assets": ["Assets"], "liabilities": ["Liabilities"], "equity": ["StockholdersEquity"],
    "current_assets": ["AssetsCurrent"], "current_liabilities": ["LiabilitiesCurrent"],
    "lt_debt": ["LongTermDebtNoncurrent", "LongTermDebt"], "st_debt": ["LongTermDebtCurrent", "DebtCurrent"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"], "inventory": ["InventoryNet"],
    "receivables": ["AccountsReceivableNetCurrent"],
}
SIC_TOP_N = 2000      # industry codes and earnings dates are looked up for the largest companies by revenue
MARKET_FILE = config.DATA_DIR / "market.json"
CACHE_FILE = config.CACHE_DIR / "market.json"
MAX_AGE = 3 * 24 * 3600

_state = {"table": None, "building": False, "progress": "", "error": "", "loaded_at": 0}
_lock = threading.Lock()


def frame_year(today=None):
    today = today or date.today()
    return today.year - 1 if today.month >= 4 else today.year - 2


def _frame(taxonomy, tag, unit, period):
    try:
        data, _ = get_json(f"https://data.sec.gov/api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json", ttl="slow")
        return {int(r["cik"]): r for r in data.get("data", [])}
    except Exception:
        return {}


def _collect(fields, period, unit_for, progress):
    """-> ({cik: {field: value}}, {cik: {field: (tag, SEC row, replaced a smaller one)}})."""
    out, src = {}, {}
    for field, tags in fields.items():
        progress(f"line items: {field} ({period})")
        for tag in tags:
            for cik, r in _frame("us-gaap", tag, unit_for(field), period).items():
                row = out.setdefault(cik, {})
                if field not in row:
                    row[field] = r["val"]
                    src.setdefault(cik, {})[field] = (tag, r, False)
                elif tag == "Revenues" and r["val"] > row[field] * 1.02:
                    # contract revenue leaves out rentals, insurance premiums, interest...: the total is the larger one
                    row[field] = r["val"]
                    src[cik][field] = (tag, r, True)
                row.setdefault("name", r.get("entityName"))
    return out, src


def _filed_value(cik, tag, row, unit):
    """The value from the company's own report for the same period, skipping proxy statements (forms 14A and 14C).
    None if only proxy statements have it. Raises if SEC can't be read."""
    data, _ = get_json(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik10(cik)}/us-gaap/{tag}.json", ttl="slow")
    same, near = [], []
    for f in data.get("units", {}).get(unit, []):
        if "14A" in f.get("form", "") or "14C" in f.get("form", "") or not f.get("start"):
            continue
        off = [abs((date.fromisoformat(f[k]) - date.fromisoformat(row[k])).days) for k in ("start", "end")]
        if max(off) <= 31:
            (near if max(off) else same).append((f["filed"], f["val"]))
    hits = same or near
    return max(hits)[1] if hits else None


def _repair(vals, src, weighted, ciks, period, progress):
    """SEC's frames keep the value from the newest filing. That can be a proxy statement, whose pay-versus-performance
    table repeats net income (often mis-scaled: 1,325 for $1,325 million). Such values come from another filing than
    the rest of the row, or don't fit EPS x average shares; re-read those from the annual report."""
    fixed = []
    other_ni = [_frame("us-gaap", t, "USD", period) for t in NI_TAGS[1:]]
    for n, cik in enumerate(ciks):
        if n % 500 == 0:
            progress(f"checking figures against the annual reports: {n}/{len(ciks)}")
        row, where = vals.get(cik, {}), src.get(cik, {})
        accns = Counter(r.get("accn") for _, r, _ in where.values())
        main = accns.most_common(1)[0][0] if accns else None
        for field in CHECKED:
            if field not in where:
                continue
            tag, r, _ = where[field]
            odd, broken, fits = r.get("accn") != main, False, False
            if field == "net_income" and weighted.get(cik) and row.get("eps"):
                x = row[field] / (weighted[cik] * row["eps"])
                fits = 1 / 3 < x < 3
                broken = not fits
                odd = broken or (odd and not 0.9 < x < 1.1)
            if not odd or not r.get("start"):
                continue
            try:
                v = _filed_value(cik, tag, r, "USD/shares" if field == "eps" else "USD")
            except Exception:
                if broken:  # can't confirm it, and it doesn't add up: a gap is better than a wrong figure
                    del row[field]
                continue
            if v is None and field == "net_income":  # some companies use another tag in the annual report
                v = next((f[cik]["val"] for f in other_ni if cik in f and f[cik].get("accn") == main), None)
                if v is None and (fits or not broken and abs(row[field]) >= 1e6):
                    continue
            if v == row[field]:
                continue
            fixed.append((cik, field, row[field], v))
            if v is None:
                del row[field]
            else:
                row[field] = v
    return fixed


def _one_revenue(cur, prev, src, src_prev):
    """Revenue growth must compare the same line item in both years."""
    for cik, c in cur.items():
        p = prev.get(cik, {})
        if "revenue" not in c or "revenue" not in p:
            continue
        (t, _, total), (tp, _, total_prev) = src[cik]["revenue"], src_prev[cik]["revenue"]
        if t != tp and (total or total_prev):   # all revenue against contract revenue only
            del p["revenue"]


def _thousands_apart(a, b):
    """True when two share counts differ by about 1,000 or 1,000,000 times: one was filed in the wrong scale."""
    k = abs(math.log10(a / b))
    return any(abs(k - n) < 0.2 for n in (3, 6))


def share_count(reported, weighted, implied):
    """Shares for the market cap. reported: counts on the covers of recent quarterly reports, newest first. The newest one
    comes first (it follows splits and share sales), then net income / EPS. weighted: the year's average count.
    A count in the wrong scale, or for only one of several share classes, is spotted by comparing it with the others."""
    implied = implied if implied and implied > 0 else None
    refs = [v for v in (implied, weighted) if v and v > 0]
    if reported and reported[0] > 0:
        if refs and all(_thousands_apart(reported[0], v) for v in refs):
            return implied or max(reported[0], weighted)
        if len(refs) == 2 and 0.8 < implied / weighted < 1.25 and max(reported) < 0.6 * weighted:
            return implied   # never close to the year's average, so not a reverse split: one share class only
        return reported[0]
    if implied and weighted and weighted > 0 and not 1 / 30 < implied / weighted < 30:
        # an average count filed in thousands is common; any other mismatch can't be settled
        return implied if implied > weighted and _thousands_apart(implied, weighted) else None
    return implied


def _reported_shares(today=None):
    """{cik: [shares outstanding, newest first]} from the covers of the latest reports. Only companies that report every quarter: annual
    filers are mostly foreign, and their share count doesn't match the price of the US-listed certificate (ADR)."""
    today = today or date.today()
    q = today.year * 4 + (today.month - 1) // 3
    frames = [_frame("dei", "EntityCommonStockSharesOutstanding", "shares", f"CY{n // 4}Q{n % 4 + 1}I") for n in range(q, q - 6, -1)]
    out = {}
    for cik in set().union(*frames):
        have = [cik in f for f in frames]
        if any(a and b for a, b in zip(have, have[1:])):
            out[cik] = [f[cik]["val"] for f in frames if cik in f]
    return out


def build_table(progress=lambda s: None, with_sic=True, with_prices=True):
    y = frame_year()
    unit = lambda f: "USD-per-shares" if f == "eps" else "USD"
    cur, src = _collect(DURATION, f"CY{y}", unit, progress)
    prev, src_prev = _collect({k: v for k, v in DURATION.items() if k in PREV}, f"CY{y - 1}", unit, progress)
    inst, _ = _collect(INSTANT, f"CY{y}Q4I", unit, progress)
    inst_prev, _ = _collect({"equity": INSTANT["equity"], "assets": INSTANT["assets"]}, f"CY{y - 1}Q4I", unit, progress)
    tick = {}
    for t in _tickers():
        tick.setdefault(int(t["cik_str"]), (t["ticker"], t["title"]))
    weighted = {}
    for vals, source, year in ((cur, src, y), (prev, src_prev, y - 1)):
        avg = _collect({"n": SHARE_TAGS}, f"CY{year}", lambda f: "shares", progress)[0]
        weighted[year] = {cik: v["n"] for cik, v in avg.items()}
        fixed = _repair(vals, source, weighted[year], list(tick), f"CY{year}", progress)
        progress(f"corrected {len(fixed)} figures for {len({f[0] for f in fixed})} companies ({year})")
    _one_revenue(cur, prev, src, src_prev)
    reported = _reported_shares()
    quarterly = _frame("us-gaap", "Assets", "USD", f"CY{y + 1}Q1I")
    rows = []
    for cik, (ticker, title) in tick.items():
        c = cur.get(cik, {})
        if c.get("revenue") is None and c.get("net_income") is None:
            continue
        r = {"cik": cik10(cik), "ticker": ticker, "name": title, "year": y}
        r.update({k: v for k, v in c.items() if k != "name"})
        r.update({k: v for k, v in inst.get(cik, {}).items() if k != "name"})
        r.update({f"{k}_prev": v for k, v in prev.get(cik, {}).items() if k != "name"})
        r.update({f"{k}_prev": v for k, v in inst_prev.get(cik, {}).items() if k != "name"})
        implied = r["net_income"] / r["eps"] if r.get("net_income") and r.get("eps") else None
        if cik not in quarterly and src.get(cik, {}).get("net_income", ("",))[0] != NI_TAGS[0]:
            implied = None   # annual filer, mostly foreign: its shares may not match the price of the US certificate (ADR)
        # a preferred share's price says nothing about the common shares
        r["shares_out"] = None if re.search(r"-P[A-Z]?$", ticker) else share_count(reported.get(cik), weighted[y].get(cik), implied)
        rows.append(r)
    rows.sort(key=lambda r: -(r.get("revenue") or 0))
    if with_sic:
        for i, r in enumerate(rows[:SIC_TOP_N]):
            if i % 50 == 0:
                progress(f"industries and earnings dates: {i}/{min(SIC_TOP_N, len(rows))}")
            try:
                sub, _ = submissions(r["cik"])
            except Exception:
                continue
            try:
                r["sic"] = sub.get("sic") or ""
                r["industry"] = sub.get("sicDescription") or ""
                r["exchange"] = ", ".join(e for e in (sub.get("exchanges") or []) if e)
                r.update(earnings_dates(sub))
            except Exception as exc:  # one odd SEC record must not stop the whole build
                progress(f"skipped details for {r.get('ticker')}: {exc}")
    if with_prices:
        progress("share prices")
        add_prices(rows)
    return {"built": time.time(), "year": y, "rows": rows}


def earnings_dates(sub):
    """Earnings releases are 8-Ks with item 2.02. Next date = same quarter a year later (companies keep a rhythm)."""
    rec = sub.get("filings", {}).get("recent", {})
    days = sorted({rec["filingDate"][i] for i, f in enumerate(rec.get("form", []))
                   if f == "8-K" and "2.02" in (rec.get("items", [""] * (i + 1))[i] or "")})
    if not days:
        days = sorted({rec["filingDate"][i] for i, f in enumerate(rec.get("form", [])) if f in ("10-Q", "10-K")})
    if not days:
        return {}
    today = date.today()
    cands = []
    for d in days:
        nd = date.fromisoformat(d) + timedelta(days=364)
        if nd >= today - timedelta(days=3):
            cands.append(nd)
    nxt = min(cands) if cands else date.fromisoformat(days[-1]) + timedelta(days=91)
    while nxt < today - timedelta(days=3):
        nxt += timedelta(days=91)
    if nxt.weekday() == 5:
        nxt -= timedelta(days=1)  # a Saturday estimate becomes Friday
    elif nxt.weekday() == 6:
        nxt += timedelta(days=1)  # Sunday becomes Monday
    return {"last_earnings": days[-1], "next_earnings": nxt.isoformat()}


def add_prices(rows):
    """Recent close for every ticker, 20 at a time from Yahoo's spark data. Missing prices just leave gaps."""
    syms = [r["ticker"] for r in rows if r.get("ticker")]
    got = {}
    for i in range(0, len(syms), 20):
        batch = syms[i:i + 20]
        try:
            data, _ = get_json("https://query1.finance.yahoo.com/v7/finance/spark", ttl="daily",
                               params={"symbols": ",".join(prices._yahoo_symbol(s) for s in batch),
                                       "range": "5d", "interval": "1d"})
        except Exception:
            continue
        for res in (data.get("spark") or {}).get("result") or []:
            resp = (res.get("response") or [{}])[0]
            p = (resp.get("meta") or {}).get("regularMarketPrice")
            if p:
                got[res.get("symbol", "").replace("-", ".")] = p
    for r in rows:
        p = got.get(r["ticker"]) or got.get(r["ticker"].replace("-", "."))
        if p:
            r["price"] = p
    return len(got)


# ---------- loading ----------

def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def table(wait=False):
    """The market table, or None while it is being built (a build starts in the background)."""
    with _lock:
        t = _state["table"]
        if t and time.time() - t["built"] < MAX_AGE:
            return t
        for path in (CACHE_FILE, MARKET_FILE):
            data = _read(path) if path.exists() else None
            if data and (not t or data["built"] > t["built"]):
                t = data
        if t:
            for r in t["rows"]:
                r.update(metrics(r))
            _state["table"] = t
        stale = not t or time.time() - t["built"] > MAX_AGE
        if stale and not _state["building"] and not config.HOSTED:
            _state["building"] = True
            threading.Thread(target=_build_bg, daemon=True).start()
    if wait and not t:
        while _state["building"]:
            time.sleep(1)
        return _state["table"]
    return t


def _build_bg():
    try:
        def progress(s):
            _state["progress"] = s
        t = build_table(progress)
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(t), encoding="utf-8")
        for r in t["rows"]:
            r.update(metrics(r))
        _state["table"] = t
        _state["error"] = ""
    except Exception as exc:
        _state["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        _state["building"] = False


def _d(a, b):
    return None if a is None or not b else a / b


def _p(a, b):
    v = _d(a, b)
    return None if v is None else v * 100


def _g(a, b):
    return None if a is None or b is None or b <= 0 else (a / b - 1) * 100


def metrics(r):
    """Ratios for one market row, named like the per-company ratios so the two can be compared."""
    rev, ni, ocf = r.get("revenue"), r.get("net_income"), r.get("ocf")
    fcf = None if ocf is None else ocf - (r.get("capex") or 0)
    fcf_prev = None if r.get("ocf_prev") is None else r["ocf_prev"] - (r.get("capex_prev") or 0)
    eq = r.get("equity")
    debt = None if r.get("lt_debt") is None and r.get("st_debt") is None else (r.get("lt_debt") or 0) + (r.get("st_debt") or 0)
    ebitda = None if r.get("operating_income") is None or r.get("da") is None else r["operating_income"] + r["da"]
    gp = r.get("gross_profit")
    if gp is None and rev is not None and r.get("cost_of_revenue") is not None:
        gp = rev - r["cost_of_revenue"]
    # a table built before share counts were added has no shares_out
    shares = r["shares_out"] if "shares_out" in r else _d(ni, r.get("eps")) if r.get("eps") and ni else None
    if shares is not None and shares <= 0:
        shares = None
    price = r.get("price")
    mcap = price * shares if price and shares else None
    if mcap and mcap > 1e9 and r.get("assets") and mcap > 5000 * r["assets"]:
        mcap = None   # not believable: usually a US certificate (ADR) that stands for many foreign shares
    tax = _d(r.get("income_tax"), r.get("pretax"))
    tax = 0.21 if tax is None else min(max(tax, 0), 0.5)
    invested = None if eq is None else eq + (debt or 0) - (r.get("cash") or 0)
    nopat = None if r.get("operating_income") is None else r["operating_income"] * (1 - tax)
    cap_emp = None if r.get("assets") is None or r.get("current_liabilities") is None else r["assets"] - r["current_liabilities"]
    ev = None if mcap is None else mcap + (debt or 0) - (r.get("cash") or 0)
    pos = lambda v: v if v is not None and v > 0 else None
    m = {
        "fcf": fcf, "ebitda": ebitda, "market_cap": mcap, "shares": shares,
        "gross_margin": _p(gp, rev), "operating_margin": _p(r.get("operating_income"), rev), "net_margin": _p(ni, rev),
        "ocf_margin": _p(ocf, rev), "fcf_margin": _p(fcf, rev), "ebitda_margin": _p(ebitda, rev),
        "cash_conversion": _d(ocf, ni) if ni and ni > 0 else None,
        "roe": _p(ni, eq) if eq and eq > 0 else None, "roa": _p(ni, r.get("assets")),
        "roic": _p(nopat, invested) if invested and invested > 0 else None,
        "roce": _p(r.get("operating_income"), cap_emp) if cap_emp and cap_emp > 0 else None,
        "asset_turnover": _d(rev, r.get("assets")), "receivables_turnover": _d(rev, r.get("receivables")),
        "inventory_turnover": _d(r.get("cost_of_revenue"), r.get("inventory")),
        "capex_to_revenue": _p(r.get("capex"), rev), "sbc_to_revenue": _p(r.get("sbc"), rev),
        "current_ratio": _d(r.get("current_assets"), r.get("current_liabilities")),
        "quick_ratio": _d(None if r.get("current_assets") is None else r["current_assets"] - (r.get("inventory") or 0), r.get("current_liabilities")),
        "cash_ratio": _d(r.get("cash"), r.get("current_liabilities")), "equity_ratio": _d(eq, r.get("assets")),
        "assets_to_liabilities": _d(r.get("assets"), r.get("liabilities")),
        "liabilities_to_equity": _d(r.get("liabilities"), eq) if eq and eq > 0 else None,
        "debt_to_equity": _d(debt, eq) if eq and eq > 0 else None,
        "debt_to_ebitda": _d(debt, ebitda) if ebitda and ebitda > 0 else None,
        "interest_coverage": _d(r.get("operating_income"), r.get("interest")) if r.get("interest") else None,
        "payout_ratio": _p(r.get("dividends"), ni) if ni and ni > 0 else None,
        "fcf_payout": _p(r.get("dividends"), fcf) if fcf and fcf > 0 else None,
        "ocf_payout": _p(r.get("dividends"), ocf) if ocf and ocf > 0 else None,
        "revenue_growth": _g(rev, r.get("revenue_prev")), "gross_profit_growth": _g(gp, r.get("gross_profit_prev")),
        "operating_income_growth": _g(r.get("operating_income"), r.get("operating_income_prev")),
        "net_income_growth": _g(ni, r.get("net_income_prev")), "ocf_growth": _g(ocf, r.get("ocf_prev")),
        "fcf_growth": _g(fcf, fcf_prev), "eps_growth": _g(r.get("eps"), r.get("eps_prev")),
        "book_value_growth": _g(eq, r.get("equity_prev")), "dividend_growth": _g(r.get("dividends"), r.get("dividends_prev")),
        # valuation (needs a price)
        "pe": pos(_d(mcap, ni)), "ps": pos(_d(mcap, rev)), "pb": pos(_d(mcap, eq)), "pocf": pos(_d(mcap, ocf)),
        "pfcf": pos(_d(mcap, fcf)), "ev_ebitda": pos(_d(ev, ebitda)),
        "dividend_yield": _p(r.get("dividends"), mcap), "buyback_yield": _p(r.get("buybacks"), mcap),
        "shareholder_yield": _p((r.get("dividends") or 0) + (r.get("buybacks") or 0), mcap) if mcap else None,
        "fcf_yield": _p(fcf, mcap),
    }
    return m


# ---------- scoring ----------

# (key, label, unit, higher_is_better)   unit: % = percent, pp shown as difference in points; x = multiple
CATEGORIES = {
    "profitability": ("Profitability", [
        ("gross_margin", "Gross margin", "%", True), ("operating_margin", "Operating margin", "%", True),
        ("net_margin", "Net margin", "%", True), ("ocf_margin", "Operating cash flow margin", "%", True),
        ("fcf_margin", "Free cash flow margin", "%", True), ("ebitda_margin", "EBITDA margin", "%", True),
        ("cash_conversion", "Cash conversion (OCF / net income)", "x", True), ("roe", "Return on equity", "%", True),
        ("roa", "Return on assets", "%", True)]),
    "growth": ("Growth", [
        ("revenue_growth", "Revenue growth", "%", True), ("gross_profit_growth", "Gross profit growth", "%", True),
        ("operating_income_growth", "Operating income growth", "%", True),
        ("net_income_growth", "Net income growth", "%", True), ("ocf_growth", "Operating cash flow growth", "%", True),
        ("fcf_growth", "Free cash flow growth", "%", True), ("eps_growth", "EPS growth", "%", True),
        ("book_value_growth", "Book value growth", "%", True)]),
    "management": ("Management", [
        ("roic", "Return on invested capital", "%", True), ("roce", "Return on capital employed", "%", True),
        ("asset_turnover", "Asset turnover", "x", True), ("receivables_turnover", "Receivables turnover", "x", True),
        ("inventory_turnover", "Inventory turnover", "x", True), ("capex_to_revenue", "Capex / revenue", "%", False),
        ("sbc_to_revenue", "Stock pay / revenue", "%", False)]),
    "health": ("Financial health", [
        ("current_ratio", "Current ratio", "x", True), ("quick_ratio", "Quick ratio", "x", True),
        ("cash_ratio", "Cash ratio", "x", True), ("equity_ratio", "Equity ratio", "x", True),
        ("assets_to_liabilities", "Assets / liabilities", "x", True),
        ("liabilities_to_equity", "Liabilities / equity", "x", False), ("debt_to_equity", "Debt / equity", "x", False),
        ("debt_to_ebitda", "Debt / EBITDA", "x", False), ("interest_coverage", "Interest coverage", "x", True)]),
    "dividends": ("Dividends", [
        ("dividend_yield", "Dividend yield", "%", True), ("shareholder_yield", "Shareholder yield", "%", True),
        ("buyback_yield", "Buyback yield", "%", True), ("payout_ratio", "Payout ratio (net income)", "%", False),
        ("fcf_payout", "Payout ratio (free cash flow)", "%", False), ("ocf_payout", "Payout ratio (operating cash flow)", "%", False),
        ("dividend_growth", "Dividend growth", "%", True)]),
    "valuation": ("Valuation", [
        ("pe", "P/E", "x", False), ("pocf", "Price / operating cash flow", "x", False),
        ("pfcf", "Price / free cash flow", "x", False), ("ps", "Price / sales", "x", False),
        ("pb", "Price / book", "x", False), ("ev_ebitda", "EV / EBITDA", "x", False)]),
}


def peers_for(sic, cik=None, rows=None):
    """-> (peer rows, label, group key). Narrowest industry group with at least 8 companies."""
    rows = rows if rows is not None else (table() or {}).get("rows", [])
    sic = str(sic or "")
    for n, label in ((4, "same industry"), (3, "similar industries"), (2, "same sector")):
        if len(sic) < n:
            continue
        group = [r for r in rows if str(r.get("sic", "")).startswith(sic[:n]) and r["cik"] != cik]
        if len(group) >= 8:
            return group, f"{len(group)} companies in the {label} (SIC {sic[:n]}{'x' * (4 - n)})", sic[:n]
    group = [r for r in rows if r["cik"] != cik and r.get("sic")] or [r for r in rows if r["cik"] != cik]
    return group, f"{len(group)} large US companies (not enough in the same industry)", "all"


ALL_KEYS = [k for _, ms in CATEGORIES.values() for k, *_ in ms]
VALUATION_KEYS = ("pe", "pocf", "pfcf", "ps", "pb", "ev_ebitda")


def distributions(peer_rows):
    out = {}
    for k in ALL_KEYS:
        vals = [r[k] for r in peer_rows if r.get(k) is not None]
        if k in VALUATION_KEYS:
            vals = [v for v in vals if v > 0]
        out[k] = sorted(vals)
    return out


def _rank(value, dist, higher):
    if value is None or not dist:
        return None
    lo, hi = bisect.bisect_left(dist, value), bisect.bisect_right(dist, value)
    p = (lo + 0.5 * (hi - lo)) / len(dist)
    return round((p if higher else 1 - p) * 5, 1)


def score(values, dists, valuation_fallback=None):
    """values: {metric: number} for the company; dists: distributions(peers). Each metric is rated 0-5 by
    where it falls among its peers (5 = better than all of them)."""
    cats = {}
    for cid, (label, metrics_) in CATEGORIES.items():
        items = []
        for key, mlabel, unit, higher in metrics_:
            v = values.get(key)
            dist = dists.get(key) or []
            if key in VALUATION_KEYS and v is not None and v <= 0:
                v = None
            med = dist[len(dist) // 2] if len(dist) >= 3 else None
            rating = _rank(v, dist, higher) if len(dist) >= 5 else None
            if rating is None and cid == "valuation" and valuation_fallback and key in valuation_fallback:
                rating = valuation_fallback[key]
            items.append({"key": key, "label": mlabel, "unit": unit, "value": v, "peer_median": med,
                          "rating": rating, "higher_is_better": higher, "peers_with_data": len(dist)})
        rated = [i["rating"] for i in items if i["rating"] is not None]
        cscore = round(sum(rated) / len(rated), 1) if rated else None
        if cid == "dividends" and not values.get("dividend_yield") and not values.get("payout_ratio"):
            cscore = None  # pays no dividend: left out of the overall score instead of counted as zero
        cats[cid] = {"label": label, "score": cscore, "metrics": items}
    got = [c["score"] for c in cats.values() if c["score"] is not None]
    overall = round(sum(got) / len(got), 1) if got else None
    return {"overall": overall, "label": verdict(overall), "categories": cats}


def verdict(s):
    if s is None:
        return "Not enough data"
    return "Excellent" if s >= 4.5 else "Good" if s >= 3.5 else "Fair" if s >= 2.5 else "Weak" if s >= 1.5 else "Poor"


# ---------- routes ----------

@route("market/status", "Whether the market table (screener, peers, calendar) is ready")
def status():
    t = table()
    return {"ready": bool(t), "building": _state["building"], "progress": _state["progress"], "error": _state["error"],
            "built": t["built"] if t else None, "companies": len(t["rows"]) if t else 0, "year": t["year"] if t else None,
            "with_prices": sum(1 for r in t["rows"] if r.get("price")) if t else 0}


SCREEN_FIELDS = ["cik", "ticker", "name", "sic", "industry", "exchange", "price", "market_cap", "revenue", "net_income",
                 "fcf", "next_earnings"] + [k for _, ms in CATEGORIES.values() for k, *_ in ms] + ["fcf_yield"]


def group_dists(t, sic, cik):
    """Peer distributions for a SIC code, cached per peer group (excluding the company itself barely matters)."""
    cache = t.setdefault("_dists", {})
    k = str(sic or "")
    if k not in cache:
        peers, label, _ = peers_for(sic, None, t["rows"])
        cache[k] = (distributions(peers), label)
    return cache[k]


def _scored_rows(t):
    if t.get("_scored"):
        return t["_scored"]
    out = []
    for r in t["rows"]:
        dists, _ = group_dists(t, r.get("sic"), r["cik"])
        s = score(r, dists)
        row = {k: r.get(k) for k in SCREEN_FIELDS}
        row["score"] = s["overall"]
        for cid, c in s["categories"].items():
            row[f"score_{cid}"] = c["score"]
        out.append(row)
    t["_scored"] = out
    return out


@route("screener/table", "Every company in the market table with its ratios and scores, for the screener")
def screener_table():
    t = table()
    if not t:
        return {"ready": False, **status()}
    rows = _scored_rows(t)
    return {"ready": True, "year": t["year"], "built": t["built"], "fields": SCREEN_FIELDS, "rows": rows}


@route("calendar/earnings", "Estimated earnings dates for a week (Monday date), from each company's past rhythm")
def earnings_calendar(week=""):
    t = table()
    if not t:
        return {"ready": False, **status()}
    start = date.fromisoformat(week) if week else date.today() - timedelta(days=date.today().weekday())
    start -= timedelta(days=start.weekday())
    days = [(start + timedelta(days=i)).isoformat() for i in range(5)]
    out = {d: [] for d in days}
    for r in t["rows"]:
        d = r.get("next_earnings")
        if d in out:
            m = r.get("market_cap") or metrics(r).get("market_cap")
            out[d].append({"ticker": r["ticker"], "name": r["name"], "market_cap": m, "eps_last_year": r.get("eps"),
                           "last_earnings": r.get("last_earnings")})
    for d in out:
        out[d].sort(key=lambda x: -(x["market_cap"] or 0))
    return {"ready": True, "week": days[0], "days": out,
            "note": "Estimated: the SEC doesn't publish future dates, so each date is the same quarter's report a year "
                    "earlier, moved forward 52 weeks. Companies usually keep this rhythm, but check their investor page."}

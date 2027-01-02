"""Full financial statements from SEC XBRL company facts: quarterly, annual and trailing twelve months (TTM),
plus 60+ ratios for every period.

Quarterly figures come straight from 10-Qs where a 3-month number is filed. Where only year-to-date numbers
exist (cash-flow statements always work this way, and Q4 is never filed on its own), each quarter is the
difference between consecutive year-to-date totals that share a start date. Free, no key.
"""
from datetime import date

from core.http import get_json
from core.registry import route
from sources.sec_edgar import resolve, submissions

# key: (label, statement, [tags tried in order], kind)   kind: d = over a period, i = at a date, eps, sh = shares
ITEMS = {
    # income statement
    "revenue": ("Revenue", "income", ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                                      "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense",
                                      "InterestAndDividendIncomeOperating", "Revenue"], "d"),
    "cost_of_revenue": ("Cost of revenue", "income", ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
                                                      "CostOfServices", "CostOfSales"], "d"),
    "gross_profit": ("Gross profit", "income", ["GrossProfit"], "d"),
    "rnd": ("Research & development", "income", ["ResearchAndDevelopmentExpense",
                                                 "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"], "d"),
    "sga": ("Selling, general & admin", "income", ["SellingGeneralAndAdministrativeExpense",
                                                   "GeneralAndAdministrativeExpense"], "d"),
    "operating_expenses": ("Operating expenses", "income", ["OperatingExpenses", "CostsAndExpenses"], "d"),
    "operating_income": ("Operating income", "income", ["OperatingIncomeLoss"], "d"),
    "interest_expense": ("Interest expense", "income", ["InterestExpense", "InterestExpenseNonoperating",
                                                        "InterestExpenseDebt", "InterestPaidNet"], "d"),
    "pretax_income": ("Pre-tax income", "income", [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic"], "d"),
    "income_tax": ("Income tax", "income", ["IncomeTaxExpenseBenefit"], "d"),
    "net_income": ("Net income", "income", ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"], "d"),
    "eps_basic": ("EPS (basic)", "income", ["EarningsPerShareBasic"], "eps"),
    "eps_diluted": ("EPS (diluted)", "income", ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"], "eps"),
    "shares_diluted": ("Diluted shares (average)", "income", ["WeightedAverageNumberOfDilutedSharesOutstanding",
                                                               "WeightedAverageNumberOfSharesOutstandingBasicAndDiluted"], "shd"),
    # balance sheet
    "cash": ("Cash & equivalents", "balance", ["CashAndCashEquivalentsAtCarryingValue",
                                               "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"], "i"),
    "short_term_investments": ("Short-term investments", "balance", ["ShortTermInvestments", "MarketableSecuritiesCurrent",
                                                                     "AvailableForSaleSecuritiesDebtSecuritiesCurrent"], "i"),
    "receivables": ("Receivables", "balance", ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"], "i"),
    "inventory": ("Inventory", "balance", ["InventoryNet", "InventoryFinishedGoodsNetOfReserves"], "i"),
    "current_assets": ("Current assets", "balance", ["AssetsCurrent"], "i"),
    "ppe": ("Property, plant & equipment", "balance", ["PropertyPlantAndEquipmentNet",
                                                       "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"], "i"),
    "goodwill": ("Goodwill", "balance", ["Goodwill"], "i"),
    "intangibles": ("Intangible assets", "balance", ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"], "i"),
    "total_assets": ("Total assets", "balance", ["Assets"], "i"),
    "accounts_payable": ("Accounts payable", "balance", ["AccountsPayableCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"], "i"),
    "current_liabilities": ("Current liabilities", "balance", ["LiabilitiesCurrent"], "i"),
    "short_term_debt": ("Short-term debt", "balance", ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings",
                                                       "CommercialPaper"], "i"),
    "long_term_debt": ("Long-term debt", "balance", ["LongTermDebtNoncurrent", "LongTermDebt",
                                                     "LongTermDebtAndCapitalLeaseObligations", "SeniorNotes"], "i"),
    "total_liabilities": ("Total liabilities", "balance", ["Liabilities"], "i"),
    "equity": ("Shareholders' equity", "balance", ["StockholdersEquity",
                                                   "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"], "i"),
    "shares_outstanding": ("Shares outstanding", "balance", ["CommonStockSharesOutstanding"], "shi"),
    # cash flow
    "operating_cash_flow": ("Operating cash flow", "cashflow", ["NetCashProvidedByUsedInOperatingActivities",
                                                                "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"], "d"),
    "capex": ("Capital expenditure", "cashflow", ["PaymentsToAcquirePropertyPlantAndEquipment",
                                                  "PaymentsToAcquireProductiveAssets", "PaymentsForCapitalImprovements"], "d"),
    "depreciation": ("Depreciation & amortization", "cashflow", ["DepreciationDepletionAndAmortization",
                                                                 "DepreciationAmortizationAndAccretionNet",
                                                                 "DepreciationAndAmortization", "Depreciation"], "d"),
    "sbc": ("Stock-based compensation", "cashflow", ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"], "d"),
    "dividends_paid": ("Dividends paid", "cashflow", ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends",
                                                      "PaymentsOfOrdinaryDividends"], "d"),
    "buybacks": ("Share buybacks", "cashflow", ["PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity"], "d"),
    "acquisitions": ("Acquisitions", "cashflow", ["PaymentsToAcquireBusinessesNetOfCashAcquired"], "d"),
    "debt_issued": ("Debt issued", "cashflow", ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt"], "d"),
    "debt_repaid": ("Debt repaid", "cashflow", ["RepaymentsOfLongTermDebt", "RepaymentsOfDebt"], "d"),
    "dividends_per_share": ("Dividends per share", "cashflow", ["CommonStockDividendsPerShareDeclared",
                                                                "CommonStockDividendsPerShareCashPaid"], "eps"),
}
DERIVED = {"free_cash_flow": ("Free cash flow", "cashflow"), "ebitda": ("EBITDA", "income"),
           "total_debt": ("Total debt", "balance"), "net_debt": ("Net debt", "balance")}
STATEMENT_ORDER = {"income": ["revenue", "cost_of_revenue", "gross_profit", "rnd", "sga", "operating_expenses",
                              "operating_income", "interest_expense", "pretax_income", "income_tax", "net_income",
                              "ebitda", "eps_basic", "eps_diluted", "shares_diluted"],
                   "balance": ["cash", "short_term_investments", "receivables", "inventory", "current_assets", "ppe",
                               "goodwill", "intangibles", "total_assets", "accounts_payable", "current_liabilities",
                               "short_term_debt", "long_term_debt", "total_debt", "net_debt", "total_liabilities",
                               "equity", "shares_outstanding"],
                   "cashflow": ["operating_cash_flow", "capex", "free_cash_flow", "depreciation", "sbc",
                                "dividends_paid", "dividends_per_share", "buybacks", "acquisitions", "debt_issued",
                                "debt_repaid"]}
GOOD_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "10-KT"}


def _days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _months(days):
    return round(days / 30.44)


def _units(node, kind):
    u = node.get("units", {})
    if kind == "eps":
        return u.get("USD/shares") or u.get("USD / shares") or []
    if kind in ("shd", "shi"):
        return u.get("shares") or []
    return u.get("USD") or []


def _same_end(a, b, tol=10):
    return abs(_days(a, b)) <= tol


def extract(facts, kind, tags):
    """-> (quarterly {end: val}, annual {end: (start, val)}, instants {end: val}) merged across tags.
    Earlier tags win; later tags only fill dates the earlier ones lack."""
    q_out, a_out, i_out = {}, {}, {}
    for tag in tags:
        node = (facts.get("us-gaap", {}).get(tag) or facts.get("ifrs-full", {}).get(tag)
                or facts.get("dei", {}).get(tag))
        if not node:
            continue
        rows = [r for r in _units(node, kind) if r.get("form") in GOOD_FORMS and "val" in r and "end" in r]
        if kind in ("i", "shi"):
            best = {}
            for r in rows:
                if "start" in r:
                    continue
                if r["end"] not in best or r["filed"] > best[r["end"]][0]:
                    best[r["end"]] = (r["filed"], r["val"])
            for end, (_, v) in best.items():
                i_out.setdefault(end, v)
            continue
        # duration facts, latest filing per (start, end)
        best = {}
        for r in rows:
            if "start" not in r:
                continue
            k = (r["start"], r["end"])
            if k not in best or r["filed"] > best[k][0]:
                best[k] = (r["filed"], r["val"])
        quarters, chains = {}, {}
        for (s, e), (_, v) in best.items():
            m = _months(_days(s, e))
            if m == 3:
                quarters[e] = v
            if 11 <= m <= 13:
                a_out.setdefault(e, (s, v))
            if m in (3, 6, 9, 12):
                chains.setdefault(s, []).append((e, m, v))
        derived = {}
        if kind != "shd":  # average share counts don't subtract (EPS differences are a close approximation)
            for s, items in chains.items():
                items.sort()
                for (e1, m1, v1), (e2, m2, v2) in zip(items, items[1:]):
                    if m2 - m1 == 3:
                        derived[e2] = v2 - v1
        for e, v in list(quarters.items()) + [(e, v) for e, v in derived.items() if e not in quarters]:
            if not any(_same_end(e, k) for k in q_out):
                q_out[e] = v
    return q_out, a_out, i_out


def _snap(series, end, tol=10):
    if end in series:
        return series[end]
    for k, v in series.items():
        if _same_end(k, end, tol):
            return v
    return None


def _revenue_tags(facts, tags):
    """Contract revenue leaves out rentals, insurance premiums and interest. If the latest annual total ("Revenues") is
    larger, read the total first, for every period."""
    part, total = (extract(facts, "d", [t])[1] for t in (tags[0], "Revenues"))
    both = [e for e in part if e in total]
    if both and total[max(both)][1] > part[max(both)][1] * 1.02:
        return ["Revenues"] + [t for t in tags if t != "Revenues"]
    return tags


def build(facts):
    raw = {k: extract(facts, kind, _revenue_tags(facts, tags) if k == "revenue" else tags)
           for k, (_, _, tags, kind) in ITEMS.items()}
    # annual period ends come from revenue / net income / operating cash flow
    ends_a = sorted({e for k in ("revenue", "net_income", "operating_cash_flow", "total_assets")
                     for e in (raw[k][1].keys() if ITEMS[k][3] != "i" else [])})
    ends_q = sorted({e for k in ("revenue", "net_income", "operating_cash_flow") for e in raw[k][0].keys()})
    ends_a = _dedupe(ends_a)
    ends_q = _dedupe(ends_q)
    annual, quarterly = [], []
    for e in ends_a:
        row = {"end": e, "period": "FY" + e[:4]}
        for k, (_, _, _, kind) in ITEMS.items():
            q, a, i = raw[k]
            if kind in ("i", "shi"):
                row[k] = _snap(i, e)
            else:
                hit = _snap(a, e)
                row[k] = hit[1] if hit else None
        annual.append(row)
    for e in ends_q:
        row = {"end": e, "period": e[:7]}
        for k, (_, _, _, kind) in ITEMS.items():
            q, a, i = raw[k]
            row[k] = _snap(i, e) if kind in ("i", "shi") else _snap(q, e)
            if row[k] is None and kind == "shd":  # Q4 average shares: the full-year average is the best stand-in
                hit = _snap(a, e)
                row[k] = hit[1] if hit else None
        quarterly.append(row)
    for rows in (annual, quarterly):
        for r in rows:
            _derive(r)
    ttm = _ttm(quarterly, annual)
    for rows in (annual, ttm):
        _ratios(rows, step=1 if rows is annual else 4)
    _ratios(quarterly, step=4)
    return annual[-15:], quarterly[-60:], ttm[-56:]


def _dedupe(ends):
    out = []
    for e in ends:
        if out and _same_end(out[-1], e):
            out[-1] = e
        else:
            out.append(e)
    return out


def _derive(r):
    if r.get("gross_profit") is None and r.get("revenue") is not None and r.get("cost_of_revenue") is not None:
        r["gross_profit"] = r["revenue"] - r["cost_of_revenue"]
    ocf = r.get("operating_cash_flow")
    r["free_cash_flow"] = None if ocf is None else ocf - (r.get("capex") or 0)
    oi = r.get("operating_income")
    r["ebitda"] = None if oi is None or r.get("depreciation") is None else oi + r["depreciation"]
    debt = [r.get("short_term_debt"), r.get("long_term_debt")]
    r["total_debt"] = None if all(d is None for d in debt) else sum(d or 0 for d in debt)
    r["net_debt"] = None if r["total_debt"] is None else r["total_debt"] - (r.get("cash") or 0) - (r.get("short_term_investments") or 0)
    if r.get("eps_diluted") is None and r.get("net_income") is not None and r.get("shares_diluted"):
        r["eps_diluted"] = r["net_income"] / r["shares_diluted"]


FLOW_KEYS = [k for k, v in ITEMS.items() if v[3] in ("d", "eps")] + ["free_cash_flow", "ebitda"]


def _ttm(quarterly, annual):
    """Rolling sum of the last four quarters for flow items; balance-sheet items as of the quarter end."""
    out = []
    for n in range(3, len(quarterly)):
        last4 = quarterly[n - 3:n + 1]
        span = _days(last4[0]["end"], last4[-1]["end"])
        if not 250 <= span <= 300:  # a gap in the quarters: skip rather than mislead
            continue
        cur = quarterly[n]
        row = {"end": cur["end"], "period": "TTM " + cur["end"][:7]}
        for k in FLOW_KEYS:
            vals = [q.get(k) for q in last4]
            row[k] = None if any(v is None for v in vals) else sum(vals)
        for k in ITEMS:
            if k not in FLOW_KEYS:
                row[k] = cur.get(k)
        row["shares_diluted"] = next((q["shares_diluted"] for q in reversed(last4) if q.get("shares_diluted")), None)
        if row.get("eps_diluted") is None and row.get("net_income") is not None and row["shares_diluted"]:
            row["eps_diluted"] = row["net_income"] / row["shares_diluted"]
        for k in ("total_debt", "net_debt"):
            row[k] = cur.get(k)
        out.append(row)
    # where quarterly data is thin, an annual figure is still a valid TTM at its year end
    have = {r["end"] for r in out}
    for a in annual:
        if not any(_same_end(a["end"], e) for e in have) and (not out or a["end"] > out[0]["end"]):
            row = dict(a)
            row["period"] = "TTM " + a["end"][:7]
            out.append(row)
    out.sort(key=lambda r: r["end"])
    return out


def _div(a, b):
    if a is None or b in (None, 0):
        return None
    return a / b


def _pct(a, b):
    v = _div(a, b)
    return None if v is None else v * 100


def _avg(a, b):
    if a is None:
        return b
    return a if b is None else (a + b) / 2


def _growth(rows, i, k, step):
    if i - step < 0:
        return None
    a, b = rows[i].get(k), rows[i - step].get(k)
    if a is None or b is None or b <= 0:
        return None
    return (a / b - 1) * 100


def _cagr(rows, i, k, years, per_year):
    j = i - years * per_year
    if j < 0:
        return None
    a, b = rows[i].get(k), rows[j].get(k)
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return ((a / b) ** (1 / years) - 1) * 100


def _ratios(rows, step):
    """Adds a 'ratios' dict to every row. step = rows per year (1 annual, 4 for TTM / quarterly series)."""
    for i, r in enumerate(rows):
        prev = rows[i - step] if i - step >= 0 else {}
        rev, ni, ocf, fcf = r.get("revenue"), r.get("net_income"), r.get("operating_cash_flow"), r.get("free_cash_flow")
        eq = r.get("equity")
        avg_eq = _avg(eq, prev.get("equity"))
        avg_assets = _avg(r.get("total_assets"), prev.get("total_assets"))
        invested = None if eq is None else eq + (r.get("total_debt") or 0) - (r.get("cash") or 0)
        nopat = None if r.get("operating_income") is None else r["operating_income"] * (
            1 - min(max(_div(r.get("income_tax"), r.get("pretax_income")) or 0.21, 0), 0.5))
        cap_employed = None if r.get("total_assets") is None or r.get("current_liabilities") is None else r["total_assets"] - r["current_liabilities"]
        payouts = (r.get("dividends_paid") or 0) + (r.get("buybacks") or 0)
        x = {
            # profitability
            "gross_margin": _pct(r.get("gross_profit"), rev), "operating_margin": _pct(r.get("operating_income"), rev),
            "net_margin": _pct(ni, rev), "ocf_margin": _pct(ocf, rev), "fcf_margin": _pct(fcf, rev),
            "ebitda_margin": _pct(r.get("ebitda"), rev), "cash_conversion": _div(ocf, ni) if ni and ni > 0 else None,
            "roe": _pct(ni, avg_eq) if avg_eq and avg_eq > 0 else None, "roa": _pct(ni, avg_assets),
            # management
            "roic": _pct(nopat, invested) if invested and invested > 0 else None,
            "roce": _pct(r.get("operating_income"), cap_employed) if cap_employed and cap_employed > 0 else None,
            "asset_turnover": _div(rev, avg_assets),
            "receivables_turnover": _div(rev, _avg(r.get("receivables"), prev.get("receivables"))),
            "inventory_turnover": _div(r.get("cost_of_revenue"), _avg(r.get("inventory"), prev.get("inventory"))),
            "capex_to_revenue": _pct(r.get("capex"), rev), "sbc_to_revenue": _pct(r.get("sbc"), rev),
            "rnd_to_revenue": _pct(r.get("rnd"), rev),
            # financial health
            "current_ratio": _div(r.get("current_assets"), r.get("current_liabilities")),
            "quick_ratio": _div(None if r.get("current_assets") is None else r["current_assets"] - (r.get("inventory") or 0), r.get("current_liabilities")),
            "cash_ratio": _div(None if r.get("cash") is None else r["cash"] + (r.get("short_term_investments") or 0), r.get("current_liabilities")),
            "equity_ratio": _div(eq, r.get("total_assets")),
            "assets_to_liabilities": _div(r.get("total_assets"), r.get("total_liabilities")),
            "liabilities_to_equity": _div(r.get("total_liabilities"), eq) if eq and eq > 0 else None,
            "debt_to_equity": _div(r.get("total_debt"), eq) if eq and eq > 0 else None,
            "debt_to_ebitda": _div(r.get("total_debt"), r.get("ebitda")) if r.get("ebitda") and r["ebitda"] > 0 else None,
            "net_debt_to_ebitda": _div(r.get("net_debt"), r.get("ebitda")) if r.get("ebitda") and r["ebitda"] > 0 else None,
            "interest_coverage": _div(r.get("operating_income"), r.get("interest_expense")) if r.get("interest_expense") else None,
            # dividends and returns to shareholders
            "payout_ratio": _pct(r.get("dividends_paid"), ni) if ni and ni > 0 else None,
            "fcf_payout": _pct(r.get("dividends_paid"), fcf) if fcf and fcf > 0 else None,
            "ocf_payout": _pct(r.get("dividends_paid"), ocf) if ocf and ocf > 0 else None,
            "shareholder_payout": _pct(payouts, fcf) if fcf and fcf > 0 else None,
            "dps": r.get("dividends_per_share") or (_div(r.get("dividends_paid"), r.get("shares_diluted"))),
            # per share
            "fcf_per_share": _div(fcf, r.get("shares_diluted")), "ocf_per_share": _div(ocf, r.get("shares_diluted")),
            "book_per_share": _div(eq, r.get("shares_outstanding") or r.get("shares_diluted")),
            "revenue_per_share": _div(rev, r.get("shares_diluted")),
        }
        # growth, year over year
        for k, name in (("revenue", "revenue"), ("gross_profit", "gross_profit"), ("operating_income", "operating_income"),
                        ("net_income", "net_income"), ("operating_cash_flow", "ocf"), ("free_cash_flow", "fcf"),
                        ("ebitda", "ebitda"), ("eps_diluted", "eps"), ("equity", "book_value"),
                        ("dividends_per_share", "dividend")):
            x[f"{name}_growth"] = _growth(rows, i, k, step)
        if x["dividend_growth"] is None:
            x["dividend_growth"] = _growth(rows, i, "dividends_paid", step)
        x["share_change"] = None
        if prev.get("shares_diluted") and r.get("shares_diluted"):
            x["share_change"] = (r["shares_diluted"] / prev["shares_diluted"] - 1) * 100
        for yrs in (3, 5, 10):
            for k, name in (("revenue", "revenue"), ("eps_diluted", "eps"), ("free_cash_flow", "fcf"),
                            ("operating_cash_flow", "ocf"), ("net_income", "net_income")):
                x[f"{name}_cagr_{yrs}y"] = _cagr(rows, i, k, yrs, step)
        r["ratios"] = x


def company_facts(cik):
    data, at = get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", ttl="slow")
    return data, at


_built = {}


def load(ticker):
    """Everything about one company's financials, cached in memory for 10 minutes."""
    import time
    who = resolve(ticker)
    hit = _built.get(who["cik"])
    if hit and time.time() - hit[0] < 600:
        # share classes (GOOG, GOOGL) are one company with the same filings: keep the ticker that was asked for
        return dict(hit[1], ticker=who["ticker"] or hit[1]["ticker"])
    data, at = company_facts(who["cik"])
    facts = data.get("facts", {})
    annual, quarterly, ttm = build(facts)
    sub, _ = submissions(who["cik"])
    dei_shares = extract(facts, "shi", ["EntityCommonStockSharesOutstanding"])[2]
    latest_shares = dei_shares[max(dei_shares)] if dei_shares else None
    out = {"fetched_at": at, "cik": who["cik"], "ticker": who["ticker"] or (sub.get("tickers") or [""])[0],
           "name": data.get("entityName") or sub.get("name") or who["name"], "sic": sub.get("sic", ""),
           "industry": sub.get("sicDescription", ""), "exchange": ", ".join(e for e in (sub.get("exchanges") or []) if e),
           "fiscal_year_end": sub.get("fiscalYearEnd", ""), "website": sub.get("website", ""),
           "state": sub.get("stateOfIncorporation", ""), "description": sub.get("description", ""),
           "shares_outstanding": latest_shares or (ttm[-1].get("shares_outstanding") if ttm else None)
           or (ttm[-1].get("shares_diluted") if ttm else None),
           "shares_history": sorted(dei_shares.items()),
           "annual": annual, "quarterly": quarterly, "ttm": ttm,
           "labels": {k: v[0] for k, v in ITEMS.items()} | {k: v[0] for k, v in DERIVED.items()},
           "statements": STATEMENT_ORDER}
    _built[who["cik"]] = (time.time(), out)
    return out


@route("stock/financials", "Income statement, balance sheet and cash flow by quarter, year and TTM, with 60+ ratios")
def financials(ticker):
    return load(ticker)

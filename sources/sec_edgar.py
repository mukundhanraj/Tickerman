"""SEC EDGAR: new filings, IPO filings, company lookup, fundamentals and insider trades (Form 4).

All free, no key. The SEC asks for a User-Agent with contact details (config.CONTACT_EMAIL)
and at most 10 requests a second (core.http throttles).
Docs: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
"""
import re
import xml.etree.ElementTree as ET
from datetime import date

from core.http import get_json, get_text
from core.registry import route

ATOM = "{http://www.w3.org/2005/Atom}"
SEC = "https://www.sec.gov"

EIGHT_K_ITEMS = {
    "1.01": "New material agreement", "1.02": "Agreement ended", "1.03": "Bankruptcy",
    "1.05": "Cybersecurity incident", "2.01": "Acquisition or sale of assets",
    "2.02": "Earnings results", "2.03": "New debt", "2.05": "Restructuring / layoffs",
    "2.06": "Impairment", "3.01": "Delisting notice", "3.02": "Unregistered share sale",
    "4.01": "Auditor change", "4.02": "Past financials unreliable", "5.01": "Change of control",
    "5.02": "Executive or director change", "5.03": "Bylaws change", "5.07": "Shareholder vote",
    "7.01": "Reg FD disclosure", "8.01": "Other events", "9.01": "Financial exhibits",
}
# 8-K items an investor usually wants to see first.
IMPORTANT_8K = {"1.01", "1.03", "1.05", "2.01", "2.02", "2.03", "2.05", "2.06", "3.01", "4.01", "4.02", "5.01", "5.02"}

TX_CODES = {"P": "Open-market buy", "S": "Open-market sale", "A": "Grant / award", "M": "Option exercise",
            "F": "Shares withheld for tax", "G": "Gift", "D": "Disposed to issuer", "C": "Conversion",
            "X": "Option exercise", "J": "Other"}


# ---------- helpers ----------

def cik10(cik):
    return str(int(str(cik).strip())).zfill(10)


def _tickers():
    data, _ = get_json(f"{SEC}/files/company_tickers.json", ttl="slow")
    return list(data.values())


def _symbol(s):
    """BRK.B, BRK B and BRK/B are all BRK-B in the SEC's list."""
    return re.sub(r"[.\s/]+", "-", str(s).strip().upper())


def _match(q, row, half_tickers=True):
    """How well a company fits a search, lower is better (None = no match):
    0 exact ticker, 1 ticker starts with it, 2 name starts with it, 3 a later word in the name starts with it."""
    up, sym, tick, name = q.strip().upper(), _symbol(q), row["ticker"].upper(), row["title"].upper()
    if not re.search(r"\w", up):
        return None
    if tick == sym:
        return 0
    if half_tickers and tick.startswith(sym):
        return 1
    if name.startswith(up):
        return 2
    return 3 if re.search(r"(?<!\w)" + re.escape(up), name) else None


def _ranked(q, half_tickers=True):
    """Matching companies, best first. Ties keep the SEC's own order, which runs from the largest company down."""
    hits = [(m, row) for row in _tickers() if (m := _match(q, row, half_tickers)) is not None]
    return sorted(hits, key=lambda x: x[0])


def resolve(query):
    """Ticker, CIK or company name -> {cik, ticker, name}."""
    q = str(query).strip()
    if q.isdigit():
        for row in _tickers():
            if int(row["cik_str"]) == int(q):
                return {"cik": cik10(q), "ticker": row["ticker"], "name": row["title"]}
        return {"cik": cik10(q), "ticker": "", "name": ""}
    for _, row in _ranked(q, half_tickers=False)[:1]:  # half a ticker is a suggestion for the search box, not an answer
        return {"cik": cik10(row["cik_str"]), "ticker": row["ticker"], "name": row["title"]}
    raise ValueError(f"No SEC-registered company matches '{query}'")


def submissions(cik):
    data, at = get_json(f"https://data.sec.gov/submissions/CIK{cik10(cik)}.json", ttl="live")
    return data, at


def recent_filings(sub, forms=None, limit=40):
    r = sub["filings"]["recent"]
    out = []
    for i, form in enumerate(r["form"]):
        if forms and form not in forms:
            continue
        acc = r["accessionNumber"][i]
        cik = int(sub["cik"])
        folder = f"{SEC}/Archives/edgar/data/{cik}/{acc.replace('-', '')}"
        out.append({
            "form": form, "filed": r["filingDate"][i], "period": r.get("reportDate", [""] * (i + 1))[i],
            "accession": acc, "cik": cik10(cik), "primary": r["primaryDocument"][i],
            "description": r.get("primaryDocDescription", [""] * (i + 1))[i],
            "items": r.get("items", [""] * (i + 1))[i],
            "url": f"{folder}/{r['primaryDocument'][i]}", "index": f"{folder}/{acc}-index.htm",
        })
        if len(out) >= limit:
            break
    return out


def _parse_atom(text):
    root = ET.fromstring(text)
    entries = []
    for e in root.findall(f"{ATOM}entry"):
        title = (e.findtext(f"{ATOM}title") or "").strip()
        link = e.find(f"{ATOM}link")
        summary = e.findtext(f"{ATOM}summary") or ""
        cat = e.find(f"{ATOM}category")
        m = re.match(r"^(.*?) - (.*) \((\d{10})\) \((\w[\w ]*)\)$", title)
        acc = re.search(r"AccNo:</b>\s*([\d-]+)", summary) or re.search(r"(\d{10}-\d{2}-\d{6})", (link.get("href") if link is not None else "") + summary)
        filed = re.search(r"Filed:</b>\s*([\d-]+)", summary)
        items = re.findall(r"Item (\d\.\d\d)", summary)
        entries.append({
            "form": (cat.get("term") if cat is not None else (m.group(1) if m else "")),
            "company": m.group(2) if m else title, "cik": m.group(3) if m else "",
            "role": m.group(4) if m else "", "url": link.get("href") if link is not None else "",
            "filed": filed.group(1) if filed else (e.findtext(f"{ATOM}updated") or "")[:10],
            "updated": e.findtext(f"{ATOM}updated") or "",
            "accession": acc.group(1) if acc else "", "items": items,
        })
    return entries


FEED_SIZES = (10, 20, 40, 80, 100)  # the only page sizes EDGAR's current-filings feed accepts


def feed_size(n):
    """EDGAR answers 400 Bad Request for any other count, so round up to an allowed size."""
    return next((s for s in FEED_SIZES if s >= int(n)), FEED_SIZES[-1])


def current_feed(form, count=40):
    text, at = get_text(f"{SEC}/cgi-bin/browse-edgar", ttl="live", params={
        "action": "getcurrent", "type": form, "company": "", "dateb": "", "owner": "include",
        "start": 0, "count": feed_size(count), "output": "atom"})
    return _parse_atom(text), at


# ---------- routes ----------

@route("sec/latest", "Newest filings of one form type across all companies (10-K, 10-Q, 8-K, ...)")
def latest(form="8-K", count="40"):
    entries, at = current_feed(form, int(count))
    seen, out = set(), []
    for e in entries:
        key = e["accession"] or e["url"]
        if key in seen or (e["form"] != form and not e["form"].startswith(form)):
            continue
        seen.add(key)
        if form == "8-K":
            e["item_labels"] = [EIGHT_K_ITEMS.get(i, f"Item {i}") for i in e["items"]]
            e["important"] = any(i in IMPORTANT_8K for i in e["items"])
        out.append(e)
    return {"fetched_at": at, "form": form, "filings": out}


@route("sec/ipos", "Companies that just filed to go public (S-1/F-1) and IPOs that just priced (424B4)")
def ipos(count="40"):
    registrations, priced = [], []
    at = 0
    for form in ("S-1", "F-1"):
        rows, at = current_feed(form, int(count))
        registrations += [dict(r, stage="Filed to go public") for r in rows if r["form"] == form]
    rows, at2 = current_feed("424B4", int(count))
    priced = [dict(r, stage="Priced (final prospectus)") for r in rows if r["form"] == "424B4"]
    registrations.sort(key=lambda r: r["updated"], reverse=True)
    return {"fetched_at": max(at, at2), "registrations": registrations, "priced": priced,
            "note": "S-1/F-1 = first registration (IPO coming). 424B4 = final prospectus (IPO priced). "
                    "424B4s also cover follow-on offerings, not only IPOs."}


@route("sec/company", "Company profile and its recent filings")
def company(q):
    who = resolve(q)
    sub, at = submissions(who["cik"])
    filings = recent_filings(sub, {"10-K", "10-Q", "8-K", "S-1", "20-F", "6-K", "DEF 14A", "4", "SC 13D", "SC 13G", "10-K/A"}, 60)
    for f in filings:
        if f["form"] == "8-K" and f["items"]:
            codes = [c.strip() for c in f["items"].split(",")]
            f["item_labels"] = [EIGHT_K_ITEMS.get(c, f"Item {c}") for c in codes]
            f["important"] = any(c in IMPORTANT_8K for c in codes)
    return {"fetched_at": at, "cik": who["cik"], "ticker": who["ticker"] or (sub.get("tickers") or [""])[0],
            "name": sub.get("name") or who["name"], "industry": sub.get("sicDescription", ""),
            "exchange": ", ".join(e for e in (sub.get("exchanges") or []) if e), "state": sub.get("stateOfIncorporation", ""),
            "fiscal_year_end": sub.get("fiscalYearEnd", ""), "filings": filings}


@route("sec/search", "Find companies by ticker or name")
def search(q, limit="10"):
    return [{"ticker": r["ticker"], "name": r["title"], "cik": cik10(r["cik_str"])} for _, r in _ranked(q)[:int(limit)]]


# ---------- fundamentals ----------

METRICS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "diluted_shares": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
}
INSTANT = {"cash", "long_term_debt", "equity"}
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F"}


def _annual(facts, tags, instant):
    """Merge tags into {fiscal_year_end_date: value}, keeping the latest-filed figure per year."""
    by_end = {}
    for tag in tags:
        node = facts.get("us-gaap", {}).get(tag) or facts.get("ifrs-full", {}).get(tag)
        if not node:
            continue
        for unit, rows in node["units"].items():
            if unit not in ("USD", "shares"):
                continue
            for r in rows:
                if r.get("form") not in ANNUAL_FORMS:
                    continue
                if not instant:
                    if "start" not in r:
                        continue
                    days = (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days
                    if not 340 <= days <= 390:
                        continue
                elif r.get("fp") not in (None, "FY"):
                    continue
                end = r["end"]
                prev = by_end.get(end)
                if prev is None or (prev[0] == tag and r["filed"] > prev[1]):
                    by_end[end] = (tag, r["filed"], r["val"])
        # earlier tags win; later tags only fill years the earlier ones lack
    return {end: v[2] for end, v in by_end.items()}


def _pct(a, b):
    return None if a is None or b in (None, 0) else (a / b) * 100


def score_company(years):
    """0-100 health score from the latest year, with the reason for each part."""
    if not years:
        return {"score": None, "parts": []}
    y = years[-1]
    prev = years[-2] if len(years) > 1 else {}
    parts = []

    def add(name, value, pts, maxpts, why):
        parts.append({"name": name, "value": value, "points": pts, "max": maxpts, "why": why})

    g = _pct((y.get("revenue") or 0) - (prev.get("revenue") or 0), prev.get("revenue")) if prev.get("revenue") and y.get("revenue") is not None else None
    if g is not None:
        pts = 25 if g > 20 else 20 if g > 10 else 15 if g > 5 else 10 if g > 0 else 0
        add("Revenue growth", g, pts, 25, "Year-over-year change in revenue")
    gm = _pct(y.get("gross_profit"), y.get("revenue"))
    if gm is not None:
        add("Gross margin", gm, 15 if gm > 60 else 12 if gm > 40 else 8 if gm > 25 else 4, 15, "Gross profit / revenue")
    om = _pct(y.get("operating_income"), y.get("revenue"))
    if om is not None:
        add("Operating margin", om, 20 if om > 25 else 16 if om > 15 else 10 if om > 5 else 6 if om > 0 else 0, 20, "Operating income / revenue")
    fcf = y.get("free_cash_flow")
    fm = _pct(fcf, y.get("revenue"))
    if fm is not None:
        add("Free-cash-flow margin", fm, 20 if fm > 20 else 16 if fm > 10 else 10 if fm > 0 else 0, 20,
            "Operating cash flow minus capex, over revenue. Negative = burning cash")
    eq, debt = y.get("equity"), y.get("long_term_debt") or 0
    if eq is not None:
        de = None if eq <= 0 else debt / eq
        add("Debt / equity", de, 0 if de is None else 10 if de < 0.3 else 7 if de < 1 else 4 if de < 2 else 0, 10,
            "Long-term debt / shareholders' equity" + (" (equity is negative)" if eq <= 0 else ""))
    if fcf is not None:
        if fcf >= 0:
            add("Cash runway", None, 10, 10, "Generates cash, so no runway concern")
        elif y.get("cash") is not None:
            runway = y["cash"] / -fcf
            add("Cash runway", runway, 10 if runway > 3 else 5 if runway > 1.5 else 0, 10, "Years of cash at the current burn rate")
    got, cap = sum(p["points"] for p in parts), sum(p["max"] for p in parts)
    flags = []
    if prev.get("diluted_shares") and y.get("diluted_shares"):
        dil = _pct(y["diluted_shares"] - prev["diluted_shares"], prev["diluted_shares"])
        if dil > 5:
            flags.append(f"Share count up {dil:.1f}% in a year (dilution)")
    if y.get("net_income") is not None and y["net_income"] < 0:
        flags.append("Lost money last year")
    if eq is not None and eq <= 0:
        flags.append("Negative shareholders' equity")
    return {"score": round(got / cap * 100) if cap else None, "parts": parts, "flags": flags, "year": y["end"]}


@route("sec/fundamentals", "Up to 15 years of annual fundamentals from XBRL filings, plus a 0-100 health score")
def fundamentals(q):
    who = resolve(q)
    data, at = get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{who['cik']}.json", ttl="slow")
    facts = data.get("facts", {})
    series = {k: _annual(facts, tags, k in INSTANT) for k, tags in METRICS.items()}
    ends = sorted(series["revenue"] or series["net_income"])
    # instant values sit on the same fiscal-year-end dates
    years = []
    for end in ends[-15:]:
        row = {"end": end}
        for k, s in series.items():
            row[k] = s.get(end)
        if row["operating_cash_flow"] is not None:
            row["free_cash_flow"] = row["operating_cash_flow"] - (row["capex"] or 0)
        else:
            row["free_cash_flow"] = None
        years.append(row)
    return {"fetched_at": at, "name": data.get("entityName", who["name"]), "ticker": who["ticker"],
            "cik": who["cik"], "years": years, "health": score_company(years)}


# ---------- insiders (Form 4) ----------

def _txt(node, path):
    el = node.find(path)
    if el is None:
        return ""
    v = el.find("value")
    return ((v.text if v is not None else el.text) or "").strip()


def parse_form4(xml_text):
    root = ET.fromstring(xml_text)
    owners = []
    for ro in root.findall("reportingOwner"):
        rel = ro.find("reportingOwnerRelationship")
        roles = []
        if rel is not None:
            if _txt(rel, "isDirector") in ("1", "true"):
                roles.append("Director")
            if _txt(rel, "isOfficer") in ("1", "true"):
                roles.append(_txt(rel, "officerTitle") or "Officer")
            if _txt(rel, "isTenPercentOwner") in ("1", "true"):
                roles.append("10% owner")
        owners.append({"name": _txt(ro, "reportingOwnerId/rptOwnerName"), "roles": roles})
    txs = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        shares = float(_txt(t, "transactionAmounts/transactionShares") or 0)
        price = float(_txt(t, "transactionAmounts/transactionPricePerShare") or 0)
        code = _txt(t, "transactionCoding/transactionCode")
        txs.append({
            "date": _txt(t, "transactionDate"), "code": code, "type": TX_CODES.get(code, code),
            "shares": shares, "price": price, "value": round(shares * price, 2),
            "direction": _txt(t, "transactionAmounts/transactionAcquiredDisposedCode"),
            "owned_after": float(_txt(t, "postTransactionAmounts/sharesOwnedFollowingTransaction") or 0),
        })
    return {"issuer": _txt(root, "issuer/issuerName"), "ticker": _txt(root, "issuer/issuerTradingSymbol"),
            "issuer_cik": _txt(root, "issuer/issuerCik"), "owners": owners, "transactions": txs}


def _form4_xml_url(cik, accession, primary=""):
    folder = f"{SEC}/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    if primary and primary.endswith(".xml"):
        return f"{folder}/{primary.split('/')[-1]}"
    idx, _ = get_json(f"{folder}/index.json", ttl="forever")
    xmls = [i["name"] for i in idx["directory"]["item"] if i["name"].endswith(".xml")]
    if not xmls:
        raise ValueError("No XML in filing")
    return f"{folder}/{xmls[0]}"


def _load_form4(cik, accession, primary=""):
    url = _form4_xml_url(cik, accession, primary)
    text, _ = get_text(url, ttl="forever")
    f = parse_form4(text)
    f.update({"accession": accession, "url": url.rsplit("/", 1)[0] + f"/{accession}-index.htm"})
    return f


def _summarise(f, filed=""):
    buys = [t for t in f["transactions"] if t["code"] == "P"]
    sells = [t for t in f["transactions"] if t["code"] == "S"]
    return {"issuer": f["issuer"], "ticker": f["ticker"], "insider": ", ".join(o["name"] for o in f["owners"]),
            "roles": sorted({r for o in f["owners"] for r in o["roles"]}), "filed": filed,
            "bought": sum(t["value"] for t in buys), "sold": sum(t["value"] for t in sells),
            "buy_shares": sum(t["shares"] for t in buys), "sell_shares": sum(t["shares"] for t in sells),
            "transactions": f["transactions"], "url": f["url"], "accession": f["accession"]}


@route("sec/insiders", "Insider trades (Form 4). With q: one company's last filings. Without: the newest across the market")
def insiders(q="", count="40", buys_only="1"):
    out, errors, at = [], 0, 0
    if q:
        who = resolve(q)
        sub, at = submissions(who["cik"])
        rows = recent_filings(sub, {"4", "4/A"}, int(count))
        for r in rows:
            try:
                out.append(_summarise(_load_form4(r["cik"], r["accession"], r["primary"]), r["filed"]))
            except Exception:
                errors += 1
    else:
        entries, at = current_feed("4", min(int(count) * 2, 100))
        seen = set()
        for e in entries:
            if e["form"] != "4" or e["accession"] in seen or not e["cik"]:
                continue
            seen.add(e["accession"])
            try:
                out.append(_summarise(_load_form4(e["cik"], e["accession"]), e["filed"]))
            except Exception:
                errors += 1
            if len(seen) >= int(count):
                break
    if buys_only == "1":
        out = [r for r in out if r["bought"] > 0]
    total_buy = sum(r["bought"] for r in out)
    total_sell = sum(r["sold"] for r in out)
    return {"fetched_at": at, "trades": out, "unreadable": errors, "total_bought": total_buy, "total_sold": total_sell,
            "note": "Open-market buys (code P) are the strongest insider signal: the insider paid cash at market price. "
                    "Sales happen for many reasons (taxes, diversification) and mean less."}

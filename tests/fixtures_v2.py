"""Offline stand-ins for the v2 sources: prices, quarterly XBRL facts, SEC frames, FINRA short interest,
fails-to-deliver, House trade reports, and 13D/13G filings. fixtures.route() asks this module first."""
import io
import json
import re
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone

import fixtures

PEERS = {900001 + i: f"PEER{i + 1}" for i in range(20)}
for _cik, _t in PEERS.items():
    fixtures.TICKERS[str(_cik)] = {"cik_str": _cik, "ticker": _t, "title": f"Peer Computer Co {_t[4:]}"}
FRAME_CIKS = [320193, 1045810, 789019] + list(PEERS)


def _q_dates(fy):
    return [(f"{fy - 1}-10-01", f"{fy - 1}-12-31"), (f"{fy}-01-01", f"{fy}-03-31"), (f"{fy}-04-01", f"{fy}-06-30"), (f"{fy}-07-01", f"{fy}-09-30")]


def companyfacts():
    """Ten fiscal years (Oct-Sep) with 10-K totals, 10-Q three-month figures for income items, and year-to-date-only
    figures for cash-flow items, the way real filings come."""
    g = {}

    def flow(tag, base, growth, cash_flow=False, unit="USD", per_share=False):
        rows = []
        for i, fy in enumerate(range(2016, 2027)):
            annual = base * growth ** i
            qs = [annual * w for w in (0.22, 0.24, 0.25, 0.29)]
            start = f"{fy - 1}-10-01"
            if fy <= 2025:
                rows.append({"start": start, "end": f"{fy}-09-30", "val": round(annual, 2 if per_share else 0), "fy": fy, "fp": "FY", "form": "10-K", "filed": f"{fy}-11-01"})
            dates = _q_dates(fy)
            ytd = 0
            for qi in range(3 if fy <= 2025 else 3):
                ytd += qs[qi]
                filed = (date.fromisoformat(dates[qi][1]) + timedelta(days=35)).isoformat()
                if filed > "2026-12-15":
                    continue
                if not cash_flow:
                    rows.append({"start": dates[qi][0], "end": dates[qi][1], "val": round(qs[qi], 2 if per_share else 0), "fy": fy, "fp": f"Q{qi + 1}", "form": "10-Q", "filed": filed})
                if qi > 0 or cash_flow:
                    rows.append({"start": start, "end": dates[qi][1], "val": round(ytd, 2 if per_share else 0), "fy": fy, "fp": f"Q{qi + 1}", "form": "10-Q", "filed": filed})
        g[tag] = {"units": {unit: rows}}

    def inst(tag, base, growth, unit="USD"):
        rows = []
        for i, fy in enumerate(range(2016, 2027)):
            for qi, (_, end) in enumerate(_q_dates(fy)):
                filed = (date.fromisoformat(end) + timedelta(days=35)).isoformat()
                if filed > "2026-12-15":
                    continue
                rows.append({"end": end, "val": round(base * growth ** (i + qi / 4)), "fy": fy, "fp": "FY" if qi == 3 else f"Q{qi + 1}",
                             "form": "10-K" if qi == 3 else "10-Q", "filed": filed})
        g[tag] = {"units": {unit: rows}}

    flow("Revenues", 200e9, 1.08); flow("CostOfRevenue", 120e9, 1.07); flow("GrossProfit", 80e9, 1.09)
    flow("ResearchAndDevelopmentExpense", 15e9, 1.1); flow("SellingGeneralAndAdministrativeExpense", 18e9, 1.05)
    flow("OperatingIncomeLoss", 60e9, 1.09); flow("InterestExpense", 3e9, 1.0); flow("IncomeTaxExpenseBenefit", 9e9, 1.08)
    flow("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", 59e9, 1.08)
    flow("NetIncomeLoss", 50e9, 1.08)
    flow("EarningsPerShareDiluted", 2.5, 1.11, unit="USD/shares", per_share=True)
    flow("WeightedAverageNumberOfDilutedSharesOutstanding", 20e9, 0.97, unit="shares")
    for tag in ("WeightedAverageNumberOfDilutedSharesOutstanding",):
        for r in g[tag]["units"]["shares"]:  # share counts are averages, not sums
            r["val"] = round(20e9 * 0.97 ** (int(r["end"][:4]) - 2016))
    flow("NetCashProvidedByUsedInOperatingActivities", 70e9, 1.07, cash_flow=True)
    flow("PaymentsToAcquirePropertyPlantAndEquipment", 10e9, 1.02, cash_flow=True)
    flow("DepreciationDepletionAndAmortization", 10e9, 1.03, cash_flow=True)
    flow("ShareBasedCompensation", 6e9, 1.08, cash_flow=True)
    flow("PaymentsOfDividends", 12e9, 1.05, cash_flow=True)
    flow("PaymentsForRepurchaseOfCommonStock", 60e9, 1.03, cash_flow=True)
    inst("CashAndCashEquivalentsAtCarryingValue", 30e9, 1.0); inst("LongTermDebtNoncurrent", 90e9, 1.0)
    inst("StockholdersEquity", 70e9, 1.0); inst("Assets", 350e9, 1.02); inst("Liabilities", 280e9, 1.02)
    inst("AssetsCurrent", 140e9, 1.01); inst("LiabilitiesCurrent", 130e9, 1.01); inst("InventoryNet", 6e9, 1.0)
    inst("AccountsReceivableNetCurrent", 25e9, 1.03)
    dei = {"EntityCommonStockSharesOutstanding": {"units": {"shares": [{"end": "2026-10-15", "val": 14.8e9, "form": "10-K", "filed": "2026-11-01"}]}}}
    return {"entityName": "Apple Inc.", "facts": {"us-gaap": g, "dei": dei}}


def yahoo_chart(symbol):
    ts, closes, vols = [], [], []
    d = date(2016, 1, 4)
    p = 25.0
    i = 0
    while d <= date(2026, 12, 18):
        if d.weekday() < 5:
            i += 1
            p = 25 + i * 0.085 + 8 * ((i // 60) % 3 - 1)
            ts.append(int(datetime(d.year, d.month, d.day, 21, tzinfo=timezone.utc).timestamp()))
            closes.append(round(p, 2))
            vols.append(50_000_000)
        d += timedelta(days=1)
    return json.dumps({"chart": {"result": [{"meta": {"currency": "USD", "symbol": symbol, "regularMarketPrice": closes[-1], "chartPreviousClose": closes[-2]},
                                            "timestamp": ts, "indicators": {"quote": [{"close": closes, "volume": vols}], "adjclose": [{"adjclose": closes}]}}], "error": None}})


# Like Sunbelt Rentals: the newest filing is a proxy statement that gives net income in millions, most revenue is
# rental income (not contract revenue), and the shares outstanding are on the covers of its quarterly reports.
SUN = 900005


def concept(url):
    cik, tag = re.search(r"CIK(\d+)/us-gaap/(\w+)\.json", url).groups()
    year = lambda y: {"start": f"{y}-01-01", "end": f"{y}-12-31"}
    rows = [dict(year(y), val=v, form="10-K", filed="2026-02-20", accn="x") for y, v in ((2024, 1.4e9), (2025, 1.5e9))]
    rows += [dict(year(y), val=v, form="DEF 14A", filed="2026-07-20", accn="proxy") for y, v in ((2024, 1400), (2025, 1500))]
    assert int(cik) == SUN and tag == "NetIncomeLoss", url
    return json.dumps({"cik": SUN, "tag": tag, "units": {"USD": rows}})


def frame(url):
    tag = re.search(r"frames/[\w-]+/(\w+)/", url).group(1)
    period = url.rsplit("/", 1)[1].replace(".json", "")
    year = int(period[2:6])
    base = {"Revenues": 100e9, "GrossProfit": 45e9, "OperatingIncomeLoss": 20e9, "NetIncomeLoss": 15e9,
            "NetCashProvidedByUsedInOperatingActivities": 22e9, "PaymentsToAcquirePropertyPlantAndEquipment": 4e9,
            "EarningsPerShareDiluted": 3.0, "Assets": 150e9, "Liabilities": 90e9, "StockholdersEquity": 60e9,
            "AssetsCurrent": 60e9, "LiabilitiesCurrent": 40e9, "CashAndCashEquivalentsAtCarryingValue": 15e9,
            "LongTermDebtNoncurrent": 25e9, "PaymentsOfDividends": 3e9, "ShareBasedCompensation": 2e9,
            "DepreciationDepletionAndAmortization": 4e9, "InterestExpense": 1e9}.get(tag)
    own = {"NetIncomeLoss": (1500 if year >= 2025 else 1400, "proxy"), "EarningsPerShareDiluted": (3.0, "x"),
           "WeightedAverageNumberOfDilutedSharesOutstanding": (500e6, "x"), "EntityCommonStockSharesOutstanding": (480e6, "q"),
           "RevenueFromContractWithCustomerExcludingAssessedTax": (2.5e9, "x"), "Revenues": (11e9, "x")}.get(tag)
    sun = [{"accn": own[1], "cik": SUN, "entityName": "Sun", "start": f"{year}-01-01", "end": f"{year}-12-31", "val": own[0]}] if own else []
    if base is None:
        return json.dumps({"data": sun})
    data = []
    for n, cik in enumerate(FRAME_CIKS):
        if sun and cik == SUN:
            data += sun
            continue
        k = 0.4 + n * 0.09
        v = base * k * (1.06 if year >= 2025 else 1.0)
        data.append({"accn": "x", "cik": cik, "entityName": f"Company {cik}", "loc": "US-CA", "end": f"{year}-12-31", "val": round(v, 2)})
    return json.dumps({"taxonomy": "us-gaap", "tag": tag, "ccp": period, "data": data})


def submissions(cik):
    s = fixtures.submissions(cik)
    s["sic"] = "3571"
    s["website"] = ""
    r = s["filings"]["recent"]
    extra = [("SC 13G", "2026-02-10", "sc13g.txt"), ("SCHEDULE 13D", "2026-05-01", "schedule13d.xml")]
    if r["form"][0] == "10-K":
        r["primaryDocument"][0] = "annual10k.htm"   # the annual report the supply-chain page reads
    for i, (form, filed, doc) in enumerate(extra):
        r["accessionNumber"].append(f"{cik:010d}-26-0001{i:02d}")
        r["form"].append(form); r["filingDate"].append(filed); r["reportDate"].append("")
        r["primaryDocument"].append(doc); r["primaryDocDescription"].append(""); r["items"].append("")
    r["filingDate"][1] = "2025-12-20"  # the 8-K with item 2.02: next earnings estimated a year later
    return s


def headers(url):
    acc = re.search(r"(\d{10}-\d\d-\d{6})-index-headers", url).group(1)
    issuer = acc.endswith("100")  # the 13G: someone else owns Apple; the 13D: Apple owns a stake in another company
    subj = ("Apple Inc.", "0000320193") if issuer else ("TINY BIOTECH INC", "0001999999")
    filer = ("VANGUARD GROUP INC", "0000102909") if issuer else ("Apple Inc.", "0000320193")
    return f"""<html><pre>&lt;SEC-HEADER&gt;
SUBJECT COMPANY:
	COMPANY DATA:
		COMPANY CONFORMED NAME:			{subj[0]}
		CENTRAL INDEX KEY:			{subj[1]}
FILED BY:
	COMPANY DATA:
		COMPANY CONFORMED NAME:			{filer[0]}
		CENTRAL INDEX KEY:			{filer[1]}
&lt;/SEC-HEADER&gt;</pre></html>"""


def ftd_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        lines = ["SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE"]
        for d in range(1, 12):
            lines.append(f"202611{d:02d}|037833100|AAPL|{d * 1000}|APPLE INC|250.10")
            lines.append(f"202611{d:02d}|594918104|MSFT|500|MICROSOFT CORP|400.00")
        z.writestr("cnsfails.txt", "\n".join(lines))
    return buf.getvalue()


def house_zip():
    xml = "<FinancialDisclosure>" + "".join(f"""<Member><Prefix>Hon.</Prefix><Last>{last}</Last><First>{first}</First><Suffix/>
<FilingType>{ft}</FilingType><StateDst>{st}</StateDst><Year>2026</Year><FilingDate>{fd}</FilingDate><DocID>{doc}</DocID></Member>"""
        for last, first, ft, st, fd, doc in [("Smith", "Jane", "P", "CA12", "12/01/2026", "20030001"), ("Doe", "John", "P", "TX02", "11/20/2026", "20030002"),
                                               ("Roe", "Ann", "O", "NY10", "05/15/2026", "10070001")]) + "</FinancialDisclosure>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("2026FD.xml", xml)
        z.writestr("2026FD.txt", "ignored")
    return buf.getvalue()


def ptr_pdf(doc):
    kind = "P" if doc.endswith("1") else "S (partial)"
    content = (f"BT /F1 9 Tf 50 700 Td (Apple Inc. - Common Stock \\(AAPL\\) [ST]) Tj T* ({kind} 11/03/2026 11/20/2026 $1,001 - $15,000) Tj "
               f"T* (NVIDIA Corporation \\(NVDA\\) [ST]) Tj T* (S 10/30/2026 11/20/2026 $15,001 - $50,000) Tj ET").encode()
    stream = zlib.compress(content)
    return (b"%PDF-1.4\n1 0 obj << /Length " + str(len(stream)).encode() + b" /Filter /FlateDecode >>\nstream\n" + stream +
            b"\nendstream\nendobj\ntrailer << >>\n%%EOF")


EIGHT_K = """<html><body><p>UNITED STATES SECURITIES AND EXCHANGE COMMISSION</p><p>FORM 8-K</p>
<p>Item 2.02 Results of Operations and Financial Condition.</p>
<p>On December 11, 2026, Apple Inc. issued a press release announcing its financial results for the fiscal quarter ended September 27, 2026. A copy is attached as Exhibit 99.1.</p>
<p>Item 9.01 Financial Statements and Exhibits.</p></body></html>"""


def route(url, body):
    if "query1.finance.yahoo.com/v8/finance/chart/" in url:
        return yahoo_chart(re.search(r"chart/([^?]+)", url).group(1))
    if "finance/spark" in url:
        syms = re.search(r"symbols=([^&]+)", url).group(1).replace("%2C", ",").split(",")
        return json.dumps({"spark": {"result": [{"symbol": s, "response": [{"meta": {"regularMarketPrice": 100.0 + i}}]} for i, s in enumerate(syms)]}})
    if "/api/xbrl/frames/" in url:
        return frame(url)
    if "/api/xbrl/companyconcept/" in url:
        return concept(url)
    m = re.search(r"submissions/CIK(\d+)\.json", url)
    if m:
        return json.dumps(submissions(int(m.group(1))))
    if "companyfacts" in url:
        return json.dumps(companyfacts())
    if "api.finra.org" in url:
        rows = [{"settlementDate": f"2026-{m:02d}-{d}", "symbolCode": "AAPL", "currentShortPositionQuantity": 100e6 + m * 2e6 + int(d),
                 "previousShortPositionQuantity": 99e6 + m * 2e6, "averageDailyVolumeQuantity": 50e6, "daysToCoverQuantity": 2.1,
                 "changePercent": 1.5} for m in range(1, 12) for d in ("15", "28")]
        return json.dumps(rows)
    if "fails-deliver-data" in url:
        if "202611" in url:
            return ftd_zip()
        import urllib.error
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    if "-index-headers.html" in url:
        return headers(url)
    if url.endswith("sc13g.txt"):
        return "SCHEDULE 13G ... (11) Percent of class represented by amount in row (9): 8.4% ... (9) Aggregate amount beneficially owned: 1,250,000,000"
    if url.endswith("schedule13d.xml"):
        return "<edgarSubmission><formData><aggregateAmountOwned>5000000</aggregateAmountOwned><percentOfClass>12.5</percentOfClass></formData></edgarSubmission>"
    if "financial-pdfs" in url and url.endswith("FD.zip"):
        if "2026FD" in url:
            return house_zip()
        import urllib.error
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    if "ptr-pdfs" in url:
        return ptr_pdf(url.rsplit("/", 1)[1].replace(".pdf", ""))
    if url.endswith("8k.htm"):
        return EIGHT_K
    if url.endswith("annual10k.htm"):
        return ANNUAL_10K
    if "feeds.finance.yahoo.com" in url or "news.google.com/rss" in url:
        g = "google" in url
        items = "".join(f"<item><title>Apple story {i}{' - Reuters' if g else ''}</title><link>https://example.com/{i}</link>"
                        f"<pubDate>Fri, 1{i} Dec 2026 14:00:00 GMT</pubDate>{'<source url=\"https://reuters.com\">Reuters</source>' if g else ''}"
                        f"<description>Text {i}</description></item>" for i in range(5))
        return f"<?xml version=\"1.0\"?><rss><channel>{items}</channel></rss>"
    if "finnhub.io/api/v1/company-news" in url:
        return json.dumps([{"headline": "Apple story 1", "url": "https://x/1", "source": "Dup", "datetime": 1765900000},
                           {"headline": "Finnhub only", "url": "https://x/2", "source": "CNBC", "datetime": 1766000000, "summary": "s"}])
    if "finnhub.io/api/v1/stock/recommendation" in url:
        return json.dumps([{"period": "2026-12-01", "strongBuy": 10, "buy": 20, "hold": 8, "sell": 1, "strongSell": 0}])
    if "alphavantage.co/query" in url and "OVERVIEW" in url:
        return json.dumps({"Symbol": "AAPL", "AnalystTargetPrice": "310.5", "AnalystRatingStrongBuy": "8", "AnalystRatingBuy": "22",
                           "AnalystRatingHold": "9", "AnalystRatingSell": "1", "AnalystRatingStrongSell": "0", "ForwardPE": "30.1"})
    if "alphavantage.co/query" in url and "EARNINGS_ESTIMATES" in url:
        y = date.today().year
        return json.dumps({"symbol": "AAPL", "estimates": [
            {"date": f"{y + k}-09-30", "horizon": "fiscal year", "eps_estimate_average": str(8.5 + k), "eps_estimate_high": str(9 + k),
             "eps_estimate_low": str(8 + k), "eps_estimate_analyst_count": "31", "revenue_estimate_average": str(4.3e11 + k * 2e10)} for k in (0, 1)]
            + [{"date": f"{y}-03-31", "horizon": "next fiscal quarter", "eps_estimate_average": "2.1"}]})
    if "financialmodelingprep.com/stable/price-target-consensus" in url:
        return json.dumps([{"symbol": "AAPL", "targetHigh": 400, "targetLow": 200, "targetConsensus": 300, "targetMedian": 305}])
    if "financialmodelingprep.com/stable/grades-consensus" in url:
        return json.dumps([{"symbol": "AAPL", "strongBuy": 5, "buy": 25, "hold": 10, "sell": 2, "strongSell": 0, "consensus": "Buy"}])
    if "financialmodelingprep.com/stable/analyst-estimates" in url:
        y = date.today().year
        return json.dumps([{"symbol": "AAPL", "date": f"{y + k}-09-27", "epsAvg": 8 + k, "epsLow": 7 + k, "epsHigh": 9 + k,
                            "revenueAvg": 4.2e11 + k * 2e10, "numAnalystsEps": 30} for k in (-1, 0, 1, 2)])
    if "federalreserve.gov/monetarypolicy/fomccalendars" in url:
        y = date.today().year
        def panel(yr, pairs):
            return f"<h4><a>{yr} FOMC Meetings</a></h4>" + "".join(
                f'<div class="fomc-meeting__month col-xs-5"><strong>{m}</strong></div><div class="fomc-meeting__date col-xs-4">{d}</div>' for m, d in pairs)
        return panel(y + 1, [("January", "26-27"), ("March", "16-17*"), ("Apr/May", "30-1")]) + panel(y, [("December", "8-9*")])
    if "bls.gov/schedule/news_release/bls.ics" in url:
        t = date.today()
        evs = [(t + timedelta(days=5), "Consumer Price Index"), (t + timedelta(days=12), "Employment Situation"), (t + timedelta(days=3), "County Employment and Wages")]
        return "BEGIN:VCALENDAR\n" + "".join(f"BEGIN:VEVENT\nDTSTART:{d:%Y%m%d}T0830\nSUMMARY:{n}\nEND:VEVENT\n" for d, n in evs) + "END:VCALENDAR"
    if "bls.gov/schedule/news_release/" in url and url.endswith(".htm"):
        t = date.today() + timedelta(days=5 if "cpi" in url else 12 if "empsit" in url else 20 if "jolts" in url else 9)
        return (f"<table><thead><tr><th>Reference Month</th><th>Release Date</th><th>Release Time</th></tr></thead><tbody>"
                f"<tr><td>November 2026</td><td>{t:%b}. {t.day}, {t.year}</td><td>08:30 AM</td></tr>"
                f"<tr><td>October 2026</td><td>Nov. 13, 2026</td><td>10:00 AM</td></tr></tbody></table>")
    if "home.treasury.gov" in url:
        y = int(re.search(r"rates.csv/(\d{4})", url).group(1))
        cols = ["1 Mo", "2 Mo", "3 Mo", "6 Mo", "1 Yr", "2 Yr", "3 Yr", "5 Yr", "7 Yr", "10 Yr", "20 Yr", "30 Yr"]
        lines = ["Date," + ",".join(cols)]
        d = date(y, 12, 18) if y == date.today().year else date(y, 12, 31)
        while d.year == y and len(lines) < 250:
            if d.weekday() < 5:
                lines.append(f"{d:%m/%d/%Y}," + ",".join(f"{3.6 + i * 0.08 + (d.month - 6) * 0.01:.2f}" for i in range(len(cols))))
            d -= timedelta(days=1)
        return "\n".join(lines)
    if "api.stlouisfed.org/fred/releases/dates" in url:
        t = date.today()
        return json.dumps({"release_dates": [{"release_id": 53, "release_name": "Gross Domestic Product", "date": (t + timedelta(days=8)).isoformat()},
                                             {"release_id": 10, "release_name": "Consumer Price Index", "date": (t + timedelta(days=5)).isoformat()},
                                             {"release_id": 99, "release_name": "Some Minor Thing", "date": (t + timedelta(days=2)).isoformat()}]})
    return None


ANNUAL_10K = """<html><body><p>Item 1. Business</p>
<p>We depend on Taiwan Semiconductor Manufacturing Company Limited as the sole source supplier of our processors.</p>
<p>Sales to Microsoft Corporation accounted for 12% of our net revenue, and NVIDIA Corp is a large customer of our services.</p>
<p>We compete with Tesla and other device makers in many markets.</p>
<p>We entered into a strategic partnership agreement with Foxconn to co-develop new products.</p>
<p>Our credit agreement names JPMorgan Chase Bank, N.A. as administrative agent.</p></body></html>"""

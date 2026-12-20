"""Offline stand-ins for every API the app calls, shaped like the real responses.
Used by tests/test_app.py so the whole app can be exercised without network access."""
import urllib.error
import json
import re
from datetime import date


def _atom(entries):
    body = "".join(f"""<entry><title>{t}</title><link rel="alternate" type="text/html" href="{u}"/>
<summary type="html"> &lt;b&gt;Filed:&lt;/b&gt; 2026-12-12 &lt;b&gt;AccNo:&lt;/b&gt; {acc} &lt;b&gt;Size:&lt;/b&gt; 1 MB{extra}</summary>
<updated>2026-12-12T16:0{i}:00-05:00</updated><category scheme="https://www.sec.gov/" label="form type" term="{form}"/>
<id>urn:tag:sec.gov,2008:accession-number={acc}</id></entry>""" for i, (t, u, acc, form, extra) in enumerate(entries))
    return f'<?xml version="1.0" encoding="ISO-8859-1" ?><feed xmlns="http://www.w3.org/2005/Atom"><title>Latest Filings</title>{body}</feed>'


def current(form):
    rows = []
    for i, (name, cik) in enumerate([("Apple Inc.", "0000320193"), ("NVIDIA CORP", "0001045810"), ("Acme Robotics Inc", "0002099999")]):
        acc = f"{cik}-26-00000{i + 1}"
        extra = " &lt;br&gt;Item 2.02: Results of Operations&lt;br&gt;Item 9.01: Financial Statements" if form == "8-K" else ""
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{acc}-index.htm"
        rows.append((f"{form} - {name} ({cik}) (Filer)", url, acc, form, extra))
        if form == "4":
            rows.append((f"{form} - {name} ({cik}) (Issuer)", url, acc, form, extra))
    return _atom(rows)


TICKERS = {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
           "1": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"},
           "2": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT CORP"}}


def submissions(cik):
    forms = ["10-K", "8-K", "4", "4", "10-Q", "13F-HR", "13F-HR", "13F-HR", "NPORT-P"]
    periods = ["2026-09-27", "2026-12-01", "2026-12-05", "2026-12-06", "2026-06-28", "2026-09-30", "2026-06-30", "2026-03-31", "2026-09-30"]
    accs = [f"{cik:010d}-26-0000{i:02d}" for i in range(len(forms))]
    return {"cik": str(cik), "name": {320193: "Apple Inc.", 102909: "VANGUARD GROUP INC"}.get(cik, f"Company {cik}"),
            "tickers": ["AAPL"] if cik == 320193 else [], "exchanges": ["Nasdaq"], "sicDescription": "Electronic Computers",
            "stateOfIncorporation": "CA", "fiscalYearEnd": "0927",
            "filings": {"recent": {"accessionNumber": accs, "form": forms, "filingDate": ["2026-12-%02d" % (12 - i) for i in range(len(forms))],
                                   "reportDate": periods, "primaryDocument": ["doc.htm", "8k.htm", "xslF345X05/form4.xml", "xslF345X05/form4.xml", "q.htm", "primary_doc.xml", "primary_doc.xml", "primary_doc.xml", "primary_doc.xml"],
                                   "primaryDocDescription": [""] * len(forms), "items": ["", "2.02,9.01", "", "", "", "", "", "", ""]},
                        "files": []}}


def companyfacts():
    def series(tag, base, growth, instant=False):
        rows = []
        for i, y in enumerate(range(2016, 2026)):
            r = {"end": f"{y}-09-30", "val": round(base * growth ** i), "fy": y, "fp": "FY", "form": "10-K", "filed": f"{y}-11-01"}
            if not instant:
                r["start"] = f"{y - 1}-10-01"
            rows.append(r)
        return {tag: {"units": {"USD": rows}}}
    g = {}
    g.update(series("Revenues", 200e9, 1.08)); g.update(series("GrossProfit", 80e9, 1.09))
    g.update(series("OperatingIncomeLoss", 60e9, 1.09)); g.update(series("NetIncomeLoss", 50e9, 1.08))
    g.update(series("NetCashProvidedByUsedInOperatingActivities", 70e9, 1.07)); g.update(series("PaymentsToAcquirePropertyPlantAndEquipment", 10e9, 1.02))
    g.update(series("CashAndCashEquivalentsAtCarryingValue", 30e9, 1.0, True)); g.update(series("LongTermDebtNoncurrent", 90e9, 1.0, True))
    g.update(series("StockholdersEquity", 70e9, 1.0, True))
    return {"entityName": "Apple Inc.", "facts": {"us-gaap": g}}


FORM4 = """<?xml version="1.0"?><ownershipDocument><issuer><issuerCik>0000320193</issuerCik><issuerName>Apple Inc.</issuerName><issuerTradingSymbol>AAPL</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerName>Doe Jane</rptOwnerName></reportingOwnerId><reportingOwnerRelationship><isDirector>1</isDirector><isOfficer>1</isOfficer><officerTitle>CFO</officerTitle></reportingOwnerRelationship></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction><transactionDate><value>2026-12-10</value></transactionDate><transactionCoding><transactionCode>P</transactionCode></transactionCoding>
<transactionAmounts><transactionShares><value>1000</value></transactionShares><transactionPricePerShare><value>250.5</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts>
<postTransactionAmounts><sharesOwnedFollowingTransaction><value>5000</value></sharesOwnedFollowingTransaction></postTransactionAmounts></nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>"""


def infotable(variant):
    names = [("APPLE INC", "037833100", 300), ("MICROSOFT CORP", "594918104", 280), ("NVIDIA CORPORATION", "67066G104", 260 + variant * 30),
             ("AMAZON COM INC", "023135106", 150)] + ([("NEWCO INC", "000000001", 20)] if variant == 0 else [("OLDCO INC", "000000002", 25)])
    rows = "".join(f"""<infoTable><nameOfIssuer>{n}</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{c}</cusip><value>{v * 1_000_000_000}</value>
<shrsOrPrnAmt><sshPrnamt>{v * 1000 + variant * 300}</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion></infoTable>""" for n, c, v in names)
    return f'<?xml version="1.0"?><informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">{rows}</informationTable>'


def nport(variant):
    hold = [("Apple Inc", "AAPL", 7.1 - variant * 0.2), ("Microsoft Corp", "MSFT", 6.5), ("NVIDIA Corp", "NVDA", 6.9 + variant * 0.3), ("Infosys Ltd", "INFY", 1.2)]
    rows = "".join(f"""<invstOrSec><name>{n}</name><title>{n}</title><cusip>{i:09d}</cusip><identifiers><ticker value="{t}"/></identifiers>
<balance>1000</balance><units>NS</units><valUSD>{p * 1e9}</valUSD><pctVal>{p}</pctVal><assetCat>EC</assetCat><invCountry>{'IN' if t == 'INFY' else 'US'}</invCountry></invstOrSec>""" for i, (n, t, p) in enumerate(hold))
    return f"""<?xml version="1.0"?><edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData><genInfo><seriesName>iShares Core S&amp;P 500 ETF</seriesName><repPdDate>2026-0{9 - variant * 3}-30</repPdDate></genInfo>
<fundInfo><totAssets>700000000000</totAssets><netAssets>690000000000</netAssets></fundInfo><invstOrSecs>{rows}</invstOrSecs></formData></edgarSubmission>"""


def fred(series_id):
    lines = ["observation_date," + series_id]
    v = 100.0
    for y in range(2014, 2027):
        for m in range(1, 13):
            if (y, m) > (2026, 11):
                break
            v *= 1.002
            lines.append(f"{y}-{m:02d}-01,{v:.2f}")
    return "\n".join(lines)


def route(url, body):
    """Return bytes for a URL (and POST body)."""
    import fixtures_v2
    hit = fixtures_v2.route(url, body)
    if hit is not None:
        return hit
    if "browse-edgar" in url:
        cnt = re.search(r"count=(\d+)", url)
        if cnt and int(cnt.group(1)) not in (10, 20, 40, 80, 100):
            pass
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, None)  # what EDGAR really does
    if "browse-edgar" in url and "getcompany" in url and "13F-HR" in url:
        cik = int(re.search(r"CIK=(\d+)", url).group(1))
        ents = "".join(f"<entry><content type='text/xml'><accession-number>{cik:010d}-26-0000{i:02d}</accession-number><filing-date>2026-11-{14 - i:02d}</filing-date><filing-type>13F-HR</filing-type></content></entry>" for i in (5, 6, 7))
        return f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">{ents}</feed>'
    if url.endswith("primary_doc.xml") and "/102909/" in url:
        q = {"26000005/": "09-30-2026", "26000006/": "06-30-2026", "26000007/": "03-31-2026"}
        per = next(v for k, v in q.items() if k in url)
        return f'<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler"><formData><coverPage><periodOfReport>{per}</periodOfReport></coverPage></formData></edgarSubmission>'
    if "browse-edgar" in url and "getcurrent" in url:
        form = re.search(r"type=([^&]+)", url).group(1).replace("%2F", "/")
        return current(form)
    if "browse-edgar" in url and "getcompany" in url:
        return _atom([("NPORT-P", "https://www.sec.gov/x", f"0001100663-26-00000{i}", "NPORT-P", "") for i in (1, 2)]).replace(
            "</entry>", "<content type=\"text/xml\"><accession-number>ACC</accession-number><filing-date>2026-11-29</filing-date></content></entry>").replace(
            "ACC", "0001100663-26-000001", 1).replace("ACC", "0001100663-26-000002", 1)
    if url.endswith("company_tickers.json"):
        return json.dumps(TICKERS)
    if url.endswith("company_tickers_mf.json"):
        return json.dumps({"fields": ["cik", "seriesId", "classId", "symbol"], "data": [[1100663, "S000004310", "C000012345", "IVV"]]})
    m = re.search(r"submissions/CIK(\d+)\.json", url)
    if m:
        return json.dumps(submissions(int(m.group(1))))
    if "companyfacts" in url:
        return json.dumps(companyfacts())
    if url.endswith("index.json"):
        return json.dumps({"directory": {"item": [{"name": "form4.xml", "size": "3000"}, {"name": "infotable.xml", "size": "900000"},
                                                  {"name": "primary_doc.xml", "size": "2000"}, {"name": "doc.htm", "size": "50000"}]}})
    if url.endswith("form4.xml"):
        return FORM4
    if url.endswith("infotable.xml"):
        return infotable(0 if re.search(r"26000005/", url) else 1)
    if url.endswith("primary_doc.xml"):
        return nport(0 if "000001/" in url or "26000001/" in url else 1)
    if url.endswith("-index.htm"):
        return "<html>Series S000004310</html>"
    if "cik-lookup-data" in url:
        return "TIGER GLOBAL MANAGEMENT LLC:0001167483:\nVANGUARD GROUP INC:0000102909:\n"
    if "fredgraph" in url:
        return fred(re.search(r"id=([^&]+)", url).group(1))
    if "worldbank.org/v2/country?" in url or url.endswith("worldbank.org/v2/country"):
        return json.dumps([{}, [{"id": "IND", "iso2Code": "IN", "name": "India", "region": {"id": "SAS", "value": "South Asia"}, "incomeLevel": {"value": "Lower middle income"}},
                                {"id": "BRA", "iso2Code": "BR", "name": "Brazil", "region": {"id": "LCN", "value": "Latin America"}, "incomeLevel": {"value": "Upper middle income"}},
                                {"id": "WLD", "iso2Code": "1W", "name": "World", "region": {"id": "NA", "value": "Aggregates"}, "incomeLevel": {"value": "Aggregates"}}]])
    if "worldbank.org/v2/country/" in url:
        return json.dumps([{}, [{"date": str(y), "value": 3 + (y % 5) * 0.4} for y in range(2024, 1989, -1)]])
    if "imf.org" in url:
        ind, c = url.split("/api/v1/")[1].split("/")[:2]
        return json.dumps({"values": {ind: {c: {str(y): 4 + (y % 3) for y in range(2000, 2032)}}}})
    if "federalregister.gov" in url:
        return json.dumps({"count": 2, "results": [{"title": "Accelerating Semiconductor Manufacturing", "type": "Presidential Document", "subtype": "Executive Order",
                                                    "abstract": None, "html_url": "https://www.federalregister.gov/d/2026-1", "publication_date": "2026-12-11", "agencies": [{"name": "Executive Office of the President"}]}]})
    if "pib.gov.in" in url:
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)  # what PIB does to some readers
    if "rss" in url or "feeds" in url or "RssMain" in url or url.endswith(".html"):
        return '<?xml version="1.0"?><rss version="2.0"><channel><item><title>Monetary Policy Statement</title><link>https://example.gov/a</link><pubDate>Thu, 04 Dec 2026 10:00:00 GMT</pubDate><description>Repo rate raised</description></item></channel></rss>'
    if "spending_over_time" in url:
        return json.dumps({"results": [{"time_period": {"fiscal_year": str(y)}, "aggregated_amount": 1e9 * (y - 2016)} for y in range(2018, 2027)]})
    if "spending_by_award" in url:
        return json.dumps({"results": [{"Recipient Name": "QUANTUM CO", "Award Amount": 5e7, "Awarding Agency": "Department of Energy", "Description": "QUANTUM RESEARCH", "Start Date": "2026-03-01", "generated_internal_id": "CONT_AWD_1"}]})
    if "grants.gov" in url:
        return json.dumps({"data": {"oppHits": [{"id": 123, "number": "DE-FOA-1", "title": "Quantum testbeds", "agencyName": "DOE", "oppStatus": "forecasted", "openDate": "01/15/2027", "closeDate": ""}]}})
    raise RuntimeError(f"No fixture for {url}")

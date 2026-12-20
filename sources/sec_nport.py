"""ETF and mutual fund holdings from N-PORT filings (form NPORT-P), free from SEC EDGAR.

Funds report every month, but the SEC only publishes the last month of each fiscal quarter,
60 days after it ends. So holdings shown here are typically 2 to 5 months old.
SPY, QQQ and DIA are unit investment trusts, which do not file N-PORT; their presets point to
twin funds that track the same index (IVV/VOO, QQQM).
"""
import json
import re
import xml.etree.ElementTree as ET

import config
from core.http import get_json, get_text
from core.registry import route
from sources.sec_edgar import SEC, cik10, submissions
from sources.sec_13f import _strip_ns

ETFS = json.loads((config.DATA_DIR / "etfs.json").read_text(encoding="utf-8"))


def _mf_lookup(ticker):
    data, _ = get_json(f"{SEC}/files/company_tickers_mf.json", ttl="slow")
    fields = data["fields"]
    for row in data["data"]:
        rec = dict(zip(fields, row))
        if str(rec.get("symbol", "")).upper() == ticker.upper():
            return {"cik": cik10(rec["cik"]), "series": rec["seriesId"], "class": rec["classId"]}
    raise ValueError(f"{ticker} is not in the SEC's fund list (UITs like SPY, QQQ and DIA do not file N-PORT)")


def _series_filings(series, trust_cik):
    """NPORT-P filings for one series, newest first."""
    out = []
    try:
        text, _ = get_text(f"{SEC}/cgi-bin/browse-edgar", ttl="daily", params={
            "action": "getcompany", "CIK": series, "type": "NPORT-P", "dateb": "", "owner": "include",
            "count": 40, "output": "atom"})
        root = _strip_ns(ET.fromstring(text.encode()))
        for e in root.iter("entry"):
            content = e.find("content")
            acc = content.findtext("accession-number") if content is not None else None
            if not acc:
                m = re.search(r"\d{10}-\d{2}-\d{6}", ET.tostring(e, encoding="unicode"))
                acc = m.group(0) if m else None
            if acc:
                out.append({"accession": acc, "filed": (content.findtext("filing-date") if content is not None else "") or ""})
    except Exception:
        out = []
    if out:
        return out
    # Fallback: scan the trust's NPORT-P filings and read each index page for the series id.
    sub, _ = submissions(trust_cik)
    r = sub["filings"]["recent"]
    for i, form in enumerate(r["form"]):
        if form != "NPORT-P":
            continue
        acc = r["accessionNumber"][i]
        idx, _ = get_text(f"{SEC}/Archives/edgar/data/{int(trust_cik)}/{acc.replace('-', '')}/{acc}-index.htm", ttl="forever")
        if series in idx:
            out.append({"accession": acc, "filed": r["filingDate"][i]})
            if len(out) >= 4:
                break
    return out


def parse_nport(xml_text):
    root = _strip_ns(ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text))
    gen = root.find(".//genInfo")
    fund = root.find(".//fundInfo")
    rows = []
    for s in root.iter("invstOrSec"):
        ident = s.find("identifiers/ticker")
        rows.append({
            "name": (s.findtext("name") or "").strip(), "title": (s.findtext("title") or "").strip(),
            "cusip": (s.findtext("cusip") or "").strip(),
            "ticker": ident.get("value") if ident is not None else "",
            "shares": float(s.findtext("balance") or 0), "value": float(s.findtext("valUSD") or 0),
            "pct": float(s.findtext("pctVal") or 0), "asset": s.findtext("assetCat") or "",
            "country": s.findtext("invCountry") or "",
        })
    rows.sort(key=lambda r: r["value"], reverse=True)
    return {
        "series_name": gen.findtext("seriesName") if gen is not None else "",
        "period": gen.findtext("repPdDate") if gen is not None else "",
        "net_assets": float(fund.findtext("netAssets") or 0) if fund is not None else None,
        "holdings": rows,
    }


def _load(trust_cik, accession):
    folder = f"{SEC}/Archives/edgar/data/{int(trust_cik)}/{accession.replace('-', '')}"
    text, _ = get_text(f"{folder}/primary_doc.xml", ttl="forever")
    data = parse_nport(text)
    data["url"] = f"{folder}/{accession}-index.htm"
    data["accession"] = accession
    return data


@route("etfs/list", "Preset list of major ETFs grouped by theme")
def etf_list():
    return ETFS


@route("etfs/holdings", "An ETF's holdings with % of the fund, country split, and changes since its previous report")
def etf_holdings(ticker, top="50"):
    ticker = ticker.upper()
    preset = next((e for e in ETFS if e["ticker"] == ticker), {})
    look_up = preset.get("nport_ticker", ticker)
    ids = _mf_lookup(look_up)
    filings = _series_filings(ids["series"], ids["cik"])
    if not filings:
        raise ValueError(f"No N-PORT filings found for {look_up}")
    latest = _load(ids["cik"], filings[0]["accession"])
    prev = _load(ids["cik"], filings[1]["accession"]) if len(filings) > 1 else None
    countries = {}
    for r in latest["holdings"]:
        countries[r["country"] or "Other"] = countries.get(r["country"] or "Other", 0) + r["pct"]
    changes = []
    if prev:
        before = {(r["cusip"] or r["name"]): r for r in prev["holdings"]}
        for r in latest["holdings"][:int(top)]:
            b = before.get(r["cusip"] or r["name"])
            changes.append({"name": r["name"], "pct": r["pct"], "prev_pct": b["pct"] if b else None})
    top_n = int(top)
    return {
        "ticker": ticker, "looked_up": look_up, "name": latest["series_name"] or preset.get("name", ticker),
        "period": latest["period"], "prev_period": prev["period"] if prev else None, "url": latest["url"],
        "net_assets": latest["net_assets"], "count": len(latest["holdings"]),
        "top10_pct": sum(r["pct"] for r in latest["holdings"][:10]),
        "holdings": latest["holdings"][:top_n], "changes": changes,
        "countries": sorted(({"country": k, "pct": v} for k, v in countries.items()), key=lambda x: -x["pct"])[:12],
        "note": preset.get("note", "") or "Holdings come from the fund's latest public N-PORT report (2 to 5 months old).",
    }

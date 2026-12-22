"""Institutional holdings from 13F-HR filings: where big money managers have their US stock money.

Every manager with over $100M in US-listed stocks files a 13F within 45 days of each quarter end,
so holdings are a snapshot that is 45 to 135 days old. Free from SEC EDGAR.
"""
import difflib
import io
import json
import re
import statistics
import xml.etree.ElementTree as ET

import config
from core.http import fetch, get_json, get_text
from core.registry import route
from sources.sec_edgar import SEC, cik10, submissions

FUNDS = json.loads((config.DATA_DIR / "funds.json").read_text(encoding="utf-8"))
PEOPLE = json.loads((config.DATA_DIR / "superinvestors.json").read_text(encoding="utf-8"))


def _all_filings(cik, forms, max_pages=4):
    """Recent filings plus older pages, newest first."""
    sub, at = submissions(cik)
    blocks = [sub["filings"]["recent"]]
    for f in sub["filings"].get("files", [])[:max_pages]:
        older, _ = get_json(f"https://data.sec.gov/submissions/{f['name']}", ttl="slow")
        blocks.append(older)
    out = []
    for b in blocks:
        for i, form in enumerate(b["form"]):
            if form in forms:
                out.append({"form": form, "accession": b["accessionNumber"][i], "filed": b["filingDate"][i],
                            "period": b["reportDate"][i]})
    out.sort(key=lambda r: r["filed"], reverse=True)
    return sub, out, at


def _info_table_url(cik, accession):
    folder = f"{SEC}/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    idx, _ = get_json(f"{folder}/index.json", ttl="forever")
    names = [i["name"] for i in idx["directory"]["item"]]
    xmls = [n for n in names if n.lower().endswith(".xml") and n.lower() != "primary_doc.xml"]
    if not xmls:
        raise ValueError("This 13F has no machine-readable holdings table")
    sizes = {i["name"]: int(i.get("size") or 0) for i in idx["directory"]["item"]}
    return f"{folder}/{max(xmls, key=lambda n: sizes.get(n, 0))}", f"{folder}/{accession}-index.htm"


def _strip_ns(root):
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def parse_info_table(xml_bytes, in_thousands=False):
    """Stream-parse a 13F information table (BlackRock's is tens of MB) into one row per security."""
    if isinstance(xml_bytes, str):
        xml_bytes = xml_bytes.encode()
    rows, prices = {}, []
    for _, el in ET.iterparse(io.BytesIO(xml_bytes), events=("end",)):
        if el.tag.split("}")[-1] != "infoTable":
            continue
        f = {c.tag.split("}")[-1]: c for c in el.iter()}
        txt = lambda k: (f[k].text or "").strip() if k in f and f[k].text else ""
        cusip = txt("cusip").upper()
        put_call = txt("putCall")
        key = cusip + ("|" + put_call if put_call else "")
        value = float(txt("value") or 0) * (1000 if in_thousands else 1)
        shares = float(txt("sshPrnamt") or 0)
        r = rows.setdefault(key, {"name": txt("nameOfIssuer"), "cusip": cusip, "class": txt("titleOfClass"),
                                  "put_call": put_call, "value": 0.0, "shares": 0.0})
        if txt("sshPrnamtType").upper() != "PRN" and shares and value:
            prices.append(value / shares)
        r["value"] += value
        r["shares"] += shares
        el.clear()
    # Dollars have been required since 2023, but some managers (Baupost, AKO, Aquamarine) still file in thousands,
    # which shows up as a typical share price of a few cents.
    if not in_thousands and prices and statistics.median(prices) < 1:
        for r in rows.values():
            r["value"] *= 1000
    return list(rows.values())


PARSED_DIR = config.CACHE_DIR / "13f-v2"   # bump when parse_info_table changes


def _period(cik, accession):
    """Quarter end from the filing's cover page (periodOfReport, MM-DD-YYYY)."""
    folder = f"{SEC}/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    try:
        text, _ = get_text(f"{folder}/primary_doc.xml", ttl="forever")
        m = re.search(r"<(?:\w+:)?periodOfReport>\s*(\d\d)-(\d\d)-(\d{4})", text)
        if m:
            return f"{m.group(3)}-{m.group(1)}-{m.group(2)}"
    except Exception:
        pass
    return ""


def filings_13f(cik, limit=12):
    """A manager's 13F-HR filings, newest first. EDGAR's per-company feed filtered by form is used because
    big banks file so many other forms that their 13Fs drop out of the 'recent' list."""
    out = []
    try:
        text, _ = get_text(f"{SEC}/cgi-bin/browse-edgar", ttl="daily", params={
            "action": "getcompany", "CIK": cik10(cik), "type": "13F-HR", "dateb": "", "owner": "include",
            "count": 40, "output": "atom"})
        root = _strip_ns(ET.fromstring(text.encode()))
        for e in root.iter("entry"):
            c = e.find("content")
            if c is None or (c.findtext("filing-type") or "").strip() != "13F-HR":
                continue
            out.append({"form": "13F-HR", "accession": (c.findtext("accession-number") or "").strip(),
                        "filed": (c.findtext("filing-date") or "").strip(), "period": ""})
    except Exception:
        out = []
    if not out:
        _, out, _ = _all_filings(cik, {"13F-HR"}, max_pages=3)
    out = [f for f in out if f["accession"]][:limit]
    for f in out:
        if not f.get("period"):
            f["period"] = _period(cik, f["accession"])
    return out


def holdings_for(cik, filing):
    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    saved = PARSED_DIR / f"{filing['accession']}.json"
    if saved.exists():
        return json.loads(saved.read_text(encoding="utf-8"))
    url, index = _info_table_url(cik, filing["accession"])
    content, _ = fetch(url, ttl="forever", timeout=120)
    rows = parse_info_table(content, in_thousands=filing["filed"] < "2023-01-03")
    stocks = [r for r in rows if not r["put_call"]]
    total = sum(r["value"] for r in stocks) or 1
    for r in rows:
        r["pct"] = r["value"] / total * 100 if not r["put_call"] else None
    rows.sort(key=lambda r: r["value"], reverse=True)
    result = {"period": filing["period"], "filed": filing["filed"], "accession": filing["accession"],
              "url": index, "total_value": total, "positions": len(stocks), "rows": rows}
    saved.write_text(json.dumps(result), encoding="utf-8")
    return result


def _pick_cik(fund):
    """A fund entry may list several CIKs (e.g. after a corporate restructure): use the one with the newest 13F."""
    best = None
    for c in fund["ciks"]:
        try:
            filings = filings_13f(c)
            sub, _ = submissions(c)
        except Exception:
            continue
        if filings and (best is None or filings[0]["filed"] > best[1][0]["filed"]):
            best = (c, filings, sub)
    return best


def _person(p):
    label = p["name"] if p["name"].split()[0].strip(",") in p["firm"] else f"{p['name']} ({p['firm']})"
    return {"name": label, "kind": "Famous investor", "ciks": [p["cik"]], "about": p.get("closed") or p.get("about", "")}


@route("funds/list", "The preset list of big institutions and famous investors")
def fund_list():
    people = {cik10(p["cik"]) for p in PEOPLE if p.get("cik")}
    return [f for f in FUNDS if not people & {cik10(c) for c in f["ciks"]}] + \
        sorted((_person(p) for p in PEOPLE if p.get("cik")), key=lambda f: f["name"])


def _words(s):
    return re.sub(r"[^a-z0-9 ]", " ", s.lower()).split()


def people_search(q):
    """Presets whose person, firm or alias has every word of q (nicknames and small typos allowed)."""
    want, out = _words(q), []
    for p in PEOPLE:
        have = _words(" ".join([p["name"], p["firm"], p["search"], p.get("aka", "")]))
        if p.get("cik") and want and all(
                any(h.startswith(w) or (len(w) > 3 and difflib.SequenceMatcher(None, w, h).ratio() >= 0.8) for h in have)
                for w in want):
            out.append(dict(_person(p), cik=cik10(p["cik"])))
    seen = {p["cik"] for p in out}
    out += [dict(f, cik=cik10(f["ciks"][0])) for f in FUNDS if want and cik10(f["ciks"][0]) not in seen
            and all(any(h.startswith(w) for h in _words(f["name"])) for w in want)]
    return out


def sec_name_search(q, limit=15):
    """13F filers and everyone else in the SEC's full name list whose name contains q."""
    text, _ = get_text(f"{SEC}/Archives/edgar/cik-lookup-data.txt", ttl="forever")
    up = q.strip().upper()
    out = []
    for line in text.splitlines():
        if up in line.upper():
            m = re.match(r"^(.*):(\d{10}):$", line.strip())
            if m:
                out.append({"name": m.group(1).strip(), "cik": m.group(2)})
                if len(out) >= int(limit):
                    break
    return out


@route("funds/search", "Find a 13F filer by firm or by famous investor (then the SEC's full name list)")
def fund_search(q, limit="15"):
    people = people_search(q)
    known = {p["cik"] for p in people}
    try:
        filers = sec_name_search(q, limit)
    except Exception:
        if not people:
            raise
        filers = []
    return (people + [r for r in filers if r["cik"] not in known])[:int(limit)]


@route("funds/holdings", "A manager's latest 13F: every position, % of portfolio, and changes vs the prior quarter")
def fund_holdings(cik, top="60"):
    fund = next((f for f in FUNDS if cik10(cik) in [cik10(c) for c in f["ciks"]]), {"ciks": [cik]})
    picked = _pick_cik(fund)
    if not picked:
        raise ValueError("No 13F-HR filings found for this filer")
    use_cik, filings, sub = picked
    latest = holdings_for(use_cik, filings[0])
    while len(filings) > 1 and not any(r["value"] for r in latest["rows"]):   # a closed fund's empty final reports
        filings = filings[1:]
        latest = holdings_for(use_cik, filings[0])
    prev = None
    for f in filings[1:]:
        if f["period"] != filings[0]["period"]:
            prev = holdings_for(use_cik, f)
            break
    changes = {"new": [], "sold_out": [], "added": [], "trimmed": []}
    if prev:
        before = {r["cusip"]: r for r in prev["rows"] if not r["put_call"]}
        now = {r["cusip"]: r for r in latest["rows"] if not r["put_call"]}
        for c, r in now.items():
            if c not in before:
                changes["new"].append({"name": r["name"], "value": r["value"], "pct": r["pct"]})
            else:
                b = before[c]
                if b["shares"]:
                    chg = (r["shares"] - b["shares"]) / b["shares"] * 100
                    item = {"name": r["name"], "value": r["value"], "share_change_pct": chg, "pct": r["pct"]}
                    if chg >= 10:
                        changes["added"].append(item)
                    elif chg <= -10:
                        changes["trimmed"].append(item)
        for c, b in before.items():
            if c not in now:
                changes["sold_out"].append({"name": b["name"], "value": b["value"]})
        for k in changes:
            changes[k].sort(key=lambda r: r["value"], reverse=True)
            changes[k] = changes[k][:25]
    stocks = [r for r in latest["rows"] if not r["put_call"]]
    top_n = int(top)
    top10 = sum(r["pct"] for r in stocks[:10])
    return {"name": sub.get("name"), "cik": cik10(use_cik), "period": latest["period"], "filed": latest["filed"],
            "url": latest["url"], "total_value": latest["total_value"], "positions": latest["positions"],
            "top10_pct": top10, "holdings": stocks[:top_n],
            "options": [r for r in latest["rows"] if r["put_call"]][:20],
            "prev_period": prev["period"] if prev else None,
            "prev_total_value": prev["total_value"] if prev else None, "changes": changes,
            "note": "13F lists US-listed stocks and options only (no bonds, cash, private or foreign holdings). "
                    "It is filed up to 45 days after quarter end."}


@route("funds/history", "Quarter-by-quarter portfolio value and top holdings for up to 12 quarters")
def fund_history(cik, quarters="8"):
    fund = next((f for f in FUNDS if cik10(cik) in [cik10(c) for c in f["ciks"]]), {"ciks": [cik]})
    picked = _pick_cik(fund)
    if not picked:
        raise ValueError("No 13F-HR filings found for this filer")
    use_cik, filings = picked[0], picked[1]
    seen, points = set(), []
    for f in filings:
        if f["period"] in seen:
            continue
        seen.add(f["period"])
        try:
            h = holdings_for(use_cik, f)
        except Exception:
            continue
        stocks = [r for r in h["rows"] if not r["put_call"]]
        points.append({"period": h["period"], "total_value": h["total_value"], "positions": h["positions"],
                       "top": [{"name": r["name"], "cusip": r["cusip"], "pct": r["pct"]} for r in stocks[:10]]})
        if len(points) >= min(int(quarters), 12):
            break
    points.reverse()
    return {"cik": cik10(use_cik), "points": points}


@route("funds/who-owns", "Which preset funds hold a stock (by name or CUSIP), from their latest 13F")
def who_owns(q):
    up = q.strip().upper()
    out = []
    for fund in FUNDS:
        try:
            picked = _pick_cik(fund)
            if not picked:
                continue
            h = holdings_for(picked[0], picked[1][0])
        except Exception:
            continue
        for r in h["rows"]:
            if not r["put_call"] and (r["cusip"] == up or up in r["name"].upper()):
                out.append({"fund": fund["name"], "cik": cik10(picked[0]), "period": h["period"],
                            "name": r["name"], "value": r["value"], "shares": r["shares"], "pct": r["pct"]})
                break
    out.sort(key=lambda r: r["value"], reverse=True)
    return out

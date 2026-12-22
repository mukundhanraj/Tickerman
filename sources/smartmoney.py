"""Smart money around one stock: 5%+ stakes (Schedule 13D/13G), what about 40 famous investors did with it last
quarter (13F), and stock trades by members of Congress (House periodic transaction reports). All free.

Senate reports sit behind a terms-of-use page that blocks automated readers, and the President's trades are only
published as scanned PDFs by the Office of Government Ethics, so the page links to both instead of copying them.
"""
import io
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta

import config
from core.http import fetch, get_json, get_text
from core.registry import route
from sources import cusips
from sources.sec_13f import PEOPLE as INVESTORS, _strip_ns, filings_13f, holdings_for, sec_name_search
from sources.sec_edgar import SEC, cik10, resolve, submissions

STAKE_FORMS = {"SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A", "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A"}


# ---------- 13D / 13G stakes ----------

def _header(cik, acc):
    folder = f"{SEC}/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}"
    text, _ = get_text(f"{folder}/{acc}-index-headers.html", ttl="forever")
    text = re.sub(r"<[^>]+>", "\n", text)

    def block(name):
        m = re.search(name + r":\s*(.*?)(?=\n\s*(SUBJECT COMPANY|FILED BY|</SEC-HEADER>|$))", text, re.S)
        if not m:
            return {}
        b = m.group(1)
        nm = re.search(r"COMPANY CONFORMED NAME:\s*(.+)", b)
        ck = re.search(r"CENTRAL INDEX KEY:\s*(\d+)", b)
        return {"name": nm.group(1).strip() if nm else "", "cik": cik10(ck.group(1)) if ck else ""}
    return block("SUBJECT COMPANY"), block("FILED BY"), folder


def _percent(folder, primary):
    """Percent of class and shares from the filing itself (XML since 2024, text before)."""
    try:
        text, _ = get_text(f"{folder}/{primary.split('/')[-1]}", ttl="forever")
    except Exception:
        return None, None
    m = re.search(r"<percentOfClass>\s*([\d.]+)", text) or re.search(
        r"(?is)percent\s+of\s+class\s+represented.{0,300}?([\d]+\.?\d*)\s*%", text)
    s = re.search(r"<aggregateAmountOwned>\s*([\d.,]+)", text) or re.search(
        r"(?is)aggregate\s+amount\s+beneficially\s+owned.{0,300}?([\d,]{4,})", text)
    pct = float(m.group(1)) if m else None
    shares = float(s.group(1).replace(",", "")) if s else None
    return pct, shares


@route("stock/stakes", "5%+ ownership filings (Schedule 13D/13G): big owners of this company, and stakes it holds in others")
def stakes(ticker, count="16"):
    who = resolve(ticker)
    sub, at = submissions(who["cik"])
    r = sub["filings"]["recent"]
    holders, investments, seen = [], [], set()
    for i, form in enumerate(r["form"]):
        if form not in STAKE_FORMS:
            continue
        acc = r["accessionNumber"][i]
        try:
            subject, filer, folder = _header(who["cik"], acc)
        except Exception:
            continue
        pct, shares = _percent(folder, r["primaryDocument"][i])
        item = {"form": form, "filed": r["filingDate"][i], "activist": "13D" in form,
                "url": f"{folder}/{acc}-index.htm", "percent": pct, "shares": shares}
        if filer.get("cik") == who["cik"]:
            key = ("inv", subject.get("cik"))
            if key not in seen:
                seen.add(key)
                investments.append(dict(item, company=subject.get("name"), cik=subject.get("cik")))
        else:
            key = ("own", filer.get("cik"))
            if key not in seen:
                seen.add(key)
                holders.append(dict(item, owner=filer.get("name"), cik=filer.get("cik")))
        if len(seen) >= int(count):
            break
    return {"fetched_at": at, "holders": holders, "investments": investments,
            "note": "13D = an active owner who may push for change. 13G = a passive owner (often an index fund). "
                    "Only the newest filing per owner is shown."}


# ---------- famous investors (13F) ----------

BOOK_FILE = config.CACHE_DIR / "superinvestors.json"
BOOK_PREBUILT = config.DATA_DIR / "superinvestors_book.json"
_book = {"data": None, "building": False, "progress": ""}
_book_lock = threading.Lock()
SUFFIX = re.compile(r"\b(INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|HOLDINGS?|GROUP|CLASS [A-C]|"
                    r"CL [A-C]|COM|NEW|THE|N V|NV|SA|AG|SE|LLC|LP|DEL|ORD|SHS|COMMON STOCK)\b")


def norm(name):
    s = re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper().replace("&", " AND "))
    return re.sub(r"\s+", " ", SUFFIX.sub(" ", s)).strip()


def _resolve_investor(inv):
    """Use the CIK in the list if it really files 13Fs under that name, otherwise search the SEC's name list."""
    cands = [inv["cik"]] if inv.get("cik") else []
    try:
        cands += [r["cik"] for r in sec_name_search(inv["search"], 6)]
    except Exception:
        pass
    best = None
    for c in dict.fromkeys(cands):
        try:
            f = filings_13f(c)
        except Exception:
            continue
        if f and (best is None or f[0]["filed"] > best[1][0]["filed"]):
            best = (c, f)
    return best


def build_book(progress=lambda s: None, investors=None):
    investors = [i for i in (INVESTORS if investors is None else investors) if not i.get("closed")]
    out = []
    for n, inv in enumerate(investors):
        progress(f"{inv['firm']} ({n + 1}/{len(investors)})")
        picked = _resolve_investor(inv)
        if not picked:
            continue
        cik, filings = picked
        try:
            latest = holdings_for(cik, filings[0])
            prev = next((holdings_for(cik, f) for f in filings[1:] if f["period"] != filings[0]["period"]), None)
        except Exception:
            continue
        before = {r["cusip"]: r["shares"] for r in (prev or {}).get("rows", []) if not r["put_call"]}
        hold = {}
        for r in latest["rows"]:
            if r["put_call"]:
                continue
            hold[r["cusip"]] = [r["name"], r["shares"], r["value"], r["pct"], before.get(r["cusip"])]
        sold = {c: [r["name"], 0, 0, 0, r["shares"]] for c, r in
                {r["cusip"]: r for r in (prev or {}).get("rows", []) if not r["put_call"]}.items() if c not in hold}
        out.append({"name": inv["name"], "firm": inv["firm"], "cik": cik10(cik), "period": latest["period"],
                    "prev_period": prev["period"] if prev else None, "total": latest["total_value"],
                    "holdings": hold, "sold": sold})
    return {"built": time.time(), "investors": out}


def book(wait=False):
    with _book_lock:
        d = _book["data"]
        if not d:
            for path in (BOOK_FILE, BOOK_PREBUILT):
                if path.exists():
                    try:
                        cand = json.loads(path.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    if not d or cand["built"] > d["built"]:
                        d = cand
            _book["data"] = d
        stale = not d or time.time() - d["built"] > 7 * 24 * 3600
        if stale and not _book["building"] and not config.HOSTED:
            _book["building"] = True
            threading.Thread(target=_build_book_bg, daemon=True).start()
    if wait and not d:
        while _book["building"]:
            time.sleep(1)
        return _book["data"]
    return d


def _build_book_bg():
    try:
        d = build_book(lambda s: _book.__setitem__("progress", s))
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        BOOK_FILE.write_text(json.dumps(d), encoding="utf-8")
        _book["data"] = d
    finally:
        _book["building"] = False


@route("smart/investors", "The famous-investor list with each one's latest 13F size and top holdings")
def investors():
    d = book()
    if not d:
        return {"ready": False, "building": _book["building"], "progress": _book["progress"], "list": INVESTORS}
    out, tickers = [], cusips.load()
    for inv in d["investors"]:
        top = sorted(inv["holdings"].items(), key=lambda h: -h[1][2])[:10]
        out.append({"name": inv["name"], "firm": inv["firm"], "cik": inv["cik"], "period": inv["period"],
                    "total": inv["total"], "positions": len(inv["holdings"]),
                    "top": [{"name": t[0], "pct": t[3], "ticker": tickers.get(c, "")} for c, t in top]})
    return {"ready": True, "built": d["built"], "investors": out}


@route("smart/investor", "One famous investor's latest 13F: holdings, % of portfolio, and what changed since the quarter before")
def investor(cik, top="300"):
    inv = next((i for i in (book() or {"investors": []})["investors"] if i["cik"] == cik10(cik)), None)
    if not inv:
        raise ValueError("This investor is not in the famous-investor list")
    tickers, rows = cusips.load(), []
    for cusip, (name, shares, value, pct, before) in inv["holdings"].items():
        change = (shares - before) / before * 100 if before else None
        action = ("" if not inv["prev_period"] else "New" if not before else "Added" if change > 0.5 else
                  "Reduced" if change < -0.5 else "Same")
        rows.append({"name": name, "ticker": tickers.get(cusip, ""), "shares": shares, "value": value, "pct": pct,
                     "action": action, "change_pct": change})
    rows.sort(key=lambda r: -r["value"])
    sold = [{"name": h[0], "ticker": tickers.get(c, ""), "shares": h[4]} for c, h in inv["sold"].items()]
    who = next((p for p in INVESTORS if p["name"] == inv["name"]), {})

    def moved(action):
        return [r for r in rows if r["action"] == action][:10]
    return {"name": inv["name"], "firm": inv["firm"], "cik": inv["cik"], "about": who.get("about", ""),
            "period": inv["period"], "prev_period": inv["prev_period"], "total": inv["total"], "positions": len(rows),
            "top10_pct": sum(r["pct"] for r in rows[:10]), "holdings": rows[:int(top)],
            "new": moved("New"), "added": moved("Added"), "reduced": moved("Reduced"),
            "sold": sold[:10], "sold_count": len(sold),
            "url": f"{SEC}/cgi-bin/browse-edgar?action=getcompany&CIK={inv['cik']}&type=13F-HR",
            "note": "13F lists US-listed stocks only (no bonds, cash, private or foreign holdings), and is filed up to "
                    "45 days after quarter end."}


@route("stock/investors", "What the famous investors did with one stock last quarter, with a verdict")
def stock_investors(ticker):
    who = resolve(ticker)
    d = book()
    if not d:
        return {"ready": False, "building": _book["building"], "progress": _book["progress"]}
    target = norm(who["name"])
    cusips = set()
    for inv in d["investors"]:
        for c, h in list(inv["holdings"].items()) + list(inv["sold"].items()):
            n = norm(h[0])
            if n and (n == target or (len(n) > 3 and (target.startswith(n + " ") or n.startswith(target + " ")))):
                cusips.add(c)
    rows, holders_by_cusip = [], {}
    for inv in d["investors"]:
        for c in inv["holdings"]:
            holders_by_cusip[c] = holders_by_cusip.get(c, 0) + 1
    for inv in d["investors"]:
        for c in cusips:
            h = inv["holdings"].get(c) or inv["sold"].get(c)
            if not h:
                continue
            name, shares, value, pct, prev = h
            change = None if not prev else (shares - prev) / prev * 100
            action = ("New position" if not prev and shares else "Sold out" if not shares else
                      "Added" if change and change > 0.5 else "Reduced" if change and change < -0.5 else "No change")
            rows.append({"investor": inv["name"], "firm": inv["firm"], "period": inv["period"], "shares": shares,
                         "value": value, "pct_of_portfolio": pct, "share_change_pct": change, "action": action,
                         "share_change": None if prev is None else shares - prev})
            break
    buys = sum(1 for r in rows if r["action"] in ("New position", "Added"))
    sells = sum(1 for r in rows if r["action"] in ("Sold out", "Reduced"))
    held = sum(1 for r in rows if r["shares"])
    rank = None
    if cusips:
        counts = sorted(set(holders_by_cusip.values()), reverse=True)
        mine = max(holders_by_cusip.get(c, 0) for c in cusips)
        rank = sum(1 for v in holders_by_cusip.values() if v > mine) + 1 if mine else None
    rows.sort(key=lambda r: -(r["value"] or 0))
    return {"ready": True, "rows": rows, "held_by": held, "of": len(d["investors"]), "rank": rank,
            "buys": buys, "sells": sells, "verdict": _verdict(buys, sells, "Accumulating", "Distributing")}


def _verdict(buys, sells, up, down):
    if buys == sells == 0:
        return {"label": "No activity", "tone": "neutral", "buys": 0, "sells": 0}
    tone = "good" if buys > sells else "bad" if sells > buys else "neutral"
    return {"label": up if buys > sells else down if sells > buys else "Mixed", "tone": tone, "buys": buys, "sells": sells}


# ---------- Congress (House periodic transaction reports) ----------

HOUSE = "https://disclosures-clerk.house.gov/public_disc"


def house_filings(year):
    content, _ = fetch(f"{HOUSE}/financial-pdfs/{year}FD.zip", ttl="daily")
    z = zipfile.ZipFile(io.BytesIO(content))
    xml_name = next(n for n in z.namelist() if n.lower().endswith(".xml"))
    root = _strip_ns(ET.fromstring(z.read(xml_name)))
    out = []
    for m in root.iter("Member"):
        if (m.findtext("FilingType") or "").strip() != "P":
            continue
        name = " ".join(x for x in [m.findtext("Prefix"), m.findtext("First"), m.findtext("Last"), m.findtext("Suffix")] if x).strip()
        try:
            filed = datetime.strptime((m.findtext("FilingDate") or "").strip(), "%m/%d/%Y").date().isoformat()
        except ValueError:
            filed = ""
        doc = (m.findtext("DocID") or "").strip()
        out.append({"member": name, "district": (m.findtext("StateDst") or "").strip(), "filed": filed, "doc": doc,
                    "url": f"{HOUSE}/ptr-pdfs/{year}/{doc}.pdf", "year": year})
    out.sort(key=lambda r: r["filed"], reverse=True)
    return out


def _pdf_strings(data):
    """Rough text from a PDF made by a word processor: every literal string drawn on the page, in order."""
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        parts = []
        for tok in re.finditer(rb"\[(.*?)\]\s*TJ|\((.*?)(?<!\\)\)\s*Tj|(T\*|ET|Td|TD|')", raw, re.S):
            if tok.group(1) is not None:
                parts.append(b"".join(re.findall(rb"\(((?:\\.|[^\\)])*)\)", tok.group(1))))
            elif tok.group(2) is not None:
                parts.append(tok.group(2))
            else:
                parts.append(b"\n")
        chunks.append(b"".join(parts))
    text = b"\n".join(chunks).decode("latin-1")
    text = re.sub(r"\\([()\\])", r"\1", text)
    return re.sub(r"[ \t]+", " ", text)


TRADE = re.compile(r"\(([A-Z][A-Z.\-]{0,6})\)\s*(?:\[([A-Z]{2})\])?.{0,200}?\b(P|S \(partial\)|S|E)\s+"
                   r"(\d{1,2}/\d{1,2}/\d{4})\s*(\d{1,2}/\d{1,2}/\d{4})\s*(\$[\d,]+\s*-\s*\$[\d,]+|Over \$[\d,]+|\$[\d,]+)", re.S)
TYPES = {"P": "Buy", "S": "Sell", "S (partial)": "Sell (partial)", "E": "Exchange"}


def _pdf_text(data):
    """House reports use embedded fonts that need a real PDF reader. pypdf (free) is used when installed:
    the nightly GitHub Action installs it; otherwise fall back to the rough reader above."""
    try:
        import pypdf
        return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(data)).pages).replace("\x00", "")
    except ImportError:
        return _pdf_strings(data)
    except Exception:
        return _pdf_strings(data)


def parse_ptr(data):
    text = _pdf_text(data)
    out = []
    for m in TRADE.finditer(text):
        def iso(s):
            try:
                return datetime.strptime(s, "%m/%d/%Y").date().isoformat()
            except ValueError:
                return ""
        out.append({"ticker": m.group(1), "asset_type": m.group(2) or "", "type": TYPES.get(m.group(3), m.group(3)),
                    "traded": iso(m.group(4)), "notified": iso(m.group(5)), "amount": re.sub(r"\s+", " ", m.group(6))})
    return out


POLITICIANS_PREBUILT = config.DATA_DIR / "politicians.json"


def _prebuilt_politicians():
    try:
        return json.loads(POLITICIANS_PREBUILT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def build_politicians(progress=print, limit=4000):
    """Read every House trade report from this year and last (plus executive-branch 278-T reports) for the nightly
    data file. Reports already read on an earlier night are reused, so each night only downloads the new ones."""
    prev = {f["url"]: f for f in ((_prebuilt_politicians() or {}).get("filings") or [])}
    y = date.today().year
    filings = house_filings(y)
    try:
        filings += house_filings(y - 1)
    except Exception:
        pass
    out, readable, fetched = [], 0, 0
    for i, f in enumerate(filings[:limit]):
        if i % 100 == 0:
            progress(f"House reports: {i}/{min(limit, len(filings))} ({fetched} downloaded)")
        old = prev.get(f["url"])
        if old is not None and "trades" in old:
            trades = old["trades"]
        else:
            try:
                content, _ = fetch(f["url"], ttl="forever")
                fetched += 1
                trades = parse_ptr(content)
            except Exception:
                trades = []
        readable += bool(trades)
        out.append(dict(f, chamber="House", trades=trades, readable=bool(trades)))
    covers = "House trade reports from this year and last"
    try:
        from sources import officials
        execs = officials.build(prev, progress)
        out += execs
        readable += sum(1 for f in execs if f["readable"])
        if execs:
            covers += ", plus the President's and senior officials' OGE 278-T reports"
    except Exception as exc:
        progress(f"Executive-branch reports skipped: {exc}")
    out.sort(key=lambda f: f["filed"], reverse=True)
    return {"built": time.time(), "filings": out, "readable": readable, "covers": covers}


def recent_trades(limit=60):
    pre = _prebuilt_politicians()
    if pre and pre.get("readable"):
        return pre["filings"][:limit]
    y = date.today().year
    filings = house_filings(y)
    if len(filings) < limit:
        try:
            filings += house_filings(y - 1)
        except Exception:
            pass
    out = []
    for f in filings[:limit]:
        try:
            content, _ = fetch(f["url"], ttl="forever")
            trades = parse_ptr(content)
        except Exception:
            trades = []
        out.append(dict(f, trades=trades, readable=bool(trades)))
    return out


def _range(amount):
    nums = [int(x.replace(",", "")) for x in re.findall(r"\$([\d,]+)", amount or "")]
    if not nums:
        return None, None
    if (amount or "").lower().startswith("over"):
        return nums[0], None
    return nums[0], nums[-1]


@route("politicians/recent", "Newest stock-trade reports by members of the House, with the trades read from each report")
def politicians_recent(limit="40"):
    rows = recent_trades(int(limit))
    return {"filings": rows,
            "senate": "https://efdsearch.senate.gov/search/",
            "president": "https://extapps2.oge.gov/web/OGE.nsf/Officials%20Individual%20Disclosures%20Search%20Collection",
            "note": "House members must report stock trades over $1,000 within 45 days. Amounts are ranges by law. "
                    "Some reports are scanned images that can't be read automatically: open the PDF for those."}


@route("stock/politicians", "House members' reported trades in one stock, from the newest reports")
def stock_politicians(ticker, scan="120"):
    who = resolve(ticker)
    sym = (who["ticker"] or ticker).upper()
    rows = []
    pre = _prebuilt_politicians()
    scan = str(len(pre["filings"])) if pre and pre.get("readable") else scan
    for f in recent_trades(int(scan)):
        for t in f["trades"]:
            if t["ticker"] == sym:
                rows.append(dict(t, member=f["member"], district=f["district"], filed=f["filed"], url=f["url"]))
    rows.sort(key=lambda r: r["traded"] or r["filed"], reverse=True)
    from sources import prices
    try:
        hist = prices.history(sym)["rows"] if rows else []
    except Exception:
        hist = []
    for r in rows:
        r["low"], r["high"] = _range(r["amount"])
        r["price"] = prices.close_on(hist, r["traded"]) if hist and r["traded"] else None
    since = (date.today() - timedelta(days=183)).isoformat()
    def total(kind):
        sel = [r for r in rows if (r["traded"] or r["filed"]) >= since and (r["type"] == "Buy" if kind == "buy" else r["type"].startswith("Sell"))]
        return {"trades": len(sel), "low": sum(r["low"] or 0 for r in sel), "high": sum(r["high"] or r["low"] or 0 for r in sel)}
    buys = sum(1 for r in rows if r["type"] == "Buy")
    sells = sum(1 for r in rows if r["type"].startswith("Sell"))
    return {"rows": rows, "scanned": int(scan), "verdict": _verdict(buys, sells, "Accumulating", "Selling"),
            "buys_2q": total("buy"), "sells_2q": total("sell"), "from_prebuilt": bool(pre and pre.get("readable")),
            "senate": "https://efdsearch.senate.gov/search/"}

"""Who owns what: big companies' and VC firms' stakes in other companies, each with its source.

Three layers, from most to least exact:
1. 13F filings (SEC): public-stock holdings of companies and VC firms that file one (Alphabet, Amazon, Nvidia, a16z...).
   Built nightly into data/stakes_book.json with the same code as the famous-investor book.
2. A hand-checked list of reported stakes in private companies (data/private_stakes.json), each with a source link,
   date and confidence. Private stakes have no filing, so this is only what was publicly reported.
3. VC firms' own portfolio pages (names and status only, no amounts: firms don't publish those). Built nightly into
   data/vc_portfolios.json, only from pages whose robots.txt allows it.

The IPO watch matches the newest S-1/F-1 filings against layers 2 and 3, to show who stands to gain from a listing.
"""
import html
import json
import re
import time
import urllib.robotparser

import config
from core.http import fetch
from core.registry import route
from sources import cusips

INVESTORS = json.loads((config.DATA_DIR / "stake_investors.json").read_text(encoding="utf-8"))
PRIVATE = config.DATA_DIR / "private_stakes.json"
BOOK = config.DATA_DIR / "stakes_book.json"
VC_FILE = config.DATA_DIR / "vc_portfolios.json"

VC_SITES = [  # firms whose portfolio page lists companies in the HTML; Founders Fund and Kleiner Perkins disallow robots
    {"firm": "Andreessen Horowitz (a16z)", "url": "https://a16z.com/portfolio/", "parser": "a16z"},
    {"firm": "Sequoia Capital", "url": "https://sequoiacap.com/our-companies/", "parser": "sequoia"},
    {"firm": "Khosla Ventures", "url": "https://www.khoslaventures.com/portfolio/", "parser": "khosla"},
    {"firm": "General Catalyst", "url": "https://www.generalcatalyst.com/portfolio", "parser": "gc"},
    {"firm": "Accel", "url": "https://www.accel.com/relationships", "parser": "accel"},
    {"firm": "Greylock", "url": "https://greylock.com/portfolio/", "parser": "greylock"},
    {"firm": "Index Ventures", "url": "https://www.indexventures.com/companies/", "parser": "jsonld"},
    {"firm": "GV (Google Ventures)", "url": "https://www.gv.com/portfolio/", "parser": "jsonld"},
    {"firm": "NEA", "url": "https://www.nea.com/portfolio", "parser": "jsonld"},
]


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


# ---------- VC portfolio pages ----------

def _status(text):
    """'IPO: COIN' / 'NYSE: DASH' / 'IPO/Public. NASDAQ: HOOD' / 'Acquired by X' -> (status, ticker)."""
    t = html.unescape(text or "")
    m = re.search(r"(?:NYSE|NASDAQ|Nasdaq|IPO|NYSE American|LSE|TSX)\s*:\s*([A-Z][A-Z.\-]{0,6})", t)
    if m:
        return "Public", m.group(1)
    if re.search(r"acqui", t, re.I):
        return "Acquired", ""
    if re.search(r"\bpublic\b|\bIPO\b", t, re.I):
        return "Public", ""
    return ("Private" if re.search(r"private|active", t, re.I) else ""), ""


def parse_portfolio(parser, page):
    out = []
    if parser == "a16z":
        for raw in re.findall(r"data-company='([^']+)'", page):
            try:
                d = json.loads(html.unescape(raw))
            except ValueError:
                continue
            st, tk = _status(d.get("tag") or d.get("status") or "")
            if (d.get("status") or "") == "Exits" and not st:
                st = "Exited"
            out.append({"name": d.get("name") or d.get("post_title"), "status": st or "Private", "ticker": tk})
    elif parser == "sequoia":
        out = [{"name": n} for n in re.findall(r'<h2 class="framer-text framer-styles-preset-1kkcq9s"[^>]*>([^<]{1,60})</h2>', page)]
    elif parser == "khosla":
        for tick, name in re.findall(r'class="stock-ticker-text">([^<]*)</div></div><img[^>]*alt="([^"]+)" class="company-card-image"', page):
            st, tk = _status(tick)
            out.append({"name": name, "status": st, "ticker": tk})
        out += [{"name": n} for n in re.findall(r'alt="([^"]+)" class="company-card-image"', page)]
    elif parser == "gc":
        out = [{"name": n} for n in re.findall(r'class="heading-style-h2 text-wight-normal">([^<]{1,60})</', page)]
    elif parser == "accel":
        out = [{"name": n} for n in re.findall(r'aria-label="View (.{1,60}?) company details"', page)]
    elif parser == "greylock":
        out = [{"name": n} for n in re.findall(r'href="/portfolio/[^"/]+/"><div[^>]*><img[^>]*alt="([^"]{1,60})"', page)]
    elif parser == "jsonld":
        for m in re.finditer(r'"@type":\s*"(?:ListItem|Organization)"[^{}]*?"name":\s*"([^"]{1,80})"(?:[^{}]*?"description":\s*"([^"]*)")?', page):
            st, tk = _status(m.group(2) or "")
            out.append({"name": m.group(1), "status": st, "ticker": tk})
    seen, clean = set(), []
    for r in out:
        n = html.unescape((r.get("name") or "").strip())
        if not n or n.lower() in seen or len(n) < 2:
            continue
        seen.add(n.lower())
        clean.append({"name": n, "status": r.get("status") or "", "ticker": r.get("ticker") or ""})
    return clean


def _robots_ok(url):
    root = "/".join(url.split("/")[:3])
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(root + "/robots.txt")
    try:
        rp.read()
    except Exception:
        return False
    return rp.can_fetch(config.USER_AGENT, url)


def build_vc(progress=print):
    firms = []
    old = {f["firm"]: f for f in _load(VC_FILE, {}).get("firms", [])}
    for s in VC_SITES:
        try:
            if not _robots_ok(s["url"]):
                progress(f"{s['firm']}: robots.txt disallows, skipped")
                continue
            content, _ = fetch(s["url"], ttl="daily", timeout=60)
            companies = parse_portfolio(s["parser"], content.decode("utf-8", "replace"))
        except Exception as exc:
            progress(f"{s['firm']}: {exc}")
            companies = []
        if len(companies) < 5 and s["firm"] in old:  # page changed shape: keep the last good list
            firms.append(dict(old[s["firm"]], stale=True))
            continue
        progress(f"{s['firm']}: {len(companies)} companies")
        firms.append({"firm": s["firm"], "url": s["url"], "companies": companies, "checked": time.strftime("%Y-%m-%d")})
    return {"built": time.time(), "firms": firms}


def build_book(progress=print):
    from sources import smartmoney
    out = smartmoney.build_book(progress, investors=INVESTORS)
    kinds = {i["firm"]: i for i in INVESTORS}
    for inv in out["investors"]:
        meta = kinds.get(inv["firm"], {})
        inv["kind"], inv["ticker"] = meta.get("kind", ""), meta.get("ticker", "")
    return out


# ---------- reading ----------

ALIASES = {"space exploration techn": "spacex", "space exploration technologies": "spacex", "space expl": "spacex",
           "space exploration": "spacex", "openai group": "openai", "google": "alphabet"}


def _norm(name):
    s = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    s = re.sub(r"\s+", " ", s).strip()
    for k, v in ALIASES.items():
        if s == k or s.startswith(k + " "):
            s = v + s[len(k):]
            break
    s = re.sub(r"\b(inc|corp|corporation|co|ltd|plc|pbc|holdings?|technologies|technology|tech|labs|the|class [a-c]|cl [a-c]|com)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _same(a, b):
    a, b = _norm(a), _norm(b)
    return bool(a) and (a == b or (len(a) >= 5 and b.startswith(a + " ")) or (len(b) >= 5 and a.startswith(b + " ")))


@route("stakes/overview", "Big companies and VC firms: their listed holdings (13F), reported private stakes and portfolio counts")
def overview():
    book = _load(BOOK, {"investors": []})
    priv = _load(PRIVATE, {"stakes": []})
    vc = _load(VC_FILE, {"firms": []})
    tickers = cusips.load()
    rows = []
    for inv in book["investors"]:
        top = sorted(inv["holdings"].items(), key=lambda h: -h[1][2])[:6]
        rows.append({"id": inv["firm"], "name": inv["name"], "firm": inv["firm"], "kind": inv.get("kind", ""),
                     "ticker": inv.get("ticker", ""), "period": inv["period"], "total": inv["total"],
                     "positions": len(inv["holdings"]), "top": [{"name": t[0], "pct": t[3], "ticker": tickers.get(c, "")} for c, t in top],
                     "private": [s for s in priv["stakes"] if s["investor"] == inv["name"]]})
    listed = {r["name"] for r in rows}
    for name in dict.fromkeys(s["investor"] for s in priv["stakes"]):
        if name not in listed:  # e.g. Microsoft files no 13F but has reported private stakes
            st = [s for s in priv["stakes"] if s["investor"] == name]
            rows.append({"id": name, "name": name, "firm": name, "kind": "Company", "ticker": st[0].get("investor_ticker", ""),
                         "period": None, "total": None, "positions": 0, "top": [], "private": st})
    return {"investors": rows, "private_note": priv.get("note"), "private_checked": priv.get("checked"),
            "vc": [{"firm": f["firm"], "url": f["url"], "count": len(f["companies"]),
                    "public": sum(1 for c in f["companies"] if c["status"] == "Public"),
                    "checked": f.get("checked"), "stale": f.get("stale", False)} for f in vc["firms"]],
            "built": book.get("built"), "vc_built": vc.get("built")}


@route("stakes/investor", "One company's or VC firm's full 13F holdings, reported private stakes and portfolio list")
def investor(id):
    book = _load(BOOK, {"investors": []})
    priv = _load(PRIVATE, {"stakes": []})
    vc = _load(VC_FILE, {"firms": []})
    inv = next((i for i in book["investors"] if id in (i["firm"], i["name"])), None)
    firm_vc = next((f for f in vc["firms"] if id.split(" (")[0].lower() in f["firm"].lower()
                    or f["firm"].lower().startswith(id.lower())), None)
    name = inv["name"] if inv else id
    if not inv and not firm_vc and not any(s["investor"] == name for s in priv["stakes"]):
        raise ValueError(f"Unknown investor: {id}")
    holdings, tickers = [], cusips.load()
    if inv:
        for cusip, (hname, shares, value, pct, prev) in inv["holdings"].items():
            change = None if not prev else (shares - prev) / prev * 100
            holdings.append({"name": hname, "ticker": tickers.get(cusip, ""), "shares": shares, "value": value, "pct": pct,
                             "action": "New" if not prev else "Added" if change and change > 0.5 else
                             "Reduced" if change and change < -0.5 else "Same", "change_pct": change})
        holdings.sort(key=lambda h: -h["value"])
    return {"name": name, "firm": inv["firm"] if inv else (firm_vc["firm"] if firm_vc else name),
            "kind": inv.get("kind", "") if inv else ("VC" if firm_vc else "Company"),
            "period": inv["period"] if inv else None, "total": inv["total"] if inv else None, "holdings": holdings,
            "sold": [v[0] for v in (inv or {}).get("sold", {}).values()],
            "private": [s for s in priv["stakes"] if s["investor"] == name],
            "portfolio": firm_vc["companies"] if firm_vc else [], "portfolio_url": firm_vc["url"] if firm_vc else None,
            "sources": "13F filings (SEC), the hand-checked private-stake list, and the firm's own portfolio page"}


@route("stakes/company", "Who holds a company: companies and VC firms with a 13F position, a reported stake or it in their portfolio")
def company(q="", ticker=""):
    if ticker and not q:
        from sources import sec_edgar
        q = sec_edgar.resolve(ticker)["name"]
    book = _load(BOOK, {"investors": []})
    priv = _load(PRIVATE, {"stakes": []})
    vc = _load(VC_FILE, {"firms": []})
    rows = []
    for inv in book["investors"]:
        for hname, shares, value, pct, prev in inv["holdings"].values():
            if _same(q, hname):
                rows.append({"holder": inv["name"], "kind": inv.get("kind", ""), "how": f"13F, {inv['period']}",
                             "detail": f"{pct:.1f}% of its 13F portfolio", "value": value, "confidence": "Exact (SEC filing)"})
    for s in priv["stakes"]:
        if _same(q, s["company"]):
            rows.append({"holder": s["investor"], "kind": "Company", "how": f"Reported {s['as_of']}",
                         "detail": f"{s['stake']}. {s['invested']}", "value": None, "confidence": s["confidence"],
                         "source": s["source"], "url": s["url"]})
    for f in vc["firms"]:
        for c in f["companies"]:
            if _same(q, c["name"]):
                rows.append({"holder": f["firm"], "kind": "VC", "how": "Firm's portfolio page",
                             "detail": c["status"] or "In portfolio", "value": None,
                             "confidence": "Holding listed by the firm; amount not published", "url": f["url"]})
    return {"query": q, "holders": rows}


@route("stakes/ipo-watch", "Newest IPO filings (S-1/F-1) matched to big companies' and VC firms' reported stakes")
def ipo_watch(count="80"):
    from sources import sec_edgar
    priv = _load(PRIVATE, {"stakes": []})
    vc = _load(VC_FILE, {"firms": []})
    filings, errors = [], []
    for form in ("S-1", "F-1"):
        try:
            rows, _ = sec_edgar.current_feed(form, int(count))
            filings += [r for r in rows if r["form"] == form]
        except Exception as exc:
            errors.append(f"{form}: {exc}")
    out = []
    for f in filings:
        name = re.sub(r"\s*\(\d{10}\)|\s*\((Filer|Subject)\)", "", f.get("company") or f.get("title") or "").strip()
        backers = [s["investor"] + (f" ({s['stake']})" if not s["stake"].startswith("Not") else "")
                   for s in priv["stakes"] if _same(name, s["company"])]
        backers += [fv["firm"] for fv in vc["firms"] for c in fv["companies"] if _same(name, c["name"])]
        out.append(dict(f, company_clean=name, backers=list(dict.fromkeys(backers))))
    out.sort(key=lambda r: r.get("updated") or "", reverse=True)
    out.sort(key=lambda r: not r["backers"])  # stable: backed filings first, newest first within each group
    return {"filings": out, "matched": sum(1 for r in out if r["backers"]), "errors": errors,
            "note": "An S-1/F-1 is the first public IPO filing. A backer listed here holds a stake through a reported deal or the firm's own portfolio page."}

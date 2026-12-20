"""Who a company buys from and sells to, read from its own SEC filings.

Free method, no AI: take the newest 10-K (or 20-F) and recent 8-Ks about material agreements (item 1.01), find every
other company they name (matched against the SEC's list of listed companies plus a short list of big foreign and
private firms), and sort each one by the words around it: supplier, customer, partner, competitor or lender.
Each link keeps the sentences it came from so you can check it.
"""
import html
import json
import re
import time
from collections import defaultdict

import config
from core.http import get_text
from core.registry import route
from sources.sec_edgar import _tickers, recent_filings, resolve, submissions

SUFFIX = re.compile(r"(?i)[\s,]+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|lp|l\.p|n\.v|s\.a|ag|se|"
                    r"holdings?|group|the|nv|sa|/[a-z]{2}/|class [a-z]|common stock|ordinary shares|adr|ads)\.?$")
# names that are also ordinary words in filings: too risky to match
STOP = set("""target gap match block snap box cars five ball crown delta dollar discovery unity pinnacle element atlas
global united american national first general international energy capital trust bank financial health life data digital
power solar water gold silver pacific atlantic southern western eastern northern central federal security equity realty
fund income growth value select premier liberty freedom pioneer summit alliance frontier vision insight focus core smart
clear bright vital nature planet sun star ally rocket shift progress compass graham sequoia fortune genesis evolution
service services systems technologies technology solutions industries partners resources products brands networks
communications therapeutics pharmaceuticals biosciences sciences medical energy holdings investors company corporation
nasdaq new york stock exchange securities exchange commission sec internal revenue service u.s america amerco
legacy heritage harmony aspen phoenix eagle falcon titan apex vertex zenith orbit spire matrix quantum fusion catalyst
paramount premier essential universal standard advanced applied integrated innovative strategic dynamic precision
""".split())
STOP |= {"new york", "united states", "american express card", "the company", "s&p", "dow jones"}

EXTRA = {  # well-known firms that are not on the SEC list (foreign or private)
    "foxconn": "Foxconn (Hon Hai)", "hon hai": "Foxconn (Hon Hai)", "samsung": "Samsung", "samsung electronics": "Samsung",
    "sk hynix": "SK hynix", "huawei": "Huawei", "bosch": "Bosch", "siemens": "Siemens", "lg energy solution": "LG Energy Solution",
    "lg electronics": "LG Electronics", "panasonic": "Panasonic", "catl": "CATL", "contemporary amperex": "CATL", "byd": "BYD",
    "tencent": "Tencent", "spacex": "SpaceX", "openai": "OpenAI", "anthropic": "Anthropic", "xai": "xAI", "bytedance": "ByteDance",
    "tiktok": "ByteDance", "airbus": "Airbus", "volkswagen": "Volkswagen", "bmw": "BMW", "mercedes-benz": "Mercedes-Benz",
    "stellantis": "Stellantis", "nissan": "Nissan", "hyundai": "Hyundai", "kia": "Kia", "mitsubishi": "Mitsubishi",
    "hitachi": "Hitachi", "toshiba": "Toshiba", "kioxia": "Kioxia", "pegatron": "Pegatron", "quanta computer": "Quanta Computer",
    "wistron": "Wistron", "luxshare": "Luxshare", "mediatek": "MediaTek", "smic": "SMIC", "rapidus": "Rapidus",
    "ericsson": "Ericsson", "nokia": "Nokia", "vodafone": "Vodafone", "deutsche telekom": "Deutsche Telekom", "rakuten": "Rakuten",
    "saudi aramco": "Saudi Aramco", "aramco": "Saudi Aramco", "glencore": "Glencore", "reliance industries": "Reliance Industries",
    "tata": "Tata", "infosys": "Infosys", "wipro": "Wipro", "nestle": "Nestle", "unilever": "Unilever", "roche": "Roche",
    "bayer": "Bayer", "lonza": "Lonza", "wuxi": "WuXi", "samsung biologics": "Samsung Biologics", "ikea": "IKEA",
    "mckinsey": "McKinsey", "medicare": "Medicare (US government)", "medicaid": "Medicaid (US government)",
    "department of defense": "US Dept. of Defense", "u.s. army": "US Army", "u.s. navy": "US Navy", "u.s. air force": "US Air Force",
    "nasa": "NASA", "space force": "US Space Force", "darpa": "DARPA", "fcc": "FCC",
}

ALIASES = {  # short or popular names -> ticker
    "ibm": "IBM", "amd": "AMD", "hp": "HPQ", "hpe": "HPE", "at&t": "T", "3m": "MMM", "tsmc": "TSM", "aws": "AMZN",
    "amazon web services": "AMZN", "amazon": "AMZN", "google": "GOOGL", "google cloud": "GOOGL", "alphabet": "GOOGL",
    "youtube": "GOOGL", "meta": "META", "facebook": "META", "microsoft": "MSFT", "azure": "MSFT", "microsoft azure": "MSFT",
    "nvidia": "NVDA", "intel": "INTC", "qualcomm": "QCOM", "broadcom": "AVGO", "boeing": "BA", "lockheed martin": "LMT",
    "lockheed": "LMT", "raytheon": "RTX", "northrop grumman": "NOC", "general dynamics": "GD", "verizon": "VZ",
    "t-mobile": "TMUS", "walmart": "WMT", "costco": "COST", "apple": "AAPL", "tesla": "TSLA", "oracle": "ORCL",
    "salesforce": "CRM", "cisco": "CSCO", "dell": "DELL", "micron": "MU", "applied materials": "AMAT", "asml": "ASML",
    "texas instruments": "TXN", "analog devices": "ADI", "marvell": "MRVL", "supermicro": "SMCI", "super micro": "SMCI",
    "coreweave": "CRWV", "palantir": "PLTR", "netflix": "NFLX", "disney": "DIS", "comcast": "CMCSA", "starbucks": "SBUX",
    "mcdonald's": "MCD", "pepsico": "PEP", "coca-cola": "KO", "procter & gamble": "PG", "johnson & johnson": "JNJ",
    "pfizer": "PFE", "eli lilly": "LLY", "lilly": "LLY", "novo nordisk": "NVO", "merck": "MRK", "abbvie": "ABBV",
    "unitedhealth": "UNH", "cvs": "CVS", "home depot": "HD", "lowe's": "LOW", "target corporation": "TGT", "fedex": "FDX",
    "ups": "UPS", "visa": "V", "mastercard": "MA", "paypal": "PYPL", "jpmorgan": "JPM", "goldman sachs": "GS",
    "morgan stanley": "MS", "bank of america": "BAC", "wells fargo": "WFC", "citigroup": "C", "citibank": "C",
    "exxon": "XOM", "exxonmobil": "XOM", "chevron": "CVX", "general electric": "GE", "ge aerospace": "GE",
    "honeywell": "HON", "caterpillar": "CAT", "deere": "DE", "john deere": "DE", "ford": "F", "general motors": "GM",
    "gm": "GM", "toyota": "TM", "honda": "HMC", "sony": "SONY", "uber": "UBER", "airbnb": "ABNB", "shopify": "SHOP",
    "snowflake": "SNOW", "servicenow": "NOW", "adobe": "ADBE", "intuit": "INTU", "vodafone group": "VOD",
    "rocket lab": "RKLB", "ast spacemobile": "ASTS", "iridium": "IRDM", "globalstar": "GSAT", "echostar": "SATS",
    "viasat": "VSAT", "american tower": "AMT", "alibaba": "BABA", "baidu": "BIDU", "jd.com": "JD", "arm": "ARM",
}

KEYS = {
    "supplier": r"supplier|suppliers|supply|supplies|supplied|vendor|vendors|manufactur(e|es|ed|er|ers|ing) (for|of) (us|our)|"
                r"contract manufactur|foundr(y|ies)|sourc(e|ed|es) from|purchas(e|es|ed) (from|of)|we (buy|purchase|procure)|"
                r"procure|components? from|depend(s|ent)? (on|upon)|rely on|relies on|single.source|sole.source|licensed? from|"
                r"provides? us|provided us|cloud (provider|services)|hosting",
    "customer": r"customer|customers|client|clients|sold to|sales to|sell to|selling to|revenue from|revenues from|"
                r"accounted for|% of (our )?(total |net )?(revenue|sales)|distributor|distributors|reseller|resellers|buyer|"
                r"purchaser|end.users?|offtake|orders? from|award(ed)? (us|to us)|contract (with|from)|backlog",
    "partner": r"partner|partners|partnership|collaborat|joint venture|alliance|strategic (agreement|relationship)|"
               r"co.develop|license agreement|licens(e|ed|ing) to|agreement with|memorandum of understanding|teaming|"
               r"integrat(e|ed|ion) with|investment (in|by|from)|invested|equity stake|definitive agreement",
    "competitor": r"compet(e|es|ing|itor|itors|ition|itive)|rival",
    "lender": r"credit (agreement|facility)|lender|lenders|administrative agent|underwriter|underwriters|trustee|indenture|"
              r"loan|bookrunner|placement agent|auditor|registered public accounting|transfer agent|custodian|bank, n\.a",
}
KEY_RE = {k: re.compile(v, re.I) for k, v in KEYS.items()}
LABELS = {"supplier": "Suppliers", "customer": "Customers", "partner": "Partners", "competitor": "Competitors",
          "lender": "Banks, lenders and advisers", "mentioned": "Also mentioned"}

_names_cache = {}


def _clean(name):
    n = html.unescape(name).strip()
    for _ in range(3):
        n2 = SUFFIX.sub("", n).strip(" ,.")
        if n2 == n:
            break
        n = n2
    return re.sub(r"\s+", " ", n)


def _names():
    """lower-case cleaned name -> {ticker, name}; plus the longest name length in words."""
    if _names_cache.get("t", 0) > time.time() - 86400:
        return _names_cache["map"], _names_cache["maxw"]
    m = {}
    for row in _tickers():
        c = _clean(row["title"]).lower()
        if not c or c in STOP or len(c) < 3:
            continue
        words = c.split()
        if len(words) == 1 and (len(c) < 4 or c in STOP):
            continue
        if c not in m:  # first listing (main share class) wins
            m[c] = {"ticker": row["ticker"], "name": row["title"]}
    by_ticker = {r["ticker"]: r["title"] for r in _tickers()}
    for k, tk in ALIASES.items():
        if tk in by_ticker:
            m[k] = {"ticker": tk, "name": by_ticker[tk]}
    for k, v in EXTRA.items():
        m.setdefault(k, {"ticker": "", "name": v})
    maxw = max(len(k.split()) for k in m)
    _names_cache.update(t=time.time(), map=m, maxw=min(maxw, 6))
    return m, _names_cache["maxw"]


def _plain(src):
    s = re.sub(r"(?is)<(script|style|head|ix:header).*?</\1>", " ", src)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|td)>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", s)


SENT = re.compile(r"(?<=[.;!?])\s+(?=[A-Z(\"])|\n+")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9&'.\-]*")


def _classify(sentence):
    hits = {k: len(r.findall(sentence)) for k, r in KEY_RE.items()}
    best = max(hits, key=hits.get)
    return best if hits[best] else "mentioned"


def find_links(text, self_names, source):
    names, maxw = _names()
    found = defaultdict(lambda: {"counts": defaultdict(int), "evidence": []})
    for sent in SENT.split(text):
        if len(sent) < 25 or len(sent) > 1500:
            continue
        toks = [(m.group(0).rstrip(".,'"), m.start()) for m in TOKEN.finditer(sent)]
        i, seen = 0, set()
        while i < len(toks):
            hit = None
            if toks[i][0][:1].isupper() or toks[i][0][:1].isdigit():
                for w in range(min(maxw, len(toks) - i), 0, -1):
                    phrase = " ".join(t for t, _ in toks[i:i + w])
                    key = _clean(phrase).lower()
                    if key in names and not (w == 1 and toks[i][0].isupper() and len(toks[i][0]) <= 4
                                             and key not in EXTRA and key not in ALIASES):
                        hit = (key, w)
                        break
            if hit:
                key, w = hit
                info = names[key]
                ident = info["ticker"] or info["name"]
                if ident not in self_names and ident not in seen:
                    seen.add(ident)
                    kind = _classify(sent)
                    f = found[ident]
                    f.update(ticker=info["ticker"], name=info["name"])
                    f["counts"][kind] += 1
                    if len(f["evidence"]) < 4:
                        f["evidence"].append({"text": sent.strip()[:400], "kind": kind, "source": source})
                i += w
            else:
                i += 1
    return found


def _docs(cik, max_8k=8):
    sub, _ = submissions(cik)
    annual = recent_filings(sub, forms=("10-K", "20-F", "40-F", "10-K/A"), limit=1)
    agreements = [f for f in recent_filings(sub, forms=("8-K",), limit=80) if "1.01" in (f.get("items") or "")][:max_8k]
    return sub, annual, agreements


def build(ticker):
    who = resolve(ticker)
    sub, annual, agreements = _docs(who["cik"])
    self_names = {who["ticker"], who["name"]} | set(sub.get("tickers") or [])
    total = defaultdict(lambda: {"counts": defaultdict(int), "evidence": []})
    sources = []
    for f in annual + agreements:
        try:
            src, _ = get_text(f["url"], ttl="forever")
        except Exception:
            continue
        label = f"{f['form']} filed {f['filed']}"
        sources.append({"label": label, "url": f["url"]})
        for ident, v in find_links(_plain(src), self_names, label).items():
            t = total[ident]
            t.update(ticker=v["ticker"], name=v["name"])
            for k, n in v["counts"].items():
                # material-agreement 8-Ks name counterparties: count them double
                t["counts"][k] += n * (2 if f["form"] == "8-K" else 1)
            t["evidence"] += v["evidence"][: max(0, 4 - len(t["evidence"]))]
    links = []
    for ident, v in total.items():
        c = dict(v["counts"])
        named = {k: n for k, n in c.items() if k != "mentioned"}
        kind = max(named, key=named.get) if named else "mentioned"
        links.append({"ticker": v["ticker"], "name": v["name"], "kind": kind, "mentions": sum(c.values()),
                      "counts": c, "evidence": v["evidence"]})
    links.sort(key=lambda r: (-r["mentions"], r["name"]))
    groups = {k: [l for l in links if l["kind"] == k][:40] for k in LABELS}
    return {"ticker": who["ticker"], "name": who["name"], "industry": sub.get("sicDescription", ""),
            "groups": groups, "labels": LABELS, "sources": sources,
            "note": "Read from the company's newest annual report and its recent 8-Ks about material agreements. "
                    "Each company named in them is sorted by the words around it, so check the quoted sentences: "
                    "a name can be sorted wrongly, and suppliers or customers that the filings don't name are missing."}


_memo = {}


@route("supply/chain", "A company's suppliers, customers, partners and competitors, as named in its own SEC filings")
def supply_chain(ticker):
    t = ticker.upper().strip()
    hit = _memo.get(t)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    out = build(t)
    _memo[t] = (time.time(), out)
    return out


@route("supply/momentum", "1-month and 3-month price change for several tickers (comma separated)")
def momentum(tickers):
    from datetime import date, timedelta
    from sources import prices
    out = {}
    for t in [x.strip().upper() for x in tickers.split(",") if x.strip()][:40]:
        try:
            rows = prices.history(t)["rows"]
            last = rows[-1]["c"]
            def ago(days):
                p = prices.close_on(rows, (date.today() - timedelta(days=days)).isoformat())
                return (last / p - 1) * 100 if p else None
            out[t] = {"m1": ago(30), "m3": ago(91), "price": last}
        except Exception as exc:
            out[t] = {"error": str(exc)[:120]}
    return out

"""Politicians: a browsable list of everyone with reported stock trades, and one portfolio page per person.

Built from the nightly data file (data/politicians.json): House periodic transaction reports, plus the President's
and Vice President's OGE Form 278-T reports when the nightly job could read them. Holdings are estimated from the
trades themselves (amounts are legal ranges, so values are ranges too); annual holdings reports aren't read yet.
"""
import re
import time
from datetime import date, timedelta

from core.registry import route
from sources import smartmoney

_memo = {"at": 0, "built": None, "people": None}


def slug(name):
    n = re.sub(r"^(hon\.?|honorable|mr\.?|mrs\.?|ms\.?|dr\.?)\s+", "", name.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")


def display(name):
    return re.sub(r"^(hon\.?|honorable)\s+", "", name.strip(), flags=re.I)


def _people():
    pre = smartmoney._prebuilt_politicians() or {}
    if _memo["people"] is not None and _memo["built"] == pre.get("built") and time.time() - _memo["at"] < 600:
        return _memo["people"]
    filings = pre.get("filings") or smartmoney.recent_trades(60)
    people = {}
    for f in filings:
        s = slug(f["member"])
        p = people.setdefault(s, {"slug": s, "name": display(f["member"]), "chamber": f.get("chamber", "House"),
                                  "district": f.get("district", ""), "role": f.get("role", ""), "filings": [], "trades": []})
        p["filings"].append({k: f.get(k) for k in ("filed", "url", "readable", "doc")})
        for t in f["trades"]:
            lo, hi = smartmoney._range(t.get("amount"))
            p["trades"].append(dict(t, filed=f["filed"], url=f["url"], low=lo, high=hi))
    for p in people.values():
        p["trades"].sort(key=lambda t: t.get("traded") or t["filed"], reverse=True)
        p["filings"].sort(key=lambda x: x["filed"], reverse=True)
    _memo.update(at=time.time(), built=pre.get("built"), people=people)
    return people


def _mid(t):
    lo, hi = t.get("low"), t.get("high")
    if lo is None:
        return 0
    return (lo + (hi or lo)) / 2


def _summary(p):
    tr = p["trades"]
    since = (date.today() - timedelta(days=183)).isoformat()
    recent = [t for t in tr if (t.get("traded") or t["filed"]) >= since]
    tickers = {}
    for t in tr:
        if t.get("ticker"):
            tickers[t["ticker"]] = tickers.get(t["ticker"], 0) + 1
    return {"slug": p["slug"], "name": p["name"], "chamber": p["chamber"], "district": p["district"], "role": p["role"],
            "trades": len(tr), "reports": len(p["filings"]), "last_trade": tr[0].get("traded") or tr[0]["filed"] if tr else None,
            "last_filed": p["filings"][0]["filed"] if p["filings"] else None,
            "buys": sum(1 for t in tr if t["type"] == "Buy"), "sells": sum(1 for t in tr if t["type"].startswith("Sell")),
            "volume_low": sum(t.get("low") or 0 for t in tr), "volume_high": sum(t.get("high") or t.get("low") or 0 for t in tr),
            "recent_trades": len(recent), "top": [k for k, _ in sorted(tickers.items(), key=lambda kv: -kv[1])[:5]]}


@route("politicians/list", "Everyone with reported stock trades (House, President, Vice President), most active first; q searches names")
def politicians_list(q="", chamber="", sort="recent"):
    people = [_summary(p) for p in _people().values()]
    if q:
        words = q.lower().split()
        people = [p for p in people if all(w in (p["name"] + " " + p["district"] + " " + p["role"]).lower() for w in words)
                  or q.upper() in p["top"]]
    if chamber:
        people = [p for p in people if p["chamber"].lower() == chamber.lower()]
    key = {"trades": lambda p: -p["trades"], "volume": lambda p: -p["volume_high"], "name": lambda p: p["name"]}.get(
        sort, lambda p: "" if not p["last_trade"] else "".join(chr(255 - ord(c)) for c in p["last_trade"]))
    people.sort(key=key)
    pre = smartmoney._prebuilt_politicians() or {}
    return {"people": people, "count": len(people), "built": pre.get("built"),
            "covers": pre.get("covers") or "House trade reports from this year and last",
            "senate": "https://efdsearch.senate.gov/search/"}


@route("politicians/profile", "One politician's estimated portfolio (from their reported trades), all trades and monthly activity")
def politician_profile(slug_id):
    people = _people()
    p = people.get(slug(slug_id)) or people.get(slug_id)
    if not p:
        raise ValueError(f"No reported trades found for {slug_id}")
    from sources import prices
    book = {}
    for t in sorted(p["trades"], key=lambda t: t.get("traded") or t["filed"]):
        if t["type"] == "Trade":  # direction unreadable in a scanned report: listed under Trades, left out of holdings
            continue
        b = book.setdefault(t.get("ticker") or t.get("asset") or "?", {"ticker": t.get("ticker") or "", "asset": t.get("asset", ""), "bought_low": 0, "bought_high": 0, "sold_low": 0, "sold_high": 0,
                                          "buys": 0, "sells": 0, "first": t.get("traded"), "last": None, "last_type": "",
                                          "asset_type": t.get("asset_type", "")})
        lo, hi = t.get("low") or 0, t.get("high") or t.get("low") or 0
        if t["type"] == "Buy":
            b["bought_low"] += lo
            b["bought_high"] += hi
            b["buys"] += 1
        elif t["type"].startswith("Sell"):
            b["sold_low"] += lo
            b["sold_high"] += hi
            b["sells"] += 1
            if t["type"] == "Sell":  # a full sale closes the position
                b["closed"] = True
        b["last"], b["last_type"] = t.get("traded") or t["filed"], t["type"]
        if t["type"] == "Buy":
            b["closed"] = False
    holdings, sold = [], []
    for b in book.values():
        b["net_mid"] = (b["bought_low"] + b["bought_high"]) / 2 - (b["sold_low"] + b["sold_high"]) / 2
        (sold if b.get("closed") or b["net_mid"] <= 0 else holdings).append(b)
    total = sum(b["net_mid"] for b in holdings) or 1
    for b in holdings:
        b["weight"] = b["net_mid"] / total * 100
    holdings.sort(key=lambda b: -b["net_mid"])
    sold.sort(key=lambda b: b["last"] or "", reverse=True)
    # price move since the first buy, for the top holdings
    for b in holdings[:40]:
        if not b["ticker"]:
            b["price"] = b["since_first"] = None
            continue
        try:
            rows = prices.history(b["ticker"])["rows"]
            p0 = prices.close_on(rows, b["first"]) if b["first"] else None
            b["price"] = rows[-1]["c"]
            b["since_first"] = (rows[-1]["c"] / p0 - 1) * 100 if p0 else None
        except Exception:
            b["price"] = b["since_first"] = None
    months = {}
    for t in p["trades"]:
        m = (t.get("traded") or t["filed"])[:7]
        e = months.setdefault(m, {"month": m, "buy": 0, "sell": 0})
        if t["type"] == "Buy":
            e["buy"] += _mid(t)
        elif t["type"].startswith("Sell"):
            e["sell"] += _mid(t)
    return {"person": _summary(p), "holdings": holdings, "sold": sold[:60], "trades": p["trades"],
            "months": sorted(months.values(), key=lambda m: m["month"]), "filings": p["filings"],
            "note": "Estimated from reported trades only: buys minus sells, using the middle of each legal amount range. "
                    "Holdings bought before these reports, gifts and spouse accounts not reported as trades aren't included."}

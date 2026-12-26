"""Company news, analyst views and the economic calendar.

News: Yahoo Finance and Google News RSS feeds (free, no key); Finnhub company news when FINNHUB_API_KEY is set.
Analysts: price targets, ratings and forward EPS from Financial Modeling Prep (FMP_API_KEY) and Finnhub's
recommendation trends (FINNHUB_API_KEY). Both have free tiers; without a key the page says how to switch it on.
Economic calendar: FOMC meetings from the Federal Reserve's own calendar page, BLS release dates (CPI, jobs, PPI,
JOLTS) from the BLS calendar file, and every major US release (GDP, PCE, retail sales...) from FRED when FRED_API_KEY is set.
"""
import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import config
import threading
import time

from core.http import forget, get_json, get_text
from core.registry import route

# ---------------------------------------------------------------- news


def _clean(text):
    return html.unescape(re.sub(r"<[^>]+>", " ", text or "")).strip()


def _rss(url, params, default_source):
    text, _ = get_text(url, ttl="live", params=params)
    root = ET.fromstring(text.encode("utf-8"))
    out = []
    for item in root.iter("item"):
        title = _clean(item.findtext("title"))
        if not title:
            continue
        when = item.findtext("pubDate") or ""
        try:
            when = parsedate_to_datetime(when).astimezone(timezone.utc).isoformat()
        except (TypeError, ValueError):
            when = ""
        src = item.find("source")
        source = (src.text if src is not None and src.text else default_source).strip()
        if source and title.endswith(" - " + source):  # Google News puts the source on the end of the title
            title = title[: -len(source) - 3]
        out.append({"title": title, "url": (item.findtext("link") or "").strip(), "source": source,
                    "date": when, "summary": _clean(item.findtext("description"))[:300]})
    return out


@route("stock/news", "Latest news headlines for a company (Yahoo Finance and Google News feeds; Finnhub with a key)")
def stock_news(ticker, limit="40"):
    t = ticker.upper().strip()
    items, errors, used = [], [], []
    feeds = [
        ("Yahoo Finance", "https://feeds.finance.yahoo.com/rss/2.0/headline", {"s": t, "region": "US", "lang": "en-US"}),
        ("Google News", "https://news.google.com/rss/search", {"q": f"{t} stock", "hl": "en-US", "gl": "US", "ceid": "US:en"}),
    ]
    for name, url, params in feeds:
        try:
            got = _rss(url, params, name)
            items += got
            used.append(name)
        except Exception as exc:  # one feed failing should not hide the other
            errors.append(f"{name}: {str(exc)[:100]}")
    if config.FINNHUB_KEY:
        try:
            today = date.today()
            rows, _ = get_json("https://finnhub.io/api/v1/company-news", ttl="live",
                               params={"symbol": t, "from": (today - timedelta(days=14)).isoformat(),
                                       "to": today.isoformat(), "token": config.FINNHUB_KEY})
            for r in rows or []:
                items.append({"title": r.get("headline", ""), "url": r.get("url", ""), "source": r.get("source", "Finnhub"),
                              "date": datetime.fromtimestamp(r.get("datetime", 0), timezone.utc).isoformat() if r.get("datetime") else "",
                              "summary": (r.get("summary") or "")[:300]})
            used.append("Finnhub")
        except Exception as exc:
            errors.append(f"Finnhub: {str(exc)[:100]}")
    seen, unique = set(), []
    for it in sorted(items, key=lambda x: x["date"], reverse=True):
        key = re.sub(r"\W+", "", it["title"].lower())[:80]
        if key and key not in seen:
            seen.add(key)
            unique.append(it)
    ir = f"https://www.google.com/search?q={t}+investor+relations+earnings+call"
    return {"ticker": t, "items": unique[: int(limit)], "sources": used, "errors": errors,
            "transcripts_note": "Earnings call transcripts have no free source we may use. Companies post the webcast "
                                "and often a transcript on their investor-relations page.", "ir_search": ir}


# ---------------------------------------------------------------- analysts

FMP = "https://financialmodelingprep.com/stable/"


def _fmp(path, **params):
    try:
        data, _ = get_json(FMP + path, ttl="daily", params={**params, "apikey": config.FMP_KEY})
    except Exception as exc:
        if "402" in str(exc):
            raise ValueError("FMP's free plan doesn't include this stock (it only covers a short list of sample symbols)") from None
        raise
    if isinstance(data, dict) and (data.get("Error Message") or data.get("error")):
        raise ValueError((data.get("Error Message") or data.get("error"))[:140])
    return data


@route("stock/analyst", "Analyst price targets, ratings and forward EPS (needs a free FMP or Finnhub key)")
def stock_analyst(ticker):
    t = ticker.upper().strip()
    out = {"ticker": t, "keys": {"alphavantage": bool(config.ALPHAVANTAGE_KEY), "fmp": bool(config.FMP_KEY), "finnhub": bool(config.FINNHUB_KEY), "sentisense": bool(config.SENTISENSE_KEY)},
           "errors": [], "sources": []}
    if not (config.ALPHAVANTAGE_KEY or config.FMP_KEY or config.FINNHUB_KEY or config.SENTISENSE_KEY):
        out["setup"] = ("Analyst data needs a free key. The best free one is Alpha Vantage (ALPHAVANTAGE_API_KEY): price targets, "
                        "ratings, forward P/E and EPS estimates for any US stock. Finnhub (FINNHUB_API_KEY) adds the rating trend. "
                        "Add them in Vercel → Settings → Environment Variables and redeploy.")
        return out
    price = None
    try:
        from sources import prices
        price = prices.history(t)["rows"][-1]["c"]
    except Exception:
        pass
    out["price"] = price
    if config.ALPHAVANTAGE_KEY:
        _alphavantage(t, price, out)
    if config.FMP_KEY and not (out.get("target") and out.get("estimates")):
        try:
            pt = _fmp("price-target-consensus", symbol=t)
            pt = pt[0] if isinstance(pt, list) and pt else pt if isinstance(pt, dict) else None
            if pt and not out.get("target"):
                out["target"] = {k: pt.get(k) for k in ("targetHigh", "targetLow", "targetConsensus", "targetMedian")}
                if price and pt.get("targetConsensus"):
                    out["target"]["upside"] = (pt["targetConsensus"] / price - 1) * 100
        except Exception as exc:
            out["errors"].append(f"Price targets: {str(exc)[:120]}")
        try:
            g = _fmp("grades-consensus", symbol=t)
            g = g[0] if isinstance(g, list) and g else g if isinstance(g, dict) else None
            if g and not out.get("ratings"):
                out["ratings"] = {k: g.get(k) for k in ("strongBuy", "buy", "hold", "sell", "strongSell", "consensus")}
        except Exception as exc:
            out["errors"].append(f"Ratings: {str(exc)[:120]}")
        try:
            if out.get("estimates"):
                raise StopIteration
            est = _fmp("analyst-estimates", symbol=t, period="annual", limit=10) or []
            rows = sorted(({"date": e.get("date", ""), "eps": e.get("epsAvg"), "eps_low": e.get("epsLow"), "eps_high": e.get("epsHigh"),
                            "revenue": e.get("revenueAvg"), "analysts": e.get("numAnalystsEps")} for e in est if isinstance(e, dict)),
                          key=lambda r: r["date"])
            out["estimates"] = rows
            future = [r for r in rows if r["date"] >= date.today().isoformat() and r["eps"]]
            if future:
                nxt = future[0]
                out["forward_eps"] = nxt["eps"]
                out["forward_year"] = nxt["date"][:4]
                if price and nxt["eps"] > 0:
                    out["forward_pe"] = price / nxt["eps"]
        except StopIteration:
            pass
        except Exception as exc:
            out["errors"].append(f"Estimates: {str(exc)[:120]}")
    if config.SENTISENSE_KEY and not out.get("target"):
        _sentisense(t, price, out)
    if config.FINNHUB_KEY:
        try:
            rec, _ = get_json("https://finnhub.io/api/v1/stock/recommendation", ttl="daily",
                              params={"symbol": t, "token": config.FINNHUB_KEY})
            out["trend"] = [{k: r.get(k) for k in ("period", "strongBuy", "buy", "hold", "sell", "strongSell")} for r in (rec or [])][:12]
            if "ratings" not in out and out["trend"]:
                r = out["trend"][0]
                out["ratings"] = {**{k: r[k] for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}, "consensus": None}
        except Exception as exc:
            out["errors"].append(f"Recommendation trend: {str(exc)[:120]}")
    fmp_free = [e for e in out["errors"] if "free plan doesn't include" in e]
    if len(fmp_free) > 1:
        out["errors"] = [e for e in out["errors"] if e not in fmp_free] + ["FMP: " + fmp_free[0].split(": ", 1)[1]]
    r = out.get("ratings")
    if r and not r.get("consensus"):
        score = _rating_score(r)
        r["consensus"] = None if score is None else ("Strong Buy" if score >= 4.5 else "Buy" if score >= 3.5 else
                                                     "Hold" if score >= 2.5 else "Sell" if score >= 1.5 else "Strong Sell")
    if r:
        r["score"] = _rating_score(r)
    return out


def _sentisense(t, price, out):
    """SentiSense free key: average, low and high price target. Every call counts toward 1,000 a month, misses included.
    Its terms ask for the disclaimer the page shows, and don't clearly allow longer caching, so answers are kept 10 minutes."""
    try:
        data, _ = get_json(f"https://app.sentisense.ai/api/v1/analyst/{quote(t, safe='')}/consensus", ttl="live",
                           headers={"X-SentiSense-API-Key": config.SENTISENSE_KEY})
        d = (data or {}).get("data") or {}
        mean = _num(d.get("targetMean"))
        if mean:
            out["target"] = {"targetConsensus": mean, "targetLow": _num(d.get("targetLow")), "targetHigh": _num(d.get("targetHigh")),
                             "targetMedian": _num(d.get("targetMedian")), "upside": (mean / price - 1) * 100 if price else None,
                             "analysts": int(_num(d.get("numberOfAnalysts")) or 0) or None, "as_of": (d.get("updatedAt") or "")[:10]}
            out["sources"].append("SentiSense")
    except Exception as exc:
        msg = str(exc)
        if "404" in msg:
            return  # no analyst record for this stock: the page says so
        out["errors"].append("Price targets (SentiSense): " + ("the key was refused, check SENTISENSE_API_KEY" if "401" in msg or "403" in msg else
                                                               "the free monthly limit is used up" if "429" in msg else msg[:120]))
        out["target_failed"] = True


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


_AV_LOCK = threading.Lock()
_AV_LAST = [0.0]


def _alphavantage(t, price, out):
    """Alpha Vantage free key: company OVERVIEW (target, rating counts, forward P/E) and EARNINGS_ESTIMATES."""
    def call(fn):
        params = {"function": fn, "symbol": t, "apikey": config.ALPHAVANTAGE_KEY}
        url = "https://www.alphavantage.co/query"
        with _AV_LOCK:  # the free plan allows one request a second
            wait = 1.2 - (time.time() - _AV_LAST[0])
            if wait > 0:
                time.sleep(wait)
            data, _ = get_json(url, ttl="daily", params=params)
            _AV_LAST[0] = time.time()
        msg = isinstance(data, dict) and (data.get("Information") or data.get("Note") or data.get("Error Message"))
        if msg:
            forget(url, params)  # don't keep a limit message for 6 hours
            msg = re.sub(r"https?://\S+", "", msg)
            raise ValueError(("premium-only on Alpha Vantage" if "premium" in msg.lower() else
                              "daily free limit reached (25 a day), try again tomorrow" if "per day" in msg.lower() or "rate limit" in msg.lower() else msg)[:140])
        return data
    try:
        ov = call("OVERVIEW")
        tp = _num(ov.get("AnalystTargetPrice"))
        if tp:
            out["target"] = {"targetConsensus": tp, "targetHigh": None, "targetLow": None, "targetMedian": None,
                             "upside": (tp / price - 1) * 100 if price else None}
        counts = {k: int(_num(ov.get("AnalystRating" + k[0].upper() + k[1:])) or 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}
        if sum(counts.values()):
            out["ratings"] = {**counts, "consensus": None}
        fpe = _num(ov.get("ForwardPE"))
        if fpe and fpe > 0:
            out["forward_pe"] = fpe
            if price:
                out["forward_eps"] = price / fpe
        out["sources"].append("Alpha Vantage")
    except Exception as exc:
        if "premium" not in str(exc):  # OVERVIEW became premium-only in late 2026; estimates are still free
            out["errors"].append(f"Alpha Vantage overview: {str(exc)[:120]}")
    try:
        est = call("EARNINGS_ESTIMATES").get("estimates") or []
        rows = []
        for e in est:
            if "year" not in (e.get("horizon") or "").lower():
                continue
            rows.append({"date": e.get("date", ""), "eps": _num(e.get("eps_estimate_average")), "eps_low": _num(e.get("eps_estimate_low")),
                         "eps_high": _num(e.get("eps_estimate_high")), "revenue": _num(e.get("revenue_estimate_average")),
                         "analysts": int(_num(e.get("eps_estimate_analyst_count")) or 0) or None,
                         "eps_30d": _num(e.get("eps_estimate_average_30_days_ago")), "eps_90d": _num(e.get("eps_estimate_average_90_days_ago"))})
        rows.sort(key=lambda r: r["date"])
        if rows:
            out["estimates"] = rows
            out["sources"].append("Alpha Vantage") if "Alpha Vantage" not in out["sources"] else None
            # "forward" = the first fiscal year that still has more than 3 months to run (so in December it's next year)
            future = [r for r in rows if r["date"] > (date.today() + timedelta(days=90)).isoformat() and r["eps"]]
            if future:
                out["forward_eps"] = future[0]["eps"]
                out["forward_year"] = future[0]["date"][:4]
                if price and future[0]["eps"] > 0:
                    out["forward_pe"] = price / future[0]["eps"]
    except Exception as exc:
        out["errors"].append(f"Alpha Vantage estimates: {str(exc)[:120]}")


def _rating_score(r):
    w = {"strongBuy": 5, "buy": 4, "hold": 3, "sell": 2, "strongSell": 1}
    n = sum((r.get(k) or 0) for k in w)
    return round(sum((r.get(k) or 0) * v for k, v in w.items()) / n, 2) if n else None


# ---------------------------------------------------------------- economic calendar

MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                       "September", "October", "November", "December"], 1)}
MAJOR = [  # (pattern in the release name, label, importance 1-3)
    (r"^Consumer Price Index", "CPI inflation", 3), (r"^Employment Situation", "Jobs report (payrolls, unemployment)", 3),
    (r"^Gross Domestic Product", "GDP", 3), (r"^Personal Income and Outlays", "PCE inflation & spending", 3),
    (r"^Producer Price Index", "PPI (producer prices)", 2), (r"^Advance Monthly Sales for Retail", "Retail sales", 2),
    (r"^Job Openings and Labor Turnover", "JOLTS job openings", 2), (r"^Unemployment Insurance Weekly Claims", "Jobless claims", 1),
    (r"^Surveys of Consumers", "Consumer sentiment (UMich)", 1), (r"^G\.17 Industrial Production", "Industrial production", 1),
    (r"^New Residential Construction", "Housing starts", 1), (r"^Employment Cost Index", "Employment cost index", 2),
    (r"^ISM", "ISM manufacturing", 2), (r"^Real Earnings", "Real earnings", 1),
]


def _major(name):
    for pat, label, imp in MAJOR:
        if re.search(pat, name, re.I):
            return label, imp
    return None, 0


def _fomc():
    text, _ = get_text("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", ttl="slow")
    out = []
    # The page has one panel per year: "<a ...>2027 FOMC Meetings</a>" then month/date pairs.
    parts = re.split(r"(\d{4}) FOMC Meetings", text)
    for i in range(1, len(parts) - 1, 2):
        year, body = int(parts[i]), parts[i + 1]
        for mon, days in re.findall(r'fomc-meeting__month[^>]*>\s*(?:<strong>)?\s*([A-Za-z/]+)\s*(?:</strong>)?.*?'
                                    r'fomc-meeting__date[^>]*>\s*([0-9\-–*]+[^<]*)<', body, re.S):
            last_mon = mon.split("/")[-1]
            m = next((v for k, v in MONTHS.items() if k.lower().startswith(last_mon.lower()[:3])), None)
            nums = re.findall(r"\d+", days)
            if not m or not nums:
                continue
            try:
                d = date(year, m, int(nums[-1]))
            except ValueError:
                continue
            out.append({"date": d.isoformat(), "event": "FOMC rate decision" + (" + projections" if "*" in days else ""),
                        "source": "Federal Reserve", "importance": 3, "note": f"Meeting {mon} {days.strip()}"})
    seen = set()
    return [e for e in out if not (e["date"] in seen or seen.add(e["date"]))]


def _bls():
    text, _ = get_text("https://www.bls.gov/schedule/news_release/bls.ics", ttl="slow")
    out = []
    for ev in text.split("BEGIN:VEVENT")[1:]:
        summ = re.search(r"\nSUMMARY[^:]*:(.*)", ev)
        start = re.search(r"\nDTSTART[^:]*:(\d{8})(?:T(\d{4}))?", ev)
        if not summ or not start:
            continue
        name = summ.group(1).strip().replace("\\,", ",")
        label, imp = _major(name)
        if not label:
            continue
        d = start.group(1)
        out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "event": label, "source": "BLS", "importance": imp,
                    "time": f"{start.group(2)[:2]}:{start.group(2)[2:]} ET" if start.group(2) else "", "note": name})
    return out


BLS_PAGES = [("cpi", "CPI inflation", 3), ("empsit", "Jobs report (payrolls, unemployment)", 3), ("ppi", "PPI (producer prices)", 2),
             ("jolts", "JOLTS job openings", 2), ("eci", "Employment cost index", 2)]
MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _bls_pages():
    """Each BLS release has a schedule page with a table of upcoming dates (it lists next year before the .ics does)."""
    out, errors = [], []
    for slug, label, imp in BLS_PAGES:
        try:
            text, _ = get_text(f"https://www.bls.gov/schedule/news_release/{slug}.htm", ttl="slow")
        except Exception as exc:
            errors.append(f"{slug}: {str(exc)[:60]}")
            continue
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S | re.I):
            cells = [_clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
            for c in cells:
                m = re.match(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),\s*(\d{4})$", c)
                if m and m.group(1).lower() in MON:
                    tm = next((re.match(r"(\d{1,2}):(\d{2})\s*([AP]M)", x, re.I) for x in cells if re.match(r"\d{1,2}:\d{2}\s*[AP]M", x, re.I)), None)
                    hhmm = ""
                    if tm:
                        hh = int(tm.group(1)) % 12 + (12 if tm.group(3).upper() == "PM" else 0)
                        hhmm = f"{hh:02d}:{tm.group(2)} ET"
                    try:
                        d = date(int(m.group(3)), MON[m.group(1).lower()], int(m.group(2)))
                    except ValueError:
                        continue
                    out.append({"date": d.isoformat(), "event": label, "source": "BLS", "importance": imp, "time": hhmm,
                                "note": f"{cells[0]} data" if cells and cells[0] != c else ""})
                    break
    if not out and errors:
        raise RuntimeError("; ".join(errors))
    return out


def _fred_releases(start, end):
    data, _ = get_json("https://api.stlouisfed.org/fred/releases/dates", ttl="daily", params={
        "api_key": config.FRED_KEY, "file_type": "json", "realtime_start": start, "realtime_end": end,
        "include_release_dates_with_no_data": "true", "limit": 1000, "sort_order": "asc"})
    out = []
    for r in data.get("release_dates", []):
        label, imp = _major(r.get("release_name", ""))
        if label:
            out.append({"date": r["date"], "event": label, "source": "FRED", "importance": imp, "note": r["release_name"]})
    return out


@route("calendar/economy", "Upcoming US economic events: Fed meetings, CPI, jobs, GDP and more")
def calendar_economy(days="60"):
    start = date.today()
    end = start + timedelta(days=int(days))
    events, errors, sources = [], [], []
    for name, fn in (("Federal Reserve", _fomc), ("BLS", _bls), ("BLS schedules", _bls_pages)):
        try:
            got = fn()
            events += got
            sources.append(name)
        except Exception as exc:
            errors.append(f"{name}: {str(exc)[:120]}")
    if config.FRED_KEY:
        try:
            events += _fred_releases(start.isoformat(), end.isoformat())
            sources.append("FRED")
        except Exception as exc:
            errors.append(f"FRED: {str(exc)[:120]}")
    best = {}
    for e in events:  # the same release can come from BLS and FRED; keep one, preferring the one with a time
        if not (start.isoformat() <= e["date"] <= end.isoformat()):
            continue
        k = (e["date"], e["event"])
        if k not in best or (e.get("time") and not best[k].get("time")) or (e.get("note") and not best[k].get("note")):
            best[k] = e
    rows = sorted(best.values(), key=lambda e: (e["date"], -e["importance"]))
    nxt = next((e for e in rows if e["event"].startswith("FOMC")), None)
    return {"from": start.isoformat(), "to": end.isoformat(), "events": rows, "sources": sources, "errors": errors,
            "next_fomc": nxt, "fred_key": bool(config.FRED_KEY),
            "hint": None if config.FRED_KEY else "Add a free FRED_API_KEY to also see GDP, PCE, retail sales and other releases."}

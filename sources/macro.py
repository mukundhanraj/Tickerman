"""Country economics: FRED (US, decades of history), World Bank (every country since 1960),
IMF World Economic Outlook (every country, with forecasts five years ahead). All free, no key.
"""
import csv
import io
import json
from datetime import date

import config
from core.http import get_json, get_text
from core.registry import route

COUNTRIES = json.loads((config.DATA_DIR / "countries.json").read_text(encoding="utf-8"))


# ---------- FRED ----------

def _fred_raw(series_id):
    if config.FRED_KEY:  # the official API (free key) is more reliable than the CSV download, which blocks some servers
        data, at = get_json("https://api.stlouisfed.org/fred/series/observations", ttl="daily",
                            params={"series_id": series_id, "api_key": config.FRED_KEY, "file_type": "json"})
        pts = []
        for o in data.get("observations", []):
            try:
                pts.append((o["date"], float(o["value"])))
            except (KeyError, ValueError):
                pass
        return pts, at
    text, at = get_text("https://fred.stlouisfed.org/graph/fredgraph.csv", ttl="daily", params={"id": series_id})
    reader = csv.reader(io.StringIO(text))
    next(reader, None)
    pts = []
    for row in reader:
        if len(row) >= 2 and row[1] not in (".", ""):
            try:
                pts.append((row[0], float(row[1])))
            except ValueError:
                pass
    return pts, at


def _per_year(points):
    """Observations per year, guessed from spacing (12 monthly, 4 quarterly, 52 weekly, ~250 daily)."""
    if len(points) < 3:
        return 1
    d0, d1 = date.fromisoformat(points[-2][0]), date.fromisoformat(points[-1][0])
    gap = (d1 - d0).days or 1
    return 365 if gap <= 3 else 52 if gap <= 8 else 12 if gap <= 32 else 4 if gap <= 95 else 1


def _transform(points, how):
    if how == "yoy":
        n = _per_year(points)
        return [(points[i][0], (points[i][1] / points[i - n][1] - 1) * 100)
                for i in range(n, len(points)) if points[i - n][1]]
    if how == "diff":
        return [(points[i][0], points[i][1] - points[i - 1][1]) for i in range(1, len(points))]
    return points


@route("fred/series", "One FRED series (full history). transform: none | yoy | diff")
def fred_series(id, transform="none", start=""):
    pts, at = _fred_raw(id)
    pts = _transform(pts, transform)
    if start:
        pts = [p for p in pts if p[0] >= start]
    return {"id": id, "fetched_at": at, "points": [{"date": d, "value": round(v, 4)} for d, v in pts]}


def _status(ind, value):
    """Green/amber/red read of one value, from the thresholds in countries.json."""
    rule = ind.get("rule")
    if not rule or value is None:
        return "neutral"
    good, bad = rule.get("good"), rule.get("bad")
    if rule.get("dir") == "low":
        return "good" if value <= good else "bad" if value >= bad else "watch"
    if rule.get("dir") == "high":
        return "good" if value >= good else "bad" if value <= bad else "watch"
    if rule.get("dir") == "band":  # within [lo, hi] good, beyond outer band bad
        lo, hi = good
        if lo <= value <= hi:
            return "good"
        blo, bhi = bad
        return "bad" if value < blo or value > bhi else "watch"
    return "neutral"


@route("country/us", "US economic dashboard: latest value, change and status for each FRED indicator")
def us_overview(years="10"):
    since = f"{date.today().year - int(years)}-01-01"
    out = []
    for ind in COUNTRIES["US"]["fred"]:
        try:
            pts, at = _fred_raw(ind["id"])
            pts = _transform(pts, ind.get("transform", "none"))
            if not pts:
                continue
            last = pts[-1]
            prev = pts[-2] if len(pts) > 1 else None
            yr = [p for p in pts if p[0] <= str(date.fromisoformat(last[0]).replace(year=date.fromisoformat(last[0]).year - 1))]
            out.append({**ind, "date": last[0], "value": round(last[1], 3),
                        "prev": round(prev[1], 3) if prev else None,
                        "year_ago": round(yr[-1][1], 3) if yr else None,
                        "status": _status(ind, last[1]), "fetched_at": at,
                        "history": [{"date": d, "value": round(v, 3)} for d, v in pts if d >= since]})
        except Exception as exc:
            out.append({**ind, "error": str(exc)})
    return {"country": "US", "indicators": out}


# ---------- World Bank ----------

@route("worldbank/countries", "Every country the World Bank covers (ISO3 code, name, region, income level)")
def wb_countries():
    data, _ = get_json("https://api.worldbank.org/v2/country", ttl="forever", params={"format": "json", "per_page": 400})
    rows = data[1] if isinstance(data, list) and len(data) > 1 else []
    return sorted(({"code": r["id"], "iso2": r["iso2Code"], "name": r["name"], "region": r["region"]["value"],
                    "income": r["incomeLevel"]["value"]} for r in rows if r["region"]["id"] != "NA"),
                  key=lambda r: r["name"])


def _wb_indicator(country, code):
    data, at = get_json(f"https://api.worldbank.org/v2/country/{country}/indicator/{code}", ttl="slow",
                        params={"format": "json", "per_page": 100, "date": f"1990:{date.today().year}"})
    rows = data[1] if isinstance(data, list) and len(data) > 1 and data[1] else []
    pts = sorted(({"date": r["date"], "value": r["value"]} for r in rows if r["value"] is not None), key=lambda p: p["date"])
    return pts, at


@route("worldbank/indicators", "World Bank history since 1990 for the standard indicator set, for any country")
def wb_indicators(country):
    out = []
    for ind in COUNTRIES["world_bank"]:
        try:
            pts, at = _wb_indicator(country, ind["id"])
            last = pts[-1] if pts else None
            out.append({**ind, "points": pts, "date": last["date"] if last else None,
                        "value": last["value"] if last else None,
                        "status": _status(ind, last["value"]) if last else "neutral", "fetched_at": at})
        except Exception as exc:
            out.append({**ind, "error": str(exc), "points": []})
    return {"country": country, "indicators": out}


# ---------- IMF World Economic Outlook (with forecasts) ----------

@route("imf/outlook", "IMF World Economic Outlook for a country: history plus 5-year forecasts")
def imf_outlook(country):
    country = country.upper()
    out = []
    this_year = date.today().year
    for ind in COUNTRIES["imf"]:
        try:
            data, at = get_json(f"https://www.imf.org/external/datamapper/api/v1/{ind['id']}/{country}", ttl="slow")
            series = data.get("values", {}).get(ind["id"], {}).get(country, {})
            pts = sorted(({"year": int(y), "value": v, "forecast": int(y) >= this_year} for y, v in series.items()
                          if v is not None and int(y) >= 2000), key=lambda p: p["year"])
            now = next((p for p in reversed(pts) if p["year"] <= this_year - 1), None)
            ahead = [p for p in pts if p["forecast"]]
            out.append({**ind, "points": pts, "latest": now, "next": ahead[0] if ahead else None,
                        "five_year": ahead[-1] if ahead else None,
                        "status": _status(ind, now["value"]) if now else "neutral", "fetched_at": at})
        except Exception as exc:
            out.append({**ind, "error": str(exc), "points": []})
    good = sum(1 for i in out if i.get("status") == "good")
    bad = sum(1 for i in out if i.get("status") == "bad")
    verdict = ("Healthy" if good >= bad + 2 else "Under strain" if bad >= good + 2 else "Mixed")
    return {"country": country, "indicators": out, "verdict": verdict, "good": good, "bad": bad,
            "note": "Years from this year on are IMF forecasts (World Economic Outlook)."}


@route("country/profile", "Static facts for a preset country: official data sources and what to watch")
def country_profile(country):
    return COUNTRIES.get("profiles", {}).get(country.upper(), {})


@route("country/headlines", "Hand-checked latest headline numbers and decisions (data/headlines.json), with sources")
def headlines(country):
    data = json.loads((config.DATA_DIR / "headlines.json").read_text(encoding="utf-8"))
    return data.get(country.upper(), {})

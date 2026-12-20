"""Short interest (FINRA, twice a month) and fails-to-deliver (SEC, twice a month). Both free, no key."""
import io
import zipfile
from datetime import date

from core.http import FetchError, fetch, get_json
from core.registry import route
from sources import financials


def short_interest(symbol, limit=24):
    # FINRA only sorts when the partition key (settlementDate) is filtered too, so fetch all and sort here
    body = {"limit": 5000,
            "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": symbol.upper()}]}
    data, at = get_json("https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest", ttl="daily",
                        body=body, headers={"Accept": "application/json"})
    rows = []
    for r in data if isinstance(data, list) else data.get("data", []):
        rows.append({"date": r.get("settlementDate"), "short": r.get("currentShortPositionQuantity"),
                     "prev": r.get("previousShortPositionQuantity"), "avg_volume": r.get("averageDailyVolumeQuantity"),
                     "days_to_cover": r.get("daysToCoverQuantity"), "change_pct": r.get("changePercent")})
    rows.sort(key=lambda r: r["date"] or "")
    return rows[-limit:], at


def _ftd_files(months=6):
    today = date.today()
    out = []
    y, m = today.year, today.month
    for _ in range(months + 1):
        for half in ("b", "a"):
            out.append(f"cnsfails{y}{m:02d}{half}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def fails_to_deliver(symbol, months=6):
    sym = symbol.upper()
    rows, got = [], 0
    for name in _ftd_files(months):
        try:
            recent = name >= _ftd_files(1)[2]
            content, _ = fetch(f"https://www.sec.gov/files/data/fails-deliver-data/{name}.zip",
                               ttl="daily" if recent else "forever")
            z = zipfile.ZipFile(io.BytesIO(content))
        except (FetchError, zipfile.BadZipFile):
            continue  # not published yet
        got += 1
        for inner in z.namelist():
            with z.open(inner) as fh:
                for raw in io.TextIOWrapper(fh, encoding="latin-1"):
                    parts = raw.rstrip("\r\n").split("|")
                    if len(parts) >= 6 and parts[2] == sym:
                        try:
                            rows.append({"date": f"{parts[0][:4]}-{parts[0][4:6]}-{parts[0][6:8]}",
                                         "fails": int(parts[3] or 0), "price": float(parts[5] or 0)})
                        except ValueError:
                            pass
    rows = list({r["date"]: r for r in rows}.values())  # one row per settlement day
    rows.sort(key=lambda r: r["date"])
    return rows, got


def label(pct):
    if pct is None:
        return ""
    if pct < 2:
        return "Low short interest: few investors are betting against it."
    if pct < 5:
        return "Moderate short interest."
    if pct < 10:
        return "High short interest: a meaningful number of investors expect the price to fall."
    return "Very high short interest: heavily bet against (and prone to sharp 'short squeezes')."


@route("stock/shorts", "Short interest history (FINRA) and fails-to-deliver (SEC) for a stock")
def shorts(ticker):
    fin = financials.load(ticker)
    sym = fin["ticker"] or ticker.upper()
    out = {"ticker": sym, "short_interest": [], "fails": [], "errors": []}
    try:
        si, at = short_interest(sym)
        out["short_interest"] = si
        out["fetched_at"] = at
    except Exception as exc:
        out["errors"].append(f"Short interest (FINRA): {exc}")
    try:
        out["fails"], out["ftd_files"] = fails_to_deliver(sym)
    except Exception as exc:
        out["errors"].append(f"Fails-to-deliver (SEC): {exc}")
    shares = fin.get("shares_outstanding")
    if out["short_interest"]:
        last = out["short_interest"][-1]
        pct = last["short"] / shares * 100 if shares and last.get("short") else None
        out["latest"] = dict(last, pct_of_shares=pct, label=label(pct))
    out["note"] = ("Short interest is the number of shares sold short, reported by brokers twice a month. "
                   "Days to cover = short shares / average daily volume. Fails-to-deliver are trades not settled on "
                   "time; small numbers are routine.")
    return out

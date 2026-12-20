"""Where consumers spend: US retail sales by store type (Census, via FRED, monthly, since 1992)
and India UPI payments by merchant category (NPCI, one CSV per month in data/upi_mcc/).
"""
import csv

import config
from core.registry import route
from sources.macro import _fred_raw

US_CATEGORIES = [
    ("RSDBS", "Grocery & beverage stores"), ("RSFSDP", "Restaurants & bars"),
    ("RSNSR", "Online & other non-store"), ("RSMVPD", "Cars & auto parts"),
    ("RSGCS", "General merchandise (Walmart, Target...)"), ("RSGASS", "Gas stations"),
    ("RSHPCS", "Health & personal care"), ("RSBMGESD", "Building materials & garden"),
    ("RSCCAS", "Clothing & accessories"), ("RSFHFS", "Furniture & home"),
    ("RSEAS", "Electronics & appliances"), ("RSSGHBMS", "Sporting goods, hobby, books"),
    ("RSMSR", "Miscellaneous stores"),
]
US_BIG_PICTURE = [("PCES", "Services"), ("PCEND", "Non-durable goods"), ("PCEDG", "Durable goods")]


def _latest_and_growth(series_id):
    pts, at = _fred_raw(series_id)
    if len(pts) < 13:
        return None
    last, year_ago = pts[-1], pts[-13]
    return {"date": last[0], "value": last[1], "yoy": (last[1] / year_ago[1] - 1) * 100 if year_ago[1] else None,
            "history": [{"date": d, "value": v} for d, v in pts[-120:]], "fetched_at": at}


@route("consumer/us", "US retail sales by store type: monthly $, share of total and growth (Census via FRED)")
def us_spending():
    rows = []
    for sid, label in US_CATEGORIES:
        try:
            g = _latest_and_growth(sid)
        except Exception as exc:
            rows.append({"id": sid, "label": label, "error": str(exc)})
            continue
        if g:
            rows.append({"id": sid, "label": label, **g})
    ok = [r for r in rows if "value" in r]
    total = sum(r["value"] for r in ok) or 1
    for r in ok:
        r["share"] = r["value"] / total * 100
    rows.sort(key=lambda r: r.get("value", 0), reverse=True)
    big = []
    for sid, label in US_BIG_PICTURE:
        try:
            g = _latest_and_growth(sid)
            if g:
                big.append({"id": sid, "label": label, **g})
        except Exception:
            pass
    return {"categories": rows, "big_picture": big,
            "note": "Retail sales are $ millions a month, seasonally adjusted (Census Monthly Retail Trade). "
                    "Big picture is all consumer spending (BEA), $ billions at an annual rate. "
                    "Services (health care, housing, travel) are most of US spending but not in retail sales.",
            "sources": [{"name": "Census Monthly Retail Trade", "url": "https://www.census.gov/retail/"},
                        {"name": "BEA Personal Consumption Expenditures", "url": "https://www.bea.gov/data/consumer-spending/main"},
                        {"name": "Federal Reserve Payments Study (cards, ACH, checks; every 3 years)",
                         "url": "https://www.federalreserve.gov/paymentsystems/fr-payments-study.htm"}]}


def _read_month(path):
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append({"category": r["category"].strip(), "volume_mn": float(r["volume_mn"]),
                             "value_cr": float(r["value_cr"])})
            except (KeyError, ValueError):
                continue
    return rows


@route("consumer/india-upi", "India UPI payments by merchant category, every month saved in data/upi_mcc/")
def india_upi():
    folder = config.DATA_DIR / "upi_mcc"
    months = sorted(p for p in folder.glob("*.csv"))
    if not months:
        return {"months": [], "latest": None}
    history = []
    for p in months:
        rows = _read_month(p)
        history.append({"month": p.stem, "total_volume_mn": sum(r["volume_mn"] for r in rows),
                        "total_value_cr": sum(r["value_cr"] for r in rows), "rows": rows})
    latest = history[-1]
    prev = history[-2] if len(history) > 1 else None
    before = {r["category"]: r for r in prev["rows"]} if prev else {}
    for r in latest["rows"]:
        r["value_share"] = r["value_cr"] / latest["total_value_cr"] * 100 if latest["total_value_cr"] else None
        r["volume_share"] = r["volume_mn"] / latest["total_volume_mn"] * 100 if latest["total_volume_mn"] else None
        r["avg_ticket_rs"] = r["value_cr"] * 1e7 / (r["volume_mn"] * 1e6) if r["volume_mn"] else None
        b = before.get(r["category"])
        r["value_change"] = (r["value_cr"] / b["value_cr"] - 1) * 100 if b and b["value_cr"] else None
    return {"months": [h["month"] for h in history], "latest": latest,
            "trend": [{"month": h["month"], "value_cr": h["total_value_cr"], "volume_mn": h["total_volume_mn"]} for h in history],
            "note": "Shares are of the categories listed (NPCI's top merchant categories), not of all UPI payments. "
                    "Add a month: see data/upi_mcc/README.md.",
            "sources": [{"name": "NPCI UPI Ecosystem Statistics", "url": "https://www.npci.org.in/what-we-do/upi/upi-ecosystem-statistics"},
                        {"name": "RBI Payment System Indicators", "url": "https://www.rbi.org.in/scripts/PSIUserView.aspx?Id=55"}]}

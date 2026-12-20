"""Where the money is moving: the technology watchlist (data/technologies.json) joined with live
US federal spending (USAspending.gov: money already awarded, by year) and Grants.gov (money that is
announced or open for applications: the forward-looking signal). Free, no key.
"""
import json
from datetime import date

import config
from core.http import get_json
from core.registry import route

TECH = json.loads((config.DATA_DIR / "technologies.json").read_text(encoding="utf-8"))
USA = "https://api.usaspending.gov/api/v2"


@route("money/technologies", "The 20 technologies governments are funding, with programs, amounts and sources")
def technologies():
    return TECH


def _tech(tid):
    t = next((t for t in TECH["items"] if t["id"] == tid), None)
    if not t:
        raise ValueError(f"Unknown technology {tid}")
    return t


@route("money/us-spending-trend", "Federal contract + grant dollars per fiscal year that mention a technology's keywords")
def us_spending_trend(tech, years="8"):
    t = _tech(tech)
    start = date.today().year - int(years)
    body = {"group": "fiscal_year", "filters": {
        "keywords": t["keywords"],
        "time_period": [{"start_date": f"{start}-10-01", "end_date": date.today().isoformat()}]}}
    data, at = get_json(f"{USA}/search/spending_over_time/", ttl="daily", body=body, timeout=60)
    pts = [{"year": int(r["time_period"]["fiscal_year"]), "amount": r.get("aggregated_amount") or 0}
           for r in data.get("results", [])]
    pts.sort(key=lambda p: p["year"])
    return {"tech": tech, "fetched_at": at, "points": pts,
            "note": "Keyword match on award descriptions, so totals are a signal of direction, not an exact budget."}


@route("money/us-top-awards", "Largest recent federal awards (contracts and grants) matching a technology")
def us_top_awards(tech, days="365", count="10"):
    t = _tech(tech)
    start = date.fromordinal(date.today().toordinal() - int(days)).isoformat()
    out = []
    at = 0
    for label, codes in (("Contract", ["A", "B", "C", "D"]), ("Grant", ["02", "03", "04", "05"])):
        body = {"filters": {"keywords": t["keywords"], "award_type_codes": codes,
                            "time_period": [{"start_date": start, "end_date": date.today().isoformat()}]},
                "fields": ["Award ID", "Recipient Name", "Award Amount", "Awarding Agency", "Description",
                           "Start Date", "generated_internal_id"],
                "limit": int(count), "page": 1, "sort": "Award Amount", "order": "desc"}
        data, at = get_json(f"{USA}/search/spending_by_award/", ttl="daily", body=body, timeout=60)
        for r in data.get("results", []):
            gid = r.get("generated_internal_id")
            out.append({"kind": label, "recipient": r.get("Recipient Name"), "amount": r.get("Award Amount"),
                        "agency": r.get("Awarding Agency"), "description": (r.get("Description") or "")[:300],
                        "start": r.get("Start Date"),
                        "url": f"https://www.usaspending.gov/award/{gid}" if gid else "https://www.usaspending.gov/"})
    out.sort(key=lambda r: r["amount"] or 0, reverse=True)
    return {"tech": tech, "fetched_at": at, "awards": out[:int(count) * 2]}


@route("money/upcoming-grants", "Forecasted and open federal funding opportunities (Grants.gov) for a technology")
def upcoming_grants(tech, count="15"):
    t = _tech(tech)
    hits, at = [], 0
    for kw in t["keywords"][:3]:
        data, at = get_json("https://api.grants.gov/v1/api/search2", ttl="daily",
                            body={"keyword": kw, "oppStatuses": "forecasted|posted", "rows": int(count)})
        hits += (data.get("data") or {}).get("oppHits") or []
    seen, out = set(), []
    for h in hits:
        if h.get("id") in seen:
            continue
        seen.add(h.get("id"))
        out.append({"title": h.get("title"), "agency": h.get("agencyName") or h.get("agency"),
                    "status": h.get("oppStatus"), "opens": h.get("openDate"), "closes": h.get("closeDate"),
                    "number": h.get("number"), "url": f"https://www.grants.gov/search-results-detail/{h.get('id')}"})
    out.sort(key=lambda r: (r["status"] != "forecasted", r["opens"] or ""), reverse=False)
    return {"tech": tech, "fetched_at": at, "opportunities": out[:int(count)],
            "note": "Forecasted = announced but not open yet: the earliest public sign of where money is about to go."}

"""Government decisions: US Federal Register (executive orders, rules) plus news feeds from
central banks and governments listed in data/feeds.json (Fed, RBI, PIB, ...).
"""
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import config
from core.http import get_json, get_text
from core.registry import route

FEEDS = json.loads((config.DATA_DIR / "feeds.json").read_text(encoding="utf-8"))

FR_KINDS = {
    "executive": {"conditions[type][]": "PRESDOCU"},
    "rules": {"conditions[type][]": "RULE", "conditions[significant]": "1"},
    "proposed": {"conditions[type][]": "PRORULE", "conditions[significant]": "1"},
    "all": {},
}


@route("gov/us-decisions", "Federal Register: executive orders and significant rules. kind: executive | rules | proposed | all")
def us_decisions(kind="executive", term="", count="30"):
    params = {"per_page": int(count), "order": "newest",
              "fields[]": ["title", "type", "abstract", "html_url", "publication_date", "agencies",
                           "document_number", "subtype", "significant", "effective_on"]}
    params.update(FR_KINDS.get(kind, {}))
    if term:
        params["conditions[term]"] = term
    data, at = get_json("https://www.federalregister.gov/api/v1/documents.json", ttl="live", params=params)
    docs = [{"title": d.get("title"), "type": d.get("subtype") or d.get("type"), "date": d.get("publication_date"),
             "effective": d.get("effective_on"), "summary": d.get("abstract") or "", "url": d.get("html_url"),
             "agencies": [a.get("name") for a in d.get("agencies") or [] if a.get("name")],
             "id": d.get("document_number")} for d in data.get("results", [])]
    return {"fetched_at": at, "kind": kind, "documents": docs, "total": data.get("count")}


def _strip(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def parse_feed(text):
    root = ET.fromstring(text.encode() if isinstance(text, str) else text)
    items = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        get = lambda name: next((c for c in it if c.tag.split("}")[-1] == name), None)
        title = get("title")
        link = get("link")
        href = (link.get("href") or link.text) if link is not None else ""
        when = get("pubDate") or get("updated") or get("published") or get("date")
        desc = get("description") or get("summary")
        date = ""
        if when is not None and when.text:
            try:
                date = parsedate_to_datetime(when.text).date().isoformat()
            except Exception:
                date = when.text[:10]
        items.append({"title": _strip(title.text if title is not None else ""), "url": (href or "").strip(),
                      "date": date, "summary": _strip(desc.text if desc is not None else "")[:400]})
    return items


@route("gov/feeds", "Configured government / central-bank news feeds for a country (ISO3), or all")
def feeds(country=""):
    out = []
    for f in FEEDS:
        if country and f["country"] != country.upper():
            continue
        try:
            text, at = get_text(f["url"], ttl="live")
            out.append({**f, "items": parse_feed(text)[:25], "fetched_at": at})
        except Exception as exc:
            out.append({**f, "items": [], "error": _explain(exc)})
    return out


def _explain(exc):
    msg = str(exc)
    if "403" in msg:
        return "the site refuses automated readers"
    if "404" in msg:
        return "the feed address no longer exists"
    if "timed out" in msg.lower():
        return "the site took too long to answer"
    return msg

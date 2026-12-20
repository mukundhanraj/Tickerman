"""Calls live data sources from a GitHub runner and prints short summaries, to check parsing against real responses.
Run by the "Diagnose sources" workflow (cloud Claude sessions can't reach most of these hosts). Edit freely.
Optional keys come from repository secrets of the same names; they are never printed."""
import io
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

UA = {"User-Agent": config.USER_AGENT}


def get(url, n=1500, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            body = r.read()
            print("GET", r.status, url, len(body), r.headers.get("Content-Type"))
            if not raw:
                print(body[:n].decode("utf-8", "replace"))
            return body
    except urllib.error.HTTPError as e:
        print("GET", e.code, url, e.read()[:400])
    except Exception as exc:
        print("GET failed", url, exc)


SITES = {"a16z": ("https://a16z.com/portfolio/", ["Coinbase", "Databricks", "Figma"]),
         "Sequoia": ("https://sequoiacap.com/our-companies/", ["Airbnb", "Klarna"]),
         "Khosla": ("https://www.khoslaventures.com/portfolio/", ["DoorDash", "Instacart"]),
         "General Catalyst": ("https://www.generalcatalyst.com/portfolio", ["Stripe", "Anthropic", "Airbnb"]),
         "Accel": ("https://www.accel.com/relationships", ["Atlassian", "Slack", "Facebook"]),
         "Greylock": ("https://greylock.com/portfolio/", ["Airbnb", "Discord", "Roblox"]),
         "Index": ("https://www.indexventures.com/companies/", ["Wiz", "Figma"]),
         "GV": ("https://www.gv.com/portfolio/", ["Acalvio", "Uber"]),
         "NEA": ("https://www.nea.com/portfolio", ["Coursera", "Databricks", "Robinhood"])}
for name, (url, probes) in SITES.items():
    b = get(url, raw=True)
    t = b.decode("utf-8", "replace") if b else ""
    print("SITE", name, len(t))
    for pr in probes:
        i = t.find(pr)
        print("  PROBE", pr, i, repr(t[max(0, i - 350): i + 250]) if i >= 0 else "")
    m = re.search(r"<script[^>]*(?:__NEXT_DATA__|application/json)[^>]*>(.{0,600})", t, re.S)
    print("  JSON", repr(m.group(1)[:600]) if m else None)
    print("  WPJSON", re.findall(r"/wp-json/[^\"' ]{0,80}", t)[:5])

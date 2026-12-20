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


import urllib.robotparser
from sources import sec_13f
CORPS = {"Alphabet": "0001652044", "Amazon": "0001018724", "Nvidia": "0001045810", "Microsoft": "0000789019",
         "Salesforce": "0001108524", "Intel": "0000050863", "Qualcomm": "0000804328", "Oracle": "0001341439",
         "Meta": "0001326801", "Apple": "0000320193", "Cisco": "0000858877", "Comcast": "0001166691"}
for name, cik in CORPS.items():
    try:
        f = sec_13f.filings_13f(cik)
        print("13F", name, cik, len(f), f[0] if f else None)
        if f:
            h = sec_13f.holdings_for(cik, f[0])
            print("   top", [(r["name"], round(r["pct"], 1)) for r in sorted(h["rows"], key=lambda r: -r["value"])[:6]])
    except Exception as exc:
        print("13F", name, "error", exc)
for q in ["KHOSLA VENTURES", "AH CAPITAL MANAGEMENT", "SEQUOIA CAPITAL", "FOUNDERS FUND", "LIGHTSPEED", "ACCEL",
          "GENERAL CATALYST", "THRIVE CAPITAL", "GREYLOCK", "KLEINER PERKINS", "INDEX VENTURE", "NEW ENTERPRISE ASSOC",
          "INSIGHT VENTURE", "TIGER GLOBAL", "COATUE", "SOFTBANK GROUP"]:
    try:
        rows = sec_13f.fund_search(q, "8")
        hits = []
        for r in rows:
            f = sec_13f.filings_13f(r["cik"], 2)
            if f:
                hits.append((r["name"], r["cik"], f[0]["filed"]))
        print("VC13F", q, hits[:4])
    except Exception as exc:
        print("VC13F", q, "error", exc)
SITES = {"a16z": "https://a16z.com/portfolio/", "Sequoia": "https://sequoiacap.com/our-companies/",
         "Khosla": "https://www.khoslaventures.com/portfolio/", "Founders Fund": "https://foundersfund.com/portfolio/",
         "General Catalyst": "https://www.generalcatalyst.com/portfolio", "Accel": "https://www.accel.com/relationships",
         "Lightspeed": "https://lsvp.com/portfolio/", "Greylock": "https://greylock.com/portfolio/",
         "Kleiner Perkins": "https://www.kleinerperkins.com/partnerships/", "Index": "https://www.indexventures.com/companies/",
         "GV": "https://www.gv.com/portfolio/", "NEA": "https://www.nea.com/portfolio", "Thrive": "https://thrivecap.com/companies"}
for name, url in SITES.items():
    root = "/".join(url.split("/")[:3])
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.set_url(root + "/robots.txt"); rp.read()
        ok = rp.can_fetch(config.USER_AGENT, url)
    except Exception as exc:
        ok = f"robots error {exc}"
    b = get(url, raw=True)
    t = b.decode("utf-8", "replace") if b else ""
    print("SITE", name, "robots_ok", ok, "len", len(t), "json-ld" if "application/ld+json" in t else "",
          "next" if "__NEXT_DATA__" in t else "", "links", len(re.findall(r"<a ", t)))
    print("   sample", re.findall(r">([A-Z][A-Za-z0-9.&' ]{2,30})</", t)[:40])

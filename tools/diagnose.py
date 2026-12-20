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


# OGE: the President/VP collection and its views
base = "https://extapps2.oge.gov/201/Presiden.nsf"
get(base + "/PAS+Index?OpenView&Count=30", 3000)
get(base + "/PAS+Index?ReadViewEntries&outputformat=JSON&Count=5", 3000)
get(base + "?OpenDatabase", 2000)
get("https://extapps2.oge.gov/web/OGE.nsf/Officials%20Individual%20Disclosures%20Search%20Collection?OpenForm", 2500)

import json  # noqa: E402
b = get(base + "/PAS+Index?ReadViewEntries&outputformat=JSON&Count=500", raw=True)
cats = []
for e in json.loads(b.decode("utf-8", "replace")).get("viewentry", []):
    ed = e.get("entrydata", [])
    txt = list(ed[0].get("text", {}).values())[0] if ed and ed[0].get("text") else ""
    cats.append((e.get("@position"), txt, e.get("@children")))
print("categories", len(cats))
for pos, txt, n in cats:
    if any(k in txt for k in ("Trump", "Vance", "Bessent", "Lutnick")):
        print("CAT", pos, n, txt)
        b2 = get(base + f"/PAS+Index?ReadViewEntries&outputformat=JSON&Start={pos}&Expand={pos}&Count=60", raw=True)
        for e in json.loads(b2.decode("utf-8", "replace")).get("viewentry", [])[:40]:
            print("  ENTRY", e.get("@position"), e.get("@unid"), json.dumps(e.get("entrydata"))[:500])

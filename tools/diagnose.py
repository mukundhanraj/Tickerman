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
start, cat, shown = 1, None, 0
while start < 6000:
    b = get(base + f"/PAS+Index?ReadViewEntries&outputformat=JSON&ExpandView&Count=1000&Start={start}", raw=True)
    if not b:
        break
    ents = json.loads(b.decode("utf-8", "replace")).get("viewentry", [])
    print("page", start, len(ents))
    for e in ents:
        ed = e.get("entrydata", [])
        if ed and ed[0].get("@category"):
            cat = list(ed[0].get("text", {}).values())[0] if ed[0].get("text") else str(ed[0])
            if "Trump" in cat or "Vance" in cat or "Bessent" in cat:
                print("CAT", e.get("@position"), cat)
            continue
        if cat and ("Trump" in cat or "Vance" in cat) and shown < 15:
            shown += 1
            print("ENTRY", e.get("@position"), e.get("@unid"), json.dumps(ed)[:700])
    if len(ents) < 1000:
        break
    start += 1000

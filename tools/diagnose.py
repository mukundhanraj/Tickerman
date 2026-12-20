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
print("ALLCATS", " || ".join(t for _, t, _ in cats))
import pypdf  # noqa: E402
for u in ("/201/Presiden.nsf/PAS+Index/FE9B4FD2E26CCFAC85258D7100343B09/$FILE/Scott-Bessent-12.05.2025-278T.pdf",
          "/201/Presiden.nsf/PAS+Index/8C12E5475578E84385258D5C00345940/$FILE/Howard-Lutnick-11.05.2025-278T.pdf"):
    b = get("https://extapps2.oge.gov" + u, raw=True)
    if b:
        r = pypdf.PdfReader(io.BytesIO(b))
        print("PDF", u, len(r.pages), repr("\n".join((p.extract_text() or "") for p in r.pages[:2])[:3000]))

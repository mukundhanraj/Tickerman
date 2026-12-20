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

# House PTRs that gave no trades
import pypdf  # noqa: E402
for doc in ("2026/20037991", "2026/20035553"):
    b = get(f"https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{doc}.pdf", raw=True)
    if b:
        t = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(io.BytesIO(b)).pages)
        print("TEXT", doc, len(t), repr(t[:1800]))

# OGE view: every entry, to find Trump/Vance reports and their columns
import json  # noqa: E402
b = get(base + "/PAS+Index?ReadViewEntries&outputformat=JSON&ExpandView&Count=3000", raw=True)
if b:
    d = json.loads(b.decode("utf-8", "replace"))
    ents = d.get("viewentry", [])
    print("entries", len(ents))
    cat = None
    shown = 0
    for e in ents:
        cols = [list(c.get("text", {}).values())[0] if c.get("text") else c for c in e.get("entrydata", [])]
        if e.get("entrydata") and e["entrydata"][0].get("@category"):
            cat = cols[0]
            continue
        if cat and ("Trump" in cat or "Vance" in cat) and shown < 12:
            shown += 1
            print("ENTRY", cat, "|", e.get("@unid"), "|", json.dumps(e.get("entrydata"))[:600])
get(base + "/PAS+Index/AC43530823BD60D485258E27002DDEF7?OpenDocument", 2500)

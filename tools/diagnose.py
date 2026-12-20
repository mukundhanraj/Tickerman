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


base = "https://extapps2.oge.gov/201/Presiden.nsf"
get(base + "/api/data/collections", 1500)
for v in ["($All)", "($Unique)", "President", "PAS%20Index%20By%20Date", "$defaultview"]:
    get(base + "/" + v + "?ReadViewEntries&outputformat=JSON&Count=3", 1200)
get(base + "/PAS+Index?ReadViewEntries&outputformat=JSON&Count=4&StartKey=Trump", 2500)
get(base + "/PAS+Index?ReadViewEntries&outputformat=JSON&Count=4&StartKey=Vance", 1500)
for u in ["https://www.whitehouse.gov/disclosures/", "https://extapps2.oge.gov/Web/OGE.nsf/accessdocs_disclosure-quickstart"]:
    b = get(u, raw=True)
    if b:
        t = b.decode("utf-8", "replace")
        print("PDFS", len(re.findall(r"\.pdf", t)), re.findall(r"href=[\"']([^\"']*(?:Trump|Vance|President|278|disclos)[^\"']*)", t, re.I)[:40])

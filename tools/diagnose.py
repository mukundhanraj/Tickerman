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
pdf = get("https://extapps2.oge.gov/201/Presiden.nsf/PAS+Index/AC43530823BD60D485258E27002DDEF7/$FILE/Donald-J-Trump-06.25.2026-278T.pdf".replace(" ", "%20"), raw=True)
if pdf:
    import pypdf
    r = pypdf.PdfReader(io.BytesIO(pdf))
    print("pages", len(r.pages))
    txt = "\n".join((p.extract_text() or "") for p in r.pages[:3])
    print(txt[:5000])
    print("ASTS in pdf:", "ASTS" in "\n".join((p.extract_text() or "") for p in r.pages))

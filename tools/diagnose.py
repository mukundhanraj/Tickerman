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


import pypdf
URLS = ['https://www.whitehouse.gov/wp-content/uploads/2026/11/President-Donald-J.-Trump-Periodic-Transaction-Report-11.01.26.pdf', 'https://www.whitehouse.gov/wp-content/uploads/2026/09/President-Donald-J.-Trump-Periodic-Transaction-Report-09.08.26.pdf', 'https://www.whitehouse.gov/wp-content/uploads/2026/04/President-Donald-J.-Trump-Periodic-Transaction-Report-4.20.26.pdf', 'https://www.whitehouse.gov/wp-content/uploads/2026/01/President-Donald-J.-Trump-Periodic-Transaction-Report-1.14.2026-.pdf']
for u in URLS:
    b = get(u, raw=True)
    if not b:
        continue
    r = pypdf.PdfReader(io.BytesIO(b))
    print("PAGES", len(r.pages), u)
    for i in (0, 1, 2):
        if i < len(r.pages):
            print("---- page", i + 1)
            print((r.pages[i].extract_text() or "")[:2500])

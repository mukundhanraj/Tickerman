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


import subprocess, tempfile, os
from core.http import fetch
u = "https://www.whitehouse.gov/wp-content/uploads/2026/04/President-Donald-J-Trump-Periodic-Transaction-Report-4.20.26.pdf".replace("Donald-J-", "Donald-J.-")
data, _ = fetch(u, ttl="forever")
with tempfile.TemporaryDirectory() as tmp:
    pdf = os.path.join(tmp, "r.pdf")
    open(pdf, "wb").write(data)
    print(subprocess.run(["pdfimages", "-list", "-f", "2", "-l", "2", pdf], capture_output=True, text=True).stdout)
    subprocess.run(["pdfimages", "-png", "-f", "2", "-l", "2", pdf, os.path.join(tmp, "img")])
    imgs = sorted(f for f in os.listdir(tmp) if f.startswith("img"))
    print("IMGS", imgs)
    variants = []
    for r in ("300", "400"):
        b = os.path.join(tmp, "p" + r)
        subprocess.run(["pdftoppm", "-r", r, "-gray", "-png", "-singlefile", "-f", "2", "-l", "2", pdf, b])
        variants.append((r, b + ".png"))
    if imgs:
        variants.append(("native", os.path.join(tmp, imgs[0])))
    for name, img in variants:
        for psm in ("4", "6"):
            out = subprocess.run(["tesseract", img, "stdout", "--psm", psm], capture_output=True, text=True).stdout
            print("==== VARIANT", name, "psm", psm)
            print(out[:1400])

"""Prints what FINRA and the House disclosure site really return, to debug parsing. Run by the Diagnose workflow."""
import io
import json
import sys
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.registry import load_sources  # noqa: E402
load_sources()
from sources import smartmoney  # noqa: E402

URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
bodies = {
    "current": {"limit": 3, "sortFields": ["-settlementDate"], "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": "ASTS"}]},
    "lower": {"limit": 3, "compareFilters": [{"compareType": "equal", "fieldName": "symbolCode", "fieldValue": "ASTS"}]},
    "nosort": {"limit": 3, "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": "ASTS"}]},
    "plain": {"limit": 3},
}
for name, b in bodies.items():
    req = urllib.request.Request(URL, data=json.dumps(b).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Tickerman diagnose"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print("FINRA", name, r.status, r.read()[:600])
    except urllib.error.HTTPError as e:
        print("FINRA", name, e.code, e.read()[:600])
for name, url in (("get-meta", "https://api.finra.org/metadata/group/otcMarket/name/consolidatedShortInterest"),):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Tickerman diagnose"}), timeout=30) as r:
            print("FINRA", name, r.status, r.read()[:1500])
    except urllib.error.HTTPError as e:
        print("FINRA", name, e.code, e.read()[:600])

from datetime import date  # noqa: E402
from core.http import fetch  # noqa: E402
filings = smartmoney.house_filings(date.today().year)
print("house filings", len(filings), filings[:2])
import pypdf  # noqa: E402
for f in filings[:4]:
    content, _ = fetch(f["url"], ttl="forever")
    print("=====", f["url"], len(content), content[:8])
    print("--- own parser:", repr(smartmoney._pdf_strings(content)[:800]))
    try:
        txt = "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(content)).pages)
        print("--- pypdf:", repr(txt[:2500]))
    except Exception as exc:
        print("pypdf failed", exc)

"""Diagnose: why two investors' 13F data stops early. Safe to rewrite."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.http import get_text  # noqa: E402
from sources import sec_13f as s  # noqa: E402
from sources.sec_edgar import submissions  # noqa: E402

def show(cik, name):
    try:
        sub, _ = submissions(cik)
        r = sub["filings"]["recent"]
        f = [(a, b, c) for a, b, c in zip(r["form"], r["filingDate"], r["reportDate"]) if a.startswith("13F")][:6]
        print("CHECK", cik, name, "|", sub.get("name"), "| former", [x["name"] for x in sub.get("formerNames", [])], "| 13F", f, "| latest any", list(zip(r["form"], r["filingDate"]))[:4], flush=True)
        if f and f[0][1] > "2026-07":
            l = s.filings_13f(cik, 2)
            d = s.holdings_for(cik, l[0]) if l else None
            if d: print("CHECK    ", d["period"], round(d["total_value"]), d["positions"], [(x["name"], round(x["value"])) for x in d["rows"][:5]], flush=True)
    except Exception as e:
        print("CHECK", cik, name, "ERR", str(e)[:120], flush=True)

show("0001336528", "Pershing Square Capital"); show("0001649339", "Scion")
seen = {"0001336528", "0001649339"}
for q in ("PERSHING SQUARE", "SCION ASSET", "SCION CAPITAL"):
    for r in s.sec_name_search(q, 60):
        if r["cik"] not in seen and r["name"].upper().startswith(q):
            seen.add(r["cik"]); show(r["cik"], r["name"])
# the notice (13F-NT) names the manager that reports the holdings
sub, _ = submissions("0001336528"); r = sub["filings"]["recent"]
for form, acc, d in zip(r["form"], r["accessionNumber"], r["filingDate"]):
    if form.startswith("13F-NT"):
        t, _ = get_text(f"{s.SEC}/Archives/edgar/data/1336528/{acc.replace('-', '')}/primary_doc.xml", ttl="forever")
        print("CHECK NOTICE", d, re.findall(r"<(?:\w+:)?(?:name|cik|form13FFileNumber|reportType)>([^<]+)", t)); break

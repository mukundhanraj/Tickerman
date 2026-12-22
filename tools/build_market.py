"""Build data/market.json (screener, peers, earnings calendar) and data/superinvestors_book.json (famous investors'
13F holdings) ahead of time, so the hosted website never waits for them. The nightly GitHub Action runs this.

    GAINS_CONTACT_EMAIL=you@example.com python3 tools/build_market.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.registry import load_sources  # noqa: E402

load_sources()
from sources import market, smartmoney  # noqa: E402

t0 = time.time()
only = sys.argv[1:] or ["market", "investors", "politicians", "stakes", "cusips"]
if "market" in only:
    t = market.build_table(lambda s: print("market:", s, flush=True))
    (ROOT / "data" / "market.json").write_text(json.dumps(t, separators=(",", ":")), encoding="utf-8")
    print(f"market.json: {len(t['rows'])} companies, {sum(1 for r in t['rows'] if r.get('price'))} with prices")
if "investors" in only:
    b = smartmoney.build_book(lambda s: print("investors:", s, flush=True))
    (ROOT / "data" / "superinvestors_book.json").write_text(json.dumps(b, separators=(",", ":")), encoding="utf-8")
    print(f"superinvestors_book.json: {len(b['investors'])} investors")
if "politicians" in only:
    try:
        p = smartmoney.build_politicians(lambda s: print("politicians:", s, flush=True))
        (ROOT / "data" / "politicians.json").write_text(json.dumps(p, separators=(",", ":")), encoding="utf-8")
        print(f"politicians.json: {len(p['filings'])} House reports, {p['readable']} read")
    except Exception as exc:  # keep the other files even if the House site is down
        print("politicians failed:", exc)
print(f"done in {time.time() - t0:.0f}s")
if "stakes" in only:
    from sources import stakes
    try:
        sb = stakes.build_book(lambda s: print("stakes:", s, flush=True))
        (ROOT / "data" / "stakes_book.json").write_text(json.dumps(sb, separators=(",", ":")), encoding="utf-8")
        print(f"stakes_book.json: {len(sb['investors'])} companies and VC firms")
    except Exception as exc:
        print("stakes book failed:", exc)
    try:
        vc = stakes.build_vc(lambda s: print("vc:", s, flush=True))
        (ROOT / "data" / "vc_portfolios.json").write_text(json.dumps(vc, separators=(",", ":")), encoding="utf-8")
        print(f"vc_portfolios.json: {len(vc['firms'])} firms")
    except Exception as exc:
        print("vc portfolios failed:", exc)
if "cusips" in only:
    from sources import cusips
    try:
        names = {}
        for f in ("superinvestors_book.json", "stakes_book.json"):
            for i in json.loads((ROOT / "data" / f).read_text(encoding="utf-8"))["investors"]:
                names.update({c: h[0] for part in ("holdings", "sold") for c, h in i.get(part, {}).items()})
        ct = cusips.build(names)
        cusips.FILE.write_text(json.dumps(ct, separators=(",", ":")), encoding="utf-8")
    except Exception as exc:
        print("cusips failed:", exc)

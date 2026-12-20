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
only = sys.argv[1:] or ["market", "investors"]
if "market" in only:
    t = market.build_table(lambda s: print("market:", s, flush=True))
    (ROOT / "data" / "market.json").write_text(json.dumps(t, separators=(",", ":")), encoding="utf-8")
    print(f"market.json: {len(t['rows'])} companies, {sum(1 for r in t['rows'] if r.get('price'))} with prices")
if "investors" in only:
    b = smartmoney.build_book(lambda s: print("investors:", s, flush=True))
    (ROOT / "data" / "superinvestors_book.json").write_text(json.dumps(b, separators=(",", ":")), encoding="utf-8")
    print(f"superinvestors_book.json: {len(b['investors'])} investors")
print(f"done in {time.time() - t0:.0f}s")

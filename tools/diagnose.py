"""Calls live data sources from a GitHub runner and prints short summaries, to check parsing against real responses.
Run by the "Diagnose sources" workflow (cloud Claude sessions can't reach most of these hosts). Edit freely.
Optional keys come from repository secrets of the same names; they are never printed."""
import json
import sys
import traceback
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from core.registry import load_sources, ROUTES  # noqa: E402
load_sources()
print("keys set:", {k: bool(getattr(config, k)) for k in ("FMP_KEY", "FINNHUB_KEY", "ALPHAVANTAGE_KEY", "FRED_KEY")})


def show(name, **kw):
    print(f"===== {name} {kw}")
    try:
        print(json.dumps(ROUTES[name]["fn"](**kw), default=str)[:2500])
    except Exception:
        traceback.print_exc()


for t in ("LLY",):
    show("stock/analyst", ticker=t)
if config.FMP_KEY:  # which FMP endpoints the free plan allows for LLY, with FMP's exact message (key not printed)
    for path, extra in (("price-target-consensus", ""), ("grades-consensus", ""), ("analyst-estimates", "&period=annual&limit=3"),
                        ("quote", ""), ("profile", "")):
        url = f"https://financialmodelingprep.com/stable/{path}?symbol=LLY{extra}&apikey={config.FMP_KEY}"
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                print("FMP", path, r.status, r.read()[:200])
        except urllib.error.HTTPError as e:
            print("FMP", path, e.code, e.read()[:300])
if config.ALPHAVANTAGE_KEY:  # raw replies, spaced out (free plan: 1 a second, 25 a day)
    import time
    for fn in ("OVERVIEW", "EARNINGS_ESTIMATES"):
        time.sleep(2)
        try:
            with urllib.request.urlopen(f"https://www.alphavantage.co/query?function={fn}&symbol=IBM&apikey={config.ALPHAVANTAGE_KEY}", timeout=30) as r:
                print("AV", fn, r.read()[:700])
        except urllib.error.HTTPError as e:
            print("AV", fn, e.code, e.read()[:300])

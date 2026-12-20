"""Calls live data sources from a GitHub runner and prints short summaries, to check parsing against real responses.
Run by the "Diagnose sources" workflow (cloud Claude sessions can't reach most of these hosts). Edit freely."""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.registry import load_sources, ROUTES  # noqa: E402
load_sources()


def show(name, **kw):
    print(f"===== {name} {kw}")
    try:
        out = ROUTES[name]["fn"](**kw)
        print(json.dumps(out, default=str)[:1500])
    except Exception:
        traceback.print_exc()


from sources import research  # noqa: E402
for fn in (research._fomc, research._bls):
    print(f"===== {fn.__name__}")
    try:
        got = fn()
        print(len(got), got[:6])
    except Exception:
        traceback.print_exc()

show("calendar/economy")
show("stock/news", ticker="NVDA", limit="5")
show("markets/overview", group="Crypto")
show("markets/overview", group="Forex")
show("markets/yield-curve")
show("stock/technicals", ticker="AAPL", days="3")
show("quant/analysis", tickers="AAPL,MSFT", years="1")
show("stock/analyst", ticker="AAPL")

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
for fn in (research._fomc, research._bls, research._bls_pages):
    print(f"===== {fn.__name__}")
    try:
        got = fn()
        print(len(got), [g for g in got if g['date'] >= '2026-12-20'][:8])
    except Exception:
        traceback.print_exc()

from core.http import get_text  # noqa: E402
ics, _ = get_text("https://www.bls.gov/schedule/news_release/bls.ics", ttl=0)
import re  # noqa: E402
ds = sorted(re.findall(r"DTSTART[^:]*:(\d{8})", ics))
print("BLS ics events", len(ds), "first", ds[:1], "last", ds[-3:], "head", ics[:300])
for u in ("https://www.bls.gov/schedule/2027_sched_list.htm", "https://www.bls.gov/schedule/news_release/cpi.htm"):
    try:
        t, _ = get_text(u, ttl=0)
        print("=====", u, len(t), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))[:1500])
    except Exception as exc:
        print("=====", u, "failed", exc)
for sid in ("DGS2", "DGS1MO"):
    try:
        t, _ = get_text("https://fred.stlouisfed.org/graph/fredgraph.csv", ttl=0, params={"id": sid})
        print("FRED", sid, len(t), t[:80].replace("\n", " | "), "...", t[-60:].replace("\n", " | "))
    except Exception as exc:
        print("FRED", sid, "failed", exc)
show("calendar/economy")
show("stock/news", ticker="NVDA", limit="5")
show("markets/overview", group="Crypto")
show("markets/overview", group="Forex")
show("markets/yield-curve")
show("stock/technicals", ticker="AAPL", days="3")
show("prices/history", ticker="AAPL", range="1m")
show("quant/analysis", tickers="AAPL,MSFT", years="1")
show("stock/analyst", ticker="AAPL")

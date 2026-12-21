"""Diagnose: live check of the analyst route (Finnhub + Alpha Vantage). Safe to rewrite."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import registry  # noqa: E402

print("FINNHUB_API_KEY set:", bool(os.environ.get("FINNHUB_API_KEY")))
print("ALPHAVANTAGE_API_KEY set:", bool(os.environ.get("ALPHAVANTAGE_API_KEY")))
registry.load_sources()
for t in ("LLY", "AAPL"):
    try:
        out = registry.ROUTES["stock/analyst"]["fn"](ticker=t)
        txt = json.dumps(out, default=str)
        print(t, txt[:1500])
    except Exception as exc:
        print(t, "ERROR", str(exc)[:300])

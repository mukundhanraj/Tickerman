import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import registry
registry.load_sources()
from sources import cusips, financials
b = json.load(open("data/stakes_book.json", encoding="utf-8"))
names = {c: h[0] for i in b["investors"] for c, h in i["holdings"].items()}
m = cusips.build(names)
print("MAP", json.dumps(m, separators=(",", ":")))
for c, n in names.items(): print("ROW", c, n, "->", m.get(c))
for t in sorted(set(m.values())):
    try: f = financials.load(t); print("PAGE", t, f.get("name"), len(f.get("annual") or []))
    except Exception as e: print("PAGE", t, "ERROR", str(e)[:150])

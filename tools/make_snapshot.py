"""Write web/snapshot.json: the parts of the app that come from hand-checked files, for the online preview
(which cannot reach live APIs). Run: python3 tools/make_snapshot.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.registry import load_sources  # noqa: E402

R = load_sources()
snap = {}


def put(path, **params):
    q = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    snap[f"{path}?{q}" if q else path] = R[path]["fn"](**params)


put("money/technologies")
put("funds/list")
put("etfs/list")
put("consumer/india-upi")
for c in ("USA", "IND"):
    put("country/headlines", country=c)
for c in ("USA", "IND", "_ANY"):
    put("country/profile", country=c)
(ROOT / "web" / "snapshot.json").write_text(json.dumps(snap, default=str), encoding="utf-8")
print(f"wrote {len(snap)} entries")

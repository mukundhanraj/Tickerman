"""CUSIP -> ticker, so 13F holdings (which carry a CUSIP and a shortened name, never a ticker) can link to stock pages.

The SEC's fails-to-deliver files list CUSIP and symbol side by side. A holding missing from them (e.g. a very new
listing) is matched on its name, and only when the whole name is the same: a wrong link is worse than none.
Built nightly into data/cusip_tickers.json. Only tickers on the SEC's company list are kept, since stock pages need one.
"""
import io
import json
import re
import zipfile

import config
from core.http import fetch

FILE = config.DATA_DIR / "cusip_tickers.json"


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _plain(symbol):
    return re.sub(r"[^A-Z0-9]", "", symbol.upper())


def build(names, months=6, progress=print):
    """names: {cusip: name on the 13F}. Returns {cusip: ticker}, keeping earlier answers the SEC files no longer show."""
    from sources import officials, sec_edgar
    from sources.shorts import _ftd_files
    listed = sec_edgar._tickers()
    by_symbol, by_name = {}, {}
    for r in listed:
        by_symbol.setdefault(_plain(r["ticker"]), r["ticker"])
        by_name.setdefault(" ".join(officials._tokens(r["title"])), r["ticker"])
    found = {}
    for name in _ftd_files(months):  # newest first, so a renamed ticker keeps its newest symbol
        if len(found) == len(names):
            break
        try:
            content, _ = fetch(f"https://www.sec.gov/files/data/fails-deliver-data/{name}.zip", ttl="daily")
            z = zipfile.ZipFile(io.BytesIO(content))
        except Exception:
            continue  # not published yet
        latest = {}
        for inner in z.namelist():
            for raw in z.read(inner).decode("latin-1").splitlines():
                p = raw.split("|")
                if len(p) >= 6 and p[1] in names and p[1] not in found and p[0] >= latest.get(p[1], ("",))[0]:
                    latest[p[1]] = (p[0], p[2])
        found.update({c: sym for c, (_, sym) in latest.items()})
    old, out = load(), {}
    for cusip, name in names.items():
        ticker = (by_symbol.get(_plain(found[cusip])) if cusip in found else
                  old.get(cusip) or by_name.get(" ".join(officials._tokens(name)) or None))
        if ticker:
            out[cusip] = ticker
    progress(f"cusips: {len(found)} of {len(names)} in the SEC files, {len(out)} linked to a ticker")
    return out

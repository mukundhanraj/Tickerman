"""Executive-branch stock trades: OGE Form 278-T periodic transaction reports.

Two public sources, both read by the nightly job (cloud sessions can't reach them):
- The White House disclosures page (whitehouse.gov/disclosures) links the President's and Vice President's reports.
- OGE's "PAS Index" (extapps2.oge.gov/201/Presiden.nsf) lists cabinet members' and other senior officials' reports.

Reports come in two shapes: typed reports filed through Integrity.gov (clean text, often with "(TICKER)"), and the
President's scanned broker statements (OCR text, so words are garbled: "ourchaso" is a purchase). Names without a
ticker are matched to the SEC company list. Amounts are the legal value ranges.
"""
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date, timedelta

from core.http import fetch, get_text

OGE = "https://extapps2.oge.gov/201/Presiden.nsf"
WH = "https://www.whitehouse.gov/disclosures/"
YEARS_BACK = 2
OCR_V = 2  # bump to re-read reports that came out empty after an OCR change

LOWS = [1001, 15001, 50001, 100001, 250001, 500001, 1000001, 5000001, 25000001, 50000001]
HIGHS = [15000, 50000, 100000, 250000, 500000, 1000000, 5000000, 25000000, 50000000]


# ---------- listing reports ----------

def _date_from(text):
    """A report date from a file name or link text: 06.25.2026, 2.26.26, 0.6.25.26, 12/30/2025."""
    for m in re.finditer(r"(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})(?!\d)", text):
        mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y += 2000 if y < 100 else 0
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            continue
    m = re.search(r"0\.(\d{1,2})\.(\d{1,2})\.(\d{2})", text)  # "0.6.25.26" typo on whitehouse.gov
    if m:
        try:
            return date(2000 + int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
        except ValueError:
            pass
    return ""


def whitehouse_reports():
    page, _ = get_text(WH, ttl="daily")
    out, seen = [], set()
    for url in re.findall(r"href=[\"'](https://www\.whitehouse\.gov/wp-content/uploads/[^\"']+\.pdf)", page, re.I):
        if url in seen or "Periodic-Transaction" not in url:
            continue
        seen.add(url)
        name = url.rsplit("/", 1)[-1]
        if "Vice-President" in name:
            member, role = "JD Vance", "Vice President"
        elif "President" in name:
            member, role = "Donald J. Trump", "President of the United States"
        else:
            continue
        filed = _date_from(name.replace("-", " ")) or ""
        if not filed:
            m = re.search(r"/uploads/(\d{4})/(\d{2})/", url)
            filed = f"{m.group(1)}-{m.group(2)}-01" if m else ""
        out.append({"member": member, "role": role, "filed": filed, "url": url, "doc": name[:-4]})
    return out


def _view(params):
    q = "&".join(f"{k}={v}" if v != "" else k for k, v in params.items())
    content, _ = fetch(f"{OGE}/PAS+Index?ReadViewEntries&outputformat=JSON&{q}", ttl="daily")
    return json.loads(content.decode("utf-8", "replace"), strict=False)


def _text(entry):
    for c in entry.get("entrydata") or []:
        t = c.get("text") or {}
        if t:
            return list(t.values())[0]
    return ""


def oge_reports(progress=lambda s: None):
    cats = (_view({"Count": 500, "CollapseView": ""}).get("viewentry") or [])
    out = []
    for i, c in enumerate(cats):
        title = _text(c)
        pos = c.get("@position")
        if not title or not pos:
            continue
        if i % 40 == 0:
            progress(f"OGE officials: {i}/{len(cats)}")
        parts = [p.strip() for p in title.split(",")]
        member = " ".join(parts[1:2] + parts[:1]) if len(parts) > 1 else parts[0]
        role = ", ".join(reversed(parts[2:])) if len(parts) > 2 else ""
        try:
            kids = _view({"Start": pos, "Expand": pos, "Count": 80}).get("viewentry") or []
        except Exception:
            continue
        for k in kids:
            if not str(k.get("@position", "")).startswith(pos + "."):
                continue
            raw = html.unescape(_text(k))
            m = re.search(r"href='([^']+\.pdf)'[^>]*>(?:<img[^>]*>)?([^<]*)", raw, re.I)
            if not m or "278 Transaction" not in m.group(2):
                continue
            path = m.group(1)
            url = "https://extapps2.oge.gov" + path.replace(" ", "%20")
            filed = _date_from(m.group(2)) or _date_from(path)
            out.append({"member": member, "role": role, "filed": filed, "url": url,
                        "doc": path.rsplit("/", 1)[-1][:-4]})
    return out


# ---------- reading a report ----------

def _pages(data, ocr=True):
    """Text per page. Some of the President's reports are image-only scans: when tesseract and pdftoppm are installed
    (the nightly Action installs them, free) those pages are OCR'd."""
    import io
    import pypdf  # installed in the nightly Action
    pages = [(p.extract_text() or "").replace("\x00", "") for p in pypdf.PdfReader(io.BytesIO(data)).pages]
    blank = [i for i, t in enumerate(pages) if len(re.sub(r"\s", "", t)) < 40]
    if not (ocr and blank and shutil.which("tesseract") and shutil.which("pdftoppm")):
        return pages
    with tempfile.TemporaryDirectory() as tmp:
        pdf = os.path.join(tmp, "r.pdf")
        with open(pdf, "wb") as fh:
            fh.write(data)
        for i in blank:
            base = os.path.join(tmp, f"p{i}")
            try:
                subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-singlefile", "-f", str(i + 1), "-l", str(i + 1),
                                pdf, base], check=True, timeout=90, capture_output=True)
                out = subprocess.run(["tesseract", base + ".png", "stdout", "--psm", "4"], check=True, timeout=120,
                                     capture_output=True)
                pages[i] = out.stdout.decode("utf-8", "replace")
            except Exception:
                pass
    return pages


def _num(s):
    d = re.sub(r"[^\d]", "", s.replace("S", "5").replace("O", "0").replace("o", "0"))
    return int(d) if d else None


def _bracket(lo, hi, over=False):
    """Snap an OCR'd amount to the legal 278 ranges; None when it can't be trusted."""
    if over and lo:
        return f"Over ${lo:,}"
    if lo in LOWS:
        i = LOWS.index(lo)
        if i < len(HIGHS):
            return f"${lo:,} - ${HIGHS[i]:,}"
        return f"Over ${lo - 1:,}"
    if hi in HIGHS:
        i = HIGHS.index(hi)
        return f"${LOWS[i]:,} - ${hi:,}"
    return ""


AMOUNT = re.compile(r"(Over\s*\$?\s?([\d][\d ,.]*))|([\$S]\s?\d[\d ,.]*?)\s*[-•·–~]+\s*([\$S5]?\s?\d[\d ,.]*\d)")


def _amount(s):
    m = AMOUNT.search(s)
    if not m:
        return ""
    if m.group(1):
        return _bracket(_num(m.group(2)), None, over=True)
    return _bracket(_num(m.group(3)), _num(m.group(4)))


def _kind(word):
    w = word.lower()
    if re.search(r"exch", w):
        return "Exchange"
    if re.search(r"s[aeo][l1i]|5al|sa[l1]e|^so[el]$", w):
        return "Sale (partial)" if "partial" in w else "Sell"
    if re.search(r"rch|rcb|rcn|urc|has|cha|n:h|chas|haso|ase$|aso$|cniso|purch", w) or len(w) >= 6:
        return "Buy"
    return ""


ROW = re.compile(r"^\s*(\d{1,3})\s+(.{3,240})\s+([A-Za-z:'\-]\S{2,13}(?:\s\(partial\))?)\s+[·.]?(\d{1,2}/\d{1,2}/?\d{2,5})\b(.*)$")
TYPED = re.compile(r"(?m)^(\d{1,3}) (.+?) (Purchase|Sale \([Pp]artial\)|Sale|Exchange) (\d{2}/\d{2}/\d{4}) (?:Yes|No) "
                   r"(Over \$[\d,]+|\$[\d,]+ -\s*\$[\d,]+|\$[\d,]+)")
BOND = re.compile(r"%|\bNT\b|\bNTS\b|\bBD\b|\bBOND|\bTREAS|\bMUNI|\bPERP\b|\bDUE\b|\bCOUPON|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\bREV\b|\bGO\b", re.I)


def _iso(s):
    m = re.match(r"(\d{1,2})/(\d{1,2})/?(\d{2,5})$", s)
    if not m:
        return ""
    mo, d, y = m.groups()
    if len(y) in (3, 5) or (len(y) == 4 and not y.startswith("20")):  # OCR read "28/2025" as "2812025"
        y = y[-2:]
    y = int(y) + (2000 if len(y) <= 2 else 0)
    try:
        return date(y, int(mo), int(d)).isoformat()
    except ValueError:
        return ""


def parse_278t(pages):
    """Trades from a 278-T: [{ticker, asset, asset_type, type, traded, amount}]."""
    text = "\n".join(pages)
    out = []
    if "Integrity.gov" in text or TYPED.search(re.sub(r"-\n\$", "- $", text)):
        joined = re.sub(r"-\n\$", "- $", text)
        for m in TYPED.finditer(joined):
            desc = m.group(2).replace("See Endnote", "").strip()
            kind = {"Purchase": "Buy", "Sale": "Sell", "Exchange": "Exchange"}.get(m.group(3), "Sell (partial)")
            out.append({"asset": desc, "type": kind, "traded": _iso(m.group(4)), "amount": m.group(5)})
        return _resolve(out)
    for page in pages:
        rows, amounts = [], []
        for line in page.splitlines():
            m = ROW.match(line)
            if m:
                kind = _kind(m.group(3))
                if not kind:
                    continue
                rows.append({"asset": m.group(2).strip(), "type": kind, "traded": _iso(m.group(4)),
                             "amount": _amount(m.group(5))})
            elif AMOUNT.search(line) and len(line) >= 60 and re.match(r"^\W{0,3}\S{1,3}\s", line):
                loose = _loose_row(line)  # OCR without clean slashes: "...5% DUE 02/15/31 sole 6/2026 Yes | $500,001 - ..."
                if loose:
                    rows.append(loose)
            elif AMOUNT.search(line) and len(line) < 60 and re.match(r"^\s*(Y|V|N)\S{0,3}\s", line + " "):
                amounts.append(_amount(line))
        missing = [r for r in rows if not r["amount"]]
        if missing and len(missing) == len(amounts):  # the scan put the amounts in a separate column block
            for r, a in zip(missing, amounts):
                r["amount"] = a
        out += rows
    return _resolve(out)


def _loose_row(line):
    m = AMOUNT.search(line)
    amount = _amount(line[m.start():])
    head = re.sub(r"[|_\[\]]", " ", line[:m.start()])
    head = re.sub(r"\b(Yes|No|Yos|Vos|Ves|Nos)\W*$", "", head.strip(), flags=re.I).strip()
    toks = head.split()
    if len(toks) < 4:
        return None
    traded, kind = "", ""
    if re.search(r"\d{3,}", toks[-1]) and not re.search(r"%", toks[-1]):
        traded = _iso(toks[-1].strip(".,")) or ""
        toks = toks[:-1]
    if toks and _kind(toks[-1]) and not re.search(r"\d", toks[-1]) and len(toks[-1]) <= 12:
        kind = _kind(toks[-1]) if re.search(r"s[aeo][l1ie]|sol|soe|rch|urc|has|cha", toks[-1], re.I) else ""
        if kind:
            toks = toks[:-1]
    desc = " ".join(toks[1:]) if re.fullmatch(r"\W*\w{1,3}\W*", toks[0]) else " ".join(toks)
    if not kind:
        kind = "Trade"  # the buy/sell word was unreadable
    return {"asset": desc.strip(" -"), "type": kind, "traded": traded, "amount": amount}


# ---------- names -> tickers ----------

ABBR = {"FINL": "FINANCIAL", "NATL": "NATIONAL", "SVCS": "SERVICES", "SVC": "SERVICE", "RESH": "RESEARCH", "SYS": "SYSTEMS",
        "PMTS": "PAYMENTS", "INTL": "INTERNATIONAL", "MGMT": "MANAGEMENT", "HLDGS": "HOLDINGS", "COS": "COMPANIES",
        "ASSOC": "ASSOCIATES", "LABS": "LABORATORIES", "LAB": "LABORATORIES", "PPTYS": "PROPERTIES", "TECHNOLOGY": "TECHNOLOGIES",
        "TECH": "TECHNOLOGIES", "PHARMACEUTICAL": "PHARMACEUTICALS", "COMMUNICATION": "COMMUNICATIONS", "ENTMT": "ENTERTAINMENT",
        "INDS": "INDUSTRIES", "MATLS": "MATERIALS", "SOLUTION": "SOLUTIONS", "BK": "BANK", "AMER": "AMERICA", "&": "AND",
        "MTRS": "MOTORS", "COINC": "INC", "PTS": "PARTS", "INTERNTNL": "INTERNATIONAL", "RUBR": "RUBBER", "MTG": "MORTGAGE", "TR": "TRUST", "ENGR": "ENGINEERING", "DEV": "DEVELOPMENT", "CTLS": "CONTROLS", "INSTRS": "INSTRUMENTS",
        "SCIENTIFC": "SCIENTIFIC", "BANCORPORATION": "BANCORP", "RLTY": "REALTY", "ELEC": "ELECTRIC", "INVTS": "INVESTMENTS"}
DROP = set("""INC INCORPORATED CORP CORPORATION CO COMPANY LTD LIMITED PLC HOLDINGS HOLDING GROUP THE COM NEW CL CLASS A B C
CAP STK SHS SH ORD ADR ADS SPONSORED SPON NV N V SA AG LP LLC L P DEL DE REIT COMMON STOCK SHARES PAR VALUE AND""".split())


def _tokens(name):
    s = re.sub(r"[^A-Z0-9& ]+", " ", name.upper().replace("'", ""))
    s = re.sub(r"(?<=[A-Z]{3})(INCORPORATED|INC|CORP|COINC)\b", r" \1", s)  # OCR glued the suffix on: "INTELCORP"
    s = s.replace("&", " & ")
    out = []
    for t in s.split():
        t = ABBR.get(t, t)
        if t not in DROP:
            out.append(t)
    return out


_index = {}


def _build_index():
    if _index:
        return _index
    from sources import supplychain
    spaced, squashed = {}, {}
    for row in supplychain._tickers():
        toks = _tokens(row["title"])
        if not toks:
            continue
        for key in (" ".join(toks), " ".join(sorted(toks))):
            spaced.setdefault(key, row["ticker"])
        sq = "".join(toks)
        if len(sq) >= 5:
            squashed.setdefault(sq, row["ticker"])
    by_letter = {}
    for key in spaced:
        by_letter.setdefault(key[:1], []).append(key)
    _index.update(spaced=spaced, squashed=squashed, by_letter=by_letter)
    return _index


def match(name):
    from sources.supplychain import STOP
    """Best SEC ticker for a brokerage-style security name, or ''."""
    if BOND.search(name):
        return ""
    idx = _build_index()
    toks = _tokens(name)
    for cut in range(0, min(3, max(len(toks) - 1, 0)) + 1):
        t = toks[:len(toks) - cut] if cut else toks
        if not t:
            break
        for key in (" ".join(t), " ".join(sorted(t))):
            if key in idx["spaced"] and (len(t) > 1 or (not cut and len(key) >= 3) or (len(key) >= 5 and key.lower() not in STOP)):
                return idx["spaced"][key]
    head = toks[:-1] if len(toks) >= 3 and len(toks[-1]) <= 3 else toks  # drop OCR junk at the end
    if len(head) >= 2:  # "PHILIP MORRIS" -> "PHILIP MORRIS INTERNATIONAL"
        key = " ".join(head)
        for k in idx["by_letter"].get(key[:1], []):
            if k.startswith(key + " ") or k == key:
                return idx["spaced"][k]
    from sources.supplychain import ALIASES
    alias = ALIASES.get(" ".join(toks).lower()) or ALIASES.get(" ".join(toks[:1]).lower() if len(toks) <= 2 else "")
    if alias:
        return alias
    sq = "".join(toks)
    for n in range(len(sq), 5, -1):  # OCR glued words together: "DATADOGINCCLACOM"
        if sq[:n] in idx["squashed"]:
            return idx["squashed"][sq[:n]]
    # OCR misread letters ("STEPSlONE", "INTUmVE SURGICAL"): closest name starting with the same letter
    key = " ".join(toks)
    if len(key) >= 8:
        import difflib
        near = difflib.get_close_matches(key, idx["by_letter"].get(key[:1], []), n=1, cutoff=0.86)
        if near:
            return idx["spaced"][near[0]]
    return ""


def _resolve(trades):
    out = []
    for t in trades:
        m = re.search(r"\(([A-Z][A-Z.\-]{0,6})\)", t["asset"])
        ticker = m.group(1) if m else ""
        if not ticker:
            try:
                ticker = match(t["asset"])
            except Exception:
                ticker = ""
        kind = "Bond" if BOND.search(t["asset"]) else ("ST" if ticker else "")
        out.append({"ticker": ticker, "asset": re.sub(r"\s+", " ", t["asset"])[:90], "asset_type": kind,
                    "type": t["type"], "traded": t["traded"], "notified": "", "amount": t["amount"]})
    return out


# ---------- nightly build ----------

def build(prev, progress=print):
    """Executive-branch filings for data/politicians.json. prev maps url -> an earlier night's filing (reused as is)."""
    since = date(date.today().year - YEARS_BACK, 1, 1).isoformat()
    reports = []
    for name, fn in (("White House", whitehouse_reports), ("OGE", lambda: oge_reports(progress))):
        try:
            got = fn()
            progress(f"{name}: {len(got)} transaction reports listed")
            reports += got
        except Exception as exc:
            progress(f"{name} list failed: {exc}")
    out, seen = [], set()
    for r in reports:
        if r["url"] in seen or (r["filed"] and r["filed"] < since):
            continue
        seen.add(r["url"])
        old = prev.get(r["url"])
        if old is not None and old.get("chamber") == "Executive" and (old.get("readable") or old.get("ocr_v", 0) >= OCR_V):
            out.append(old)
            continue
        try:
            data, _ = fetch(r["url"], ttl="forever")
            trades = parse_278t(_pages(data))
            if r["filed"]:  # OCR can garble dates: keep only plausible ones
                lo = (date.fromisoformat(r["filed"]) - timedelta(days=400)).isoformat()
                for t in trades:
                    if t["traded"] and not (lo <= t["traded"] <= r["filed"]):
                        t["traded"] = ""
        except Exception as exc:
            progress(f"Couldn't read {r['doc']}: {exc}")
            trades = []
        out.append(dict(r, chamber="Executive", district="", year=int((r["filed"] or "0")[:4] or 0),
                        trades=trades, readable=bool(trades), source="OGE Form 278-T",
                        ocr_v=OCR_V if shutil.which("tesseract") else 0))
    progress(f"Executive branch: {len(out)} reports, {sum(len(f['trades']) for f in out)} trades")
    return out

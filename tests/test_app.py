"""End-to-end check without internet: every API route against fixtures, then every page in a real browser.

    python3 tests/test_app.py            (needs Playwright for the browser part; skipped if missing)
"""
import io
import json
import os
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["GAINS_CACHE_DIR"] = tempfile.mkdtemp()
os.environ["GAINS_PORT"] = "8765"

import fixtures  # noqa: E402


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(req, timeout=None):
    url = req.full_url if hasattr(req, "full_url") else req
    data = fixtures.route(url, getattr(req, "data", None))
    return FakeResp(data.encode() if isinstance(data, str) else data)


urllib.request.urlopen = fake_urlopen
import app  # noqa: E402

CALLS = [
    ("sec/latest", {"form": "8-K"}), ("sec/latest", {"form": "10-K"}), ("sec/ipos", {}), ("sec/company", {"q": "AAPL"}),
    ("sec/search", {"q": "app"}), ("sec/fundamentals", {"q": "AAPL"}), ("sec/insiders", {"q": "AAPL"}), ("sec/insiders", {}), ("sec/insiders", {"count": "60"}), ("sec/latest", {"form": "4", "count": "33"}),
    ("funds/list", {}), ("funds/search", {"q": "tiger"}), ("funds/holdings", {"cik": "0000102909"}), ("funds/history", {"cik": "0000102909"}),
    ("funds/who-owns", {"q": "NVIDIA"}), ("etfs/list", {}), ("etfs/holdings", {"ticker": "SPY"}),
    ("country/us", {}), ("fred/series", {"id": "UNRATE", "transform": "yoy"}), ("worldbank/countries", {}), ("worldbank/indicators", {"country": "IND"}),
    ("imf/outlook", {"country": "IND"}), ("country/profile", {"country": "IND"}), ("country/headlines", {"country": "USA"}),
    ("gov/us-decisions", {"kind": "executive"}), ("gov/feeds", {"country": "IND"}), ("consumer/us", {}), ("consumer/india-upi", {}),
    ("money/technologies", {}), ("money/us-spending-trend", {"tech": "quantum"}), ("money/us-top-awards", {"tech": "quantum"}),
    ("money/upcoming-grants", {"tech": "quantum"}), ("ai/status", {}),
    ("prices/history", {"ticker": "AAPL", "range": "1y"}), ("prices/history", {"ticker": "AAPL", "range": "max"}), ("prices/quotes", {"tickers": "AAPL,MSFT"}),
    ("stock/financials", {"ticker": "AAPL"}), ("stock/overview", {"ticker": "AAPL"}), ("stock/events", {"ticker": "AAPL"}),
    ("stock/event-text", {"url": "https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/8k.htm"}),
    ("stock/shorts", {"ticker": "AAPL"}), ("stock/stakes", {"ticker": "AAPL"}), ("stock/investors", {"ticker": "AAPL"}),
    ("smart/investors", {}), ("smart/investor", {"cik": "0000102909"}), ("politicians/recent", {"limit": "5"}), ("stock/politicians", {"ticker": "AAPL", "scan": "5"}),
    ("market/status", {}), ("screener/table", {}), ("calendar/earnings", {"week": "2026-12-14"}),
    ("portfolio/analysis", {"holdings": "AAPL:10,MSFT:5,BADTICKER:1"}), ("supply/chain", {"ticker": "AAPL"}),
    ("supply/momentum", {"tickers": "MSFT,NVDA"}),
    ("markets/overview", {"group": "Crypto"}), ("markets/yield-curve", {}), ("stock/technicals", {"ticker": "AAPL"}),
    ("quant/analysis", {"tickers": "AAPL,MSFT"}), ("stock/news", {"ticker": "AAPL"}), ("stock/analyst", {"ticker": "AAPL"}),
    ("calendar/economy", {}), ("politicians/list", {}), ("politicians/list", {"q": "pel"}), ("stakes/overview", {}), ("stakes/company", {"q": "Anthropic"}), ("stakes/ipo-watch", {}),
]


def check_encoding():
    """Windows reads files as cp1252 unless told otherwise, which garbles dashes and minus signs."""
    import re as _re
    bad = 0
    for f in list((ROOT / "sources").glob("*.py")) + [ROOT / "app.py", ROOT / "config.py", ROOT / "tools" / "make_snapshot.py"]:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if _re.search(r"\.(read_text|write_text)\(", line) and "encoding=" not in line:
                print(f"FAIL encoding: {f.name}:{n} reads/writes text without encoding='utf-8'")
                bad += 1
    return bad


def prepare_v2():
    """Build the market table and the famous-investor book up front (in real use they build in the background)."""
    from pathlib import Path as _P
    from sources import market, smartmoney
    check_people()
    nowhere = _P(tempfile.mkdtemp()) / "none.json"   # ignore the real nightly files committed in data/
    market.MARKET_FILE = smartmoney.BOOK_PREBUILT = smartmoney.POLITICIANS_PREBUILT = nowhere
    smartmoney.INVESTORS = [{"name": "Vanguard", "firm": "Vanguard Group", "search": "VANGUARD", "cik": "0000102909"}]
    market.table(wait=True)
    smartmoney.book(wait=True)


def check_market_figures(scr):
    """A proxy statement's mis-scaled net income, revenue beyond contracts, and the share count behind the market cap."""
    from sources import financials, market
    r = next(r for r in market.table()["rows"] if r["ticker"] == "PEER5")
    assert (r["net_income"], r["net_income_prev"]) == (1.5e9, 1.4e9), r
    assert r["revenue"] == 11e9 and r["revenue_prev"] == 11e9, r
    assert r["shares_out"] == 480e6 and r["market_cap"] == 480e6 * r["price"], r
    f = market.share_count
    assert f([480e6], 500e6, 500e6) == 480e6
    assert f([700e6], 716.4, 716e6) == 700e6, "the average count was filed in millions"
    assert f([6.1e9], 6.1e6, 6.0e6) == 6.0e6, "the cover count is 1,000 times too high"
    assert f([1e9, 1e8], 1e8, 1e8) == 1e9, "a 10-for-1 split since the annual report"
    assert f([317e6, 636e6], 643e6, 642e6) == 317e6, "a 1-for-2 reverse split since the annual report"
    assert f([252e6, 244e6], 813e6, 817e6) == 817e6, "the covers count one of two share classes"
    assert f(None, 500e6, 500e6) == 500e6 and f(None, 500e6, None) is None and f(None, 500e6, 500) is None and f(None, 5e5, 500e6) == 500e6
    annual = lambda v: {"units": {"USD": [{"start": "2025-05-01", "end": "2026-04-30", "val": v, "form": "10-K", "filed": "2026-06-23"}]}}
    facts = {"us-gaap": {"RevenueFromContractWithCustomerExcludingAssessedTax": annual(2.5e9), "Revenues": annual(11e9)}}
    assert financials.build(facts)[0][-1]["revenue"] == 11e9, "stock page revenue"


def check_account():
    import os as _os
    from core import account
    js = lambda r: json.loads(r[2])
    _os.environ.pop("GOOGLE_CLIENT_ID", None)
    assert js(app.handle("GET", "/api/account/config", ""))["enabled"] is False
    _os.environ["GOOGLE_CLIENT_ID"] = "cid"
    _os.environ["ALLOWED_EMAILS"] = "me@example.com"
    real = account.verify_google
    account.verify_google = lambda c: {"good": "me@example.com", "other": "stranger@example.com"}[c]
    try:
        post = lambda path, body, cookie="", ct="application/json": app.handle("POST", path, "", "", cookie, json.dumps(body).encode(), ct)
        assert post("/api/account/login", {"credential": "other"})[0] == 403, "only allowed emails"
        assert post("/api/account/login", {"credential": "good"}, ct="text/plain")[0] == 415, "JSON only"
        st, _, body, hdrs = post("/api/account/login", {"credential": "good"})
        assert st == 200, body
        cookie = dict(hdrs)["Set-Cookie"].split(";")[0]
        assert js(app.handle("GET", "/api/account/config", "", "", cookie))["email"] == "me@example.com"
        assert app.handle("GET", "/api/account/data", "", "", "tm_session=forged.sig")[0] == 401
        assert post("/api/account/data", {"data": {"gains.watchlist": "[\"AAPL\"]"}}, cookie)[0] == 200
        assert js(app.handle("GET", "/api/account/data", "", "", cookie))["data"]["gains.watchlist"] == "[\"AAPL\"]"
        assert app.handle("POST", "/api/sec/latest", "", "", cookie, b"", "")[0] == 405
    finally:
        account.verify_google = real
        for k in ("GOOGLE_CLIENT_ID", "ALLOWED_EMAILS"):
            _os.environ.pop(k, None)


def check_people():
    """Funds & insiders finds famous investors by person, firm, nickname or alias, without asking the SEC."""
    from sources import sec_13f
    names = lambda q: [r["name"] for r in sec_13f.people_search(q)]
    for q, want in {"steven cohen": "Steve Cohen", "chris hohn": "Chris Hohn", "tci": "Chris Hohn", "gabe plotkin": "Gabe Plotkin",
                    "pat dorsey": "Pat Dorsey", "broad run": "Broad Run", "tom russo": "Tom Russo", "ako capital": "AKO Capital",
                    "tom gaynor": "Tom Gayner", "george soros": "George Soros", "guy spear": "Guy Spier",
                    "leopold aschenbrenner": "Leopold Aschenbrenner", "situational awareness": "Leopold Aschenbrenner",
                    "stanley druckenmiller": "Stanley Druckenmiller", "howard marks": "Howard Marks", "prime cap": "PRIMECAP",
                    "ray dalio": "Ray Dalio", "jefferies": "Jefferies", "chuck royce": "Chuck Royce", "bruce fund": "Bruce Fund",
                    "li lu": "Li Lu"}.items():
        assert any(n.startswith(want) for n in names(q)), (q, names(q))
    assert names("zzzz") == [] and names("") == []
    listed = sec_13f.fund_list()
    ciks = [sec_13f.cik10(c) for f in listed for c in f["ciks"]]
    assert len(ciks) == len(set(ciks)), "a fund is listed twice"
    row = ("<infoTable><nameOfIssuer>X</nameOfIssuer><cusip>{}</cusip><value>{}</value><shrsOrPrnAmt><sshPrnamt>{}</sshPrnamt>"
           "<sshPrnamtType>{}</sshPrnamtType></shrsOrPrnAmt></infoTable>").format
    table = lambda *rows: {r["cusip"]: r["value"] for r in sec_13f.parse_info_table("<t>" + "".join(rows) + "</t>")}
    assert table(row("A", 932781, 3743854, "SH"), row("B", 480104, 6753112, "SH"))["A"] == 932781000, "filed in thousands"
    assert table(row("A", 24900, 100, "SH"), row("B", 900, 1000, "PRN"))["A"] == 24900, "filed in dollars, with a bond"


def check_v2():
    f = app.ROUTES["stock/financials"]["fn"](ticker="AAPL")
    q = {r["end"]: r for r in f["quarterly"]}
    assert round(q["2025-09-30"]["revenue"]) == round(200e9 * 1.08 ** 9 * 0.29), "Q4 = year minus nine months"
    assert round(q["2025-06-30"]["operating_cash_flow"]) == round(70e9 * 1.07 ** 9 * 0.25), "cash-flow quarter from year-to-date figures"
    assert f["ttm"][-1]["ratios"]["revenue_growth"] is not None and abs(f["ttm"][-1]["ratios"]["revenue_growth"] - 8) < 0.5, "TTM growth"
    check_account()
    check_search()
    check_v25()
    check_politicians()
    check_officials()
    check_stakes()
    sc = app.ROUTES["supply/chain"]["fn"](ticker="AAPL")
    kinds = {n["ticker"] or n["name"]: n["kind"] for g in sc["groups"].values() for n in g}
    assert kinds.get("MSFT") == "customer" and kinds.get("NVDA") == "customer", kinds
    assert kinds.get("TSLA", "competitor") == "competitor" and kinds.get("Foxconn (Hon Hai)") == "partner", kinds
    assert "AAPL" not in kinds, "never lists itself"
    pa = app.ROUTES["portfolio/analysis"]["fn"](holdings="AAPL:10,MSFT:5")
    assert 1 <= pa["risk"] <= 10 and pa["risk_label"], pa
    assert [f["years"] for f in pa["forecast"]] == [1, 3, 5] and all(f["bad"] < f["middle"] < f["good"] for f in pa["forecast"]), pa["forecast"]
    assert abs(sum(s["weight"] for s in pa["stocks"]) - 1) < 1e-9
    ov = app.ROUTES["stock/overview"]["fn"](ticker="AAPL")
    assert ov["multiples"]["pe"] and ov["multiples"]["market_cap"], "multiples need a price"
    assert sum(1 for b in ov["bands"] if b["enough"]) >= 5, ov["bands"]
    assert ov["score"]["overall"] is not None and "same industry" in ov["score"]["peers"], ov["score"]["peers"]
    from datetime import date, timedelta
    due = date(2026, 12, 19)   # a year after the last one, then a quarter later once it has passed
    while due < date.today() - timedelta(days=3):
        due += timedelta(days=91)
    due -= timedelta(days=1)   # all of these are Saturdays: moved to Friday
    assert ov["next_earnings"] == due.isoformat(), ov["next_earnings"]
    sh = app.ROUTES["stock/shorts"]["fn"](ticker="AAPL")
    assert sh["latest"]["label"] and len(sh["fails"]) == 11, sh.get("errors")
    st = app.ROUTES["stock/stakes"]["fn"](ticker="AAPL")
    assert st["holders"][0]["owner"] == "VANGUARD GROUP INC" and st["holders"][0]["percent"] == 8.4, st
    assert st["investments"][0]["company"] == "TINY BIOTECH INC" and st["investments"][0]["percent"] == 12.5, st
    pol = app.ROUTES["stock/politicians"]["fn"](ticker="AAPL", scan="5")
    assert len(pol["rows"]) == 2 and pol["verdict"]["buys"] == 1, pol
    inv = app.ROUTES["stock/investors"]["fn"](ticker="AAPL")
    assert inv["ready"] and inv["held_by"] == 1, inv
    cal = app.ROUTES["calendar/earnings"]["fn"](week=(due - timedelta(days=4)).isoformat())
    assert sum(len(v) for v in cal["days"].values()) >= 1, cal
    scr = app.ROUTES["screener/table"]["fn"]()
    assert scr["ready"] and len(scr["rows"]) == 23 and any(r["score"] for r in scr["rows"]), "screener"
    check_market_figures(scr)
    ev = app.ROUTES["stock/event-text"]["fn"](url="https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/8k.htm")
    assert "press release" in ev["paragraphs"][0], ev
    status, ctype, body, _ = app.handle("GET", "/stock/AAPL/score", "")
    assert status == 200 and b"core.js" in body, "page addresses serve the site"
    status, *_ = app.handle("GET", "/nope.js", "")
    assert status == 404


def check_search():
    """Muku, Dec 2026: searches opened the wrong company or a page without prices."""
    from sources import financials, sec_edgar
    names = [("MA", "Mastercard Inc"), ("BRK-B", "BERKSHIRE HATHAWAY INC"), ("ASTS", "AST SpaceMobile, Inc."), ("RKLB", "Rocket Lab Corp"),
             ("ASTE", "ASTEC INDUSTRIES INC"), ("GOOGL", "Alphabet Inc."), ("GOOG", "Alphabet Inc.")]
    real = sec_edgar._tickers
    sec_edgar._tickers = lambda: [{"cik_str": 1652044 if t.startswith("GOOG") else i + 1, "ticker": t, "title": n} for i, (t, n) in enumerate(names)]
    try:
        first = lambda q: (sec_edgar.search(q) or [{"ticker": None}])[0]["ticker"]
        for q, want in {"asts": "ASTS", "ast": "ASTS", "ast space": "ASTS", "rocket lab": "RKLB", "lab": "RKLB", "brk.b": "BRK-B",
                        "BRK B": "BRK-B", "master": "MA", "zzzz": None, "": None}.items():
            assert first(q) == want, (q, first(q), want)
        for q, want in {"AST": "ASTS", "ROCKET LAB": "RKLB", "BRK.B": "BRK-B", "GOOG": "GOOG"}.items():
            assert sec_edgar.resolve(q)["ticker"] == want, (q, sec_edgar.resolve(q))
        for bad in ("TERCARD", "", "."):   # the middle of a word, or nothing, is not a match
            try:
                raise AssertionError((bad, sec_edgar.resolve(bad)))
            except ValueError:
                pass
        assert financials.load("GOOGL")["ticker"] == "GOOGL" and financials.load("GOOG")["ticker"] == "GOOG", "share classes keep their own ticker"
    finally:
        sec_edgar._tickers = real
        financials._built.clear()


def check_politicians():
    pl = app.ROUTES["politicians/list"]["fn"]()
    assert pl["count"] >= 1 and pl["people"][0]["slug"] and pl["people"][0]["trades"] >= 1, pl
    who = pl["people"][0]
    pr = app.ROUTES["politicians/profile"]["fn"](slug_id=who["slug"])
    assert pr["person"]["name"] == who["name"] and pr["trades"] and (pr["holdings"] or pr["sold"]), pr
    assert abs(sum(b["weight"] for b in pr["holdings"]) - 100) < 1e-6 or not pr["holdings"]
    first = who["name"].split()[0].lower()
    assert app.ROUTES["politicians/list"]["fn"](q=first)["count"] >= 1, "search by name"
    assert app.ROUTES["politicians/list"]["fn"](q="zzzz")["count"] == 0


def check_stakes():
    from sources import stakes
    page = ('<div data-company=\'{"name":"Coinbase","tag":"IPO: COIN","status":"Exits"}\'></div>'
            '<div data-company=\'{"name":"Databricks","status":"Active"}\'></div>')
    got = stakes.parse_portfolio("a16z", page)
    assert got[0] == {"name": "Coinbase", "status": "Public", "ticker": "COIN"} and got[1]["name"] == "Databricks", got
    ld = '{"@type":"ListItem","position":1,"item":{"@type":"Organization","name":"Robinhood","url":"x","description":"IPO/Public. NASDAQ: HOOD"}}'
    assert stakes.parse_portfolio("jsonld", ld)[0]["ticker"] == "HOOD"
    ov = app.ROUTES["stakes/overview"]["fn"]()
    assert any(s["company"] == "Anthropic" for i in ov["investors"] for s in i["private"]), ov
    who = app.ROUTES["stakes/company"]["fn"](q="Anthropic")
    assert {r["holder"] for r in who["holders"]} >= {"Amazon", "Alphabet"} and all(r["confidence"] for r in who["holders"]), who
    inv = app.ROUTES["stakes/investor"]["fn"](id="Microsoft")
    assert inv["private"] and inv["name"] == "Microsoft", inv
    assert stakes._same("SPACE EXPLORATION TECHN CORP", "SpaceX") and not stakes._same("Space Coast Bank", "SpaceX")
    assert stakes._same("Anthropic, PBC", "Anthropic")
    top = {t["name"]: t["ticker"] for i in ov["investors"] for t in i["top"]}
    assert top["SPACE EXPLORATION TECHN CORP"] == "SPCX" and top["CME GROUP INC"] == "CME" and top["PLANET LABS PBC"] == "PL", top
    held = {h["name"]: h["ticker"] for h in app.ROUTES["stakes/investor"]["fn"](id="SoftBank")["holdings"]}
    assert held["PACIFIC BIOSCIENCES CALIF IN"] == "PACB" and held["ESS TECH IN"] == "", held
    check_famous_investor()
    from sources import cusips
    real, cusips.load = cusips.load, lambda: {"111111111": "OLD"}
    try:  # by CUSIP, else an earlier answer, else the same full name; never a near-miss
        got = cusips.build({"037833100": "APPLE COMPUTER", "111111111": "GONE CO", "222222222": "NVIDIA CORPORATION",
                            "333333333": "NVIDIA THERAPEUTICS INC"}, progress=lambda s: None)
    finally:
        cusips.load = real
    assert got == {"037833100": "AAPL", "111111111": "OLD", "222222222": "NVDA"}, got


def check_famous_investor():
    card = app.ROUTES["smart/investors"]["fn"]()["investors"][0]
    d = app.ROUTES["smart/investor"]["fn"](cik=card["cik"])
    from sources import cusips
    known = cusips.load()
    assert card["top"][0]["name"] == "APPLE INC" and card["top"][0]["ticker"] == known.get("037833100", ""), card
    assert d["positions"] == 5 and abs(sum(h["pct"] for h in d["holdings"]) - 100) < 0.01, d
    act = {h["name"]: h["action"] for h in d["holdings"]}
    assert act["NEWCO INC"] == "New" and act["NVIDIA CORPORATION"] == "Reduced", act
    assert [s["name"] for s in d["sold"]] == ["OLDCO INC"] and [n["name"] for n in d["new"]] == ["NEWCO INC"], d


def check_officials():
    from sources import officials, supplychain
    real = supplychain._tickers
    supplychain._tickers = lambda: [{"ticker": "ABT", "title": "ABBOTT LABORATORIES"}, {"ticker": "MA", "title": "Mastercard Inc"},
                                    {"ticker": "ASTS", "title": "AST SpaceMobile, Inc."}, {"ticker": "FIS", "title": "Fidelity National Information Services, Inc."}]
    officials._index.clear()
    try:
        ocr = ["1 ABBOTT LABS INC COM lourchaso 4/17/2026 \n2 AST SPACEMOBILE INC CL A sale 4/17/2026 \n"
               "3 ALLY FINL INC PERP-D NT 7.1000% 12/31/49 ourchase 4/27/2026 \n"
               "4 MASTERCARD INCORPORATED salo 4/17/2026 Yes $1 000 001 \u2022 $5 000 000\n"
               "Yes $250 001 \u2022 S500 000 \nYos $1,000 001 -$5,000 000\nVos $100 001-$250000"]
        tr = officials.parse_278t(ocr)
        assert [t["ticker"] for t in tr] == ["ABT", "ASTS", "", "MA"], tr
        assert [t["type"] for t in tr] == ["Buy", "Sell", "Buy", "Sell"] and tr[2]["asset_type"] == "Bond", tr
        assert tr[0]["amount"] == "$250,001 - $500,000" and tr[3]["amount"] == "$1,000,001 - $5,000,000", tr
        typed = ["Filer's Information Integrity.gov\n3 BGC Group, Inc. (BGC) Class B See Endnote Sale 10/06/2025 No Over $50,000,000\n"
                 "4 Fidelity National Information Services See Endnote Purchase 10/06/2025 No $250,001 -\n$500,000\n"]
        tr = officials.parse_278t(typed)
        assert [(t["ticker"], t["type"], t["amount"]) for t in tr] == [("BGC", "Sell", "Over $50,000,000"),
                                                                    ("FIS", "Buy", "$250,001 - $500,000")], tr
        loose = officials.parse_278t(["4 ARUNGTON TEX INDPT 5% DUE 02/15/31 sole 3/16/2026 Yes | $500,001 - $1,000,000\n"
                                       "5 MUM! DADE CNTY FL HSG REV B/E 2.95 % Due Oct 1. 2041 31272026 No| $50,001 - $100,000"])
        assert [(t["type"], t["amount"], t["asset_type"]) for t in loose] == [("Sell", "$500,001 - $1,000,000", "Bond"),
                                                                           ("Trade", "$50,001 - $100,000", "Bond")], loose
        assert officials._date_from("Periodic-Transaction-Report-0.6.25.26-1".replace("-", " ")) == "2026-06-25"
    finally:
        supplychain._tickers = real
        officials._index.clear()


def check_v25():
    import config
    mo = app.ROUTES["markets/overview"]["fn"]()
    assert {g["name"] for g in mo["groups"]} >= {"Crypto", "Forex", "Commodities", "Futures", "Indices"}, mo
    btc = next(a for g in mo["groups"] for a in g["rows"] if a["symbol"] == "BTC-USD")
    assert btc["price"] and len(btc["spark"]) > 30 and btc["y1"] is not None, btc
    yc = app.ROUTES["markets/yield-curve"]["fn"]()
    assert len(yc["curves"]["Today"]) == 11 and yc["curves"]["Today"][0]["yield"] and yc["spread_now"] is not None, yc
    te = app.ROUTES["stock/technicals"]["fn"](ticker="AAPL")
    last = te["points"][-1]
    assert 0 <= last["rsi"] <= 100 and last["sma200"] and last["macd"] is not None and te["signals"], last
    qa = app.ROUTES["quant/analysis"]["fn"](tickers="AAPL,MSFT")
    assert abs(qa["matrix"][0][0] - 1) < 1e-9 and qa["stats"][0]["vol"] is not None and qa["regression"]["r2"] is not None, qa
    nw = app.ROUTES["stock/news"]["fn"](ticker="AAPL")
    titles = [i["title"] for i in nw["items"]]
    assert "Apple story 1" in titles and titles.count("Apple story 1") == 1 and not nw["errors"], (titles, nw["errors"])
    an = app.ROUTES["stock/analyst"]["fn"](ticker="AAPL")
    assert an.get("setup") and "target" not in an, "no keys means setup note"
    ec = app.ROUTES["calendar/economy"]["fn"]()
    names = [e["event"] for e in ec["events"]]
    assert "CPI inflation" in names and any(n.startswith("FOMC") for n in names) and "GDP" not in names, (names, ec["errors"])
    assert not any("County" in (e.get("note") or "") for e in ec["events"]), "minor BLS releases are left out"
    assert "JOLTS job openings" in names and any(e["time"] == "08:30 ET" for e in ec["events"] if e["event"] == "JOLTS job openings"), names
    assert yc["source"] == "US Treasury" and yc["curves"]["Today"][-1]["yield"] > yc["curves"]["Today"][0]["yield"], yc["curves"]
    config.FMP_KEY, config.FINNHUB_KEY, config.FRED_KEY = "k1", "k2", "k3"
    try:
        an = app.ROUTES["stock/analyst"]["fn"](ticker="AAPL")
        assert an["target"]["targetConsensus"] == 300 and an["target"]["upside"] is not None, an
        assert an["forward_pe"] and an["forward_eps"] and an["ratings"]["consensus"] == "Buy" and an["trend"], an
        assert not an["errors"], an["errors"]
        ec = app.ROUTES["calendar/economy"]["fn"]()
        names = [e["event"] for e in ec["events"]]
        assert "GDP" in names and names.count("CPI inflation") == 1 and not ec["errors"], (names, ec["errors"])
        nw = app.ROUTES["stock/news"]["fn"](ticker="AAPL")
        assert "Finnhub only" in [i["title"] for i in nw["items"]]
        status, ctype, body, _ = app.handle("GET", "/api/stock/analyst", "ticker=AAPL")
        assert b"k1" not in body and b"k2" not in body, "keys never reach the browser"
        config.ALPHAVANTAGE_KEY = "k4"
        an = app.ROUTES["stock/analyst"]["fn"](ticker="AAPL")
        assert an["target"]["targetConsensus"] == 310.5 and an["ratings"]["buy"] == 22 and len(an["estimates"]) == 2, an
        assert an["forward_eps"] == 9.5 and "Alpha Vantage" in an["sources"] and not an["errors"], an
        config.FMP_KEY = config.FINNHUB_KEY = ""
        an = app.ROUTES["stock/analyst"]["fn"](ticker="AAPL")
        assert an["target"] and not an.get("setup"), "Alpha Vantage alone is enough"
    finally:
        config.FMP_KEY = config.FINNHUB_KEY = config.FRED_KEY = config.ALPHAVANTAGE_KEY = ""


def check_routes():
    prepare_v2()
    failures = check_encoding()
    for path, params in CALLS:
        try:
            out = app.ROUTES[path]["fn"](**params)
            json.dumps(out, default=str)
            print(f"ok   {path} {params}")
        except Exception as exc:
            failures += 1
            print(f"FAIL {path} {params}: {type(exc).__name__}: {exc}")
    h = app.ROUTES["funds/holdings"]["fn"](cik="0000102909")
    assert h["changes"]["new"] and h["changes"]["sold_out"], "13F change detection"
    assert h["period"] == "2026-09-30" and h["prev_period"] == "2026-06-30", h["period"]
    hist = app.ROUTES["funds/history"]["fn"](cik="0000102909")
    assert [p["period"] for p in hist["points"]] == ["2026-03-31", "2026-06-30", "2026-09-30"], hist["points"]
    feeds = {f["name"]: f for f in app.ROUTES["gov/feeds"]["fn"](country="IND")}
    pib = next(f for n, f in feeds.items() if "Press Information" in n)
    assert pib["error"] == "the site refuses automated readers" and pib["page"], pib
    techs = app.ROUTES["money/technologies"]["fn"]()["items"]
    assert len(techs) == 20 and all(t.get("china") and t.get("eu") for t in techs), "china/eu lines"
    f = app.ROUTES["sec/fundamentals"]["fn"](q="AAPL")
    assert f["health"]["score"] and len(f["years"]) == 10, "fundamentals"
    check_v2()
    return failures


def check_browser(shots_dir=None):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed: browser check skipped")
        return 0
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", 8765), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sys.argv.append("--quiet")
    errors = []
    B = "http://127.0.0.1:8765"
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))

        def visit(path, name, wait=1800, act=None):
            page.goto(B + path)
            page.wait_for_timeout(wait)
            if act:
                act()
            text = page.inner_text("main")
            for bad in ("failed to draw", "No fixture", "Traceback", "undefined", "NaN"):
                if bad in text:
                    i = text.index(bad)
                    errors.append(f"{name}: page shows '{bad}': " + text[max(0, i - 100):i + 80].replace("\n", " "))
            if shots_dir:
                page.screenshot(path=f"{shots_dir}/{name}.png", full_page=True)

        def home_search():
            page.fill(".hero input.q", "app"); page.wait_for_timeout(600)
            page.keyboard.press("ArrowDown"); page.keyboard.press("Enter"); page.wait_for_timeout(2500)
            if "/stock/AAPL" not in page.url:
                errors.append("search did not open the stock page: " + page.url)
            page.click("text=+ Watchlist"); page.go_back(); page.wait_for_timeout(1500)
        visit("/", "home", act=home_search)
        visit("/stock/AAPL", "stock-overview", 3500)
        for tab in ("score", "financials", "holdings", "shorts", "events", "dcf"):
            visit(f"/stock/AAPL/{tab}", f"stock-{tab}", 3000)
        page.goto(B + "/stock/AAPL/financials"); page.wait_for_timeout(2500)
        page.click("button:text-is('Statements')"); page.click("button:text-is('Annual')"); page.wait_for_timeout(500)
        if "Income statement" not in page.inner_text("main"):
            errors.append("statements view missing")
        page.goto(B + "/stock/AAPL/dcf"); page.wait_for_timeout(2500)
        if "Fair value today" not in page.inner_text("main") or "$" not in page.inner_text(".dcf .grid"):
            errors.append("DCF shows no result")
        visit("/screener", "screener", 2500)
        page.click("text=Quality at a fair price"); page.wait_for_timeout(300)
        visit("/compare?t=AAPL,MSFT", "compare", 3000)
        visit("/calendar?week=2026-12-14", "calendar", 2500)
        for tab in ("congress", "investors", "insiders"):
            visit(f"/smart/{tab}", f"smart-{tab}", 2500)
        visit("/portfolio?add=AAPL", "portfolio-empty", 1500, act=lambda: (page.fill("input[aria-label=Shares]", "10"), page.fill("input[aria-label='Cost per share']", "150"), page.click("button:text-is('Add')"), page.wait_for_timeout(2000)))
        if "AAPL" not in page.inner_text("main") or "Allocation" not in page.inner_text("main"):
            errors.append("portfolio did not add the holding")
        if shots_dir:
            page.screenshot(path=f"{shots_dir}/portfolio.png", full_page=True)
        visit("/companies", "companies", 2000, act=lambda: (page.fill("main input[type=search]", "AAPL"), page.click("button[type=submit]"), page.wait_for_timeout(1500)))
        visit("/funds", "funds", 1500, act=lambda: (page.click("text=Vanguard Group"), page.wait_for_timeout(2000)))
        visit("/etfs", "etfs", 1500, act=lambda: (page.click("button:text-is('SPY')"), page.wait_for_timeout(1500)))
        visit("/countries", "countries", 2500)
        visit("/money", "money", 1500)
        visit("/starred", "starred", 1000)
        visit("/data", "data", 1000)
        page.goto(B + "/#countries"); page.wait_for_timeout(1200)
        if not page.url.endswith("/countries"):
            errors.append("old #countries bookmark did not redirect: " + page.url)
        page.set_viewport_size({"width": 390, "height": 844})
        for path in ("/", "/stock/AAPL", "/stock/AAPL/score", "/screener", "/calendar?week=2026-12-14", "/countries"):
            page.goto(B + path); page.wait_for_timeout(2500)
            wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            if wide > 2:
                errors.append(f"{path} is {wide}px wider than a phone screen")
        if shots_dir:
            page.goto(B + "/stock/AAPL"); page.wait_for_timeout(3000)
            page.screenshot(path=f"{shots_dir}/phone-stock.png", full_page=True)
        b.close()
    srv.shutdown()
    for e in errors:
        print("BROWSER", e)
    return len(errors)


if __name__ == "__main__" and "--serve" not in sys.argv:
    shots = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None
    bad = check_routes() + check_browser(shots)
    print("ALL PASSED" if not bad else f"{bad} problem(s)")
    sys.exit(1 if bad else 0)


def serve_forever():
    """python3 tests/test_app.py --serve : run the app on port 8765 with fixture data (for browser tests)."""
    from http.server import ThreadingHTTPServer
    sys.argv.append("--quiet")
    prepare_v2()
    print("serving fixtures on http://127.0.0.1:8765", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), app.Handler).serve_forever()


if "--serve" in sys.argv:
    serve_forever()

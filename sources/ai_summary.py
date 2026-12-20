"""Plain-English summaries of SEC filings using Claude. Optional.

Needs the Anthropic Python SDK and a Claude API key (a Claude Console account, separate from claude.ai):
    pip install anthropic
    ant auth login            # or: set ANTHROPIC_API_KEY=...
Each summary is saved, so a filing is only ever summarised once.
"""
import html
import json
import re
from html.parser import HTMLParser

import config
from core.http import get_text
from core.registry import route
from sources.sec_edgar import SEC, cik10, submissions

SUMMARY_DIR = config.CACHE_DIR / "summaries"
MAX_CHARS = 600_000  # ~150k tokens; a filing longer than this is cut and the summary says so

PROMPT = """You are helping a long-term individual investor read an SEC filing quickly.
Company: {company}. Form: {form}. Filed: {filed}.{cut}

Write a short briefing in Markdown with exactly these sections:
## What the business does
2-3 sentences in plain English.
## What is new in this filing
The most important facts or changes. For an 8-K, what happened and why it matters.
## Financial health
Revenue trend, profitability, cash and cash burn, debt, dilution. Use the filing's own numbers.
## Key risks
The 3-5 risks that matter most, specific to this company, not boilerplate.
## Red flags
Anything unusual (going-concern doubt, restatements, auditor change, related-party deals, heavy dilution). Say "None found" if none.
## Bottom line
Two sentences, neutral. This is not investment advice.

The filing text follows.
<filing>
{text}
</filing>"""


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style") or (tag == "div" and ("style", "display:none") in attrs):
            self.skip += 1
        if tag in ("p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def filing_text(raw):
    if "<" not in raw[:2000]:
        return raw
    raw = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", raw)
    p = _Text()
    p.feed(raw)
    text = html.unescape("".join(p.parts))
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _find(cik, accession):
    sub, _ = submissions(cik)
    r = sub["filings"]["recent"]
    for i, acc in enumerate(r["accessionNumber"]):
        if acc == accession:
            folder = f"{SEC}/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}"
            return {"company": sub.get("name"), "form": r["form"][i], "filed": r["filingDate"][i],
                    "url": f"{folder}/{r['primaryDocument'][i]}"}
    folder = f"{SEC}/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    return {"company": sub.get("name"), "form": "", "filed": "", "url": None, "folder": folder}


def _main_doc_from_index(folder, accession):
    from core.http import get_json
    idx, _ = get_json(f"{folder}/index.json", ttl="forever")
    docs = [i for i in idx["directory"]["item"] if i["name"].lower().endswith((".htm", ".html", ".txt"))
            and "index" not in i["name"].lower()]
    if not docs:
        raise ValueError("Could not find the filing's main document")
    return f"{folder}/{max(docs, key=lambda i: int(i.get('size') or 0))['name']}"


@route("ai/status", "Whether AI summaries are available on this computer")
def status():
    try:
        import anthropic  # noqa: F401
        return {"available": True, "model": config.ANTHROPIC_MODEL}
    except ImportError:
        return {"available": False, "how": "Run: pip install anthropic   then sign in with: ant auth login (or set ANTHROPIC_API_KEY)"}


@route("ai/summary", "Claude's plain-English briefing of one filing (cached after the first time)")
def summary(cik, accession, refresh="0"):
    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    out_file = SUMMARY_DIR / f"{accession}.json"
    if out_file.exists() and refresh != "1":
        return json.loads(out_file.read_text(encoding="utf-8"))
    try:
        import anthropic
    except ImportError:
        raise ValueError("AI summaries need the Anthropic SDK: run  pip install anthropic  and sign in (see README)")
    meta = _find(cik10(cik), accession)
    url = meta["url"] or _main_doc_from_index(meta["folder"], accession)
    raw, _ = get_text(url, ttl="forever", timeout=90)
    text = filing_text(raw)
    cut = ""
    if len(text) > MAX_CHARS:
        cut = f" NOTE: the filing is long; you are seeing its first {MAX_CHARS:,} characters of {len(text):,}. Say so if it matters."
        text = text[:MAX_CHARS]
    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=config.ANTHROPIC_MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks=[{"model": "claude-opus-4-8"}],
        messages=[{"role": "user", "content": PROMPT.format(company=meta["company"], form=meta["form"] or "filing",
                                                            filed=meta["filed"], cut=cut, text=text)}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise ValueError("The model declined to summarise this filing")
    body = "".join(b.text for b in msg.content if b.type == "text").strip()
    result = {"accession": accession, "company": meta["company"], "form": meta["form"], "filed": meta["filed"],
              "source": url, "model": msg.model, "truncated": bool(cut), "summary": body}
    out_file.write_text(json.dumps(result), encoding="utf-8")
    return result

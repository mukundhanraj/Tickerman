"""Settings for the Tickerman dashboard. Everything can be overridden with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "dev"
# On a hosted server (Vercel) only /tmp can be written.
HOSTED = bool(os.environ.get("VERCEL") or os.environ.get("GAINS_HOSTED"))
CACHE_DIR = Path(os.environ.get("GAINS_CACHE_DIR", "/tmp/gains-cache" if HOSTED else ROOT / ".cache"))
# Optional: a password for the hosted website (anyone with the link would otherwise see it).
PASSWORD = os.environ.get("GAINS_PASSWORD", "")

HOST = os.environ.get("GAINS_HOST", "127.0.0.1")
PORT = int(os.environ.get("GAINS_PORT", "8000"))

# The SEC asks every automated client to identify itself with a name and contact email.
# Set GAINS_CONTACT_EMAIL to your own email before running (see README).
# TICKERMAN_CONTACT_EMAIL and CONTACT_EMAIL work too.
CONTACT_EMAIL = next((os.environ[k].strip().strip('"').strip("'") for k in ("GAINS_CONTACT_EMAIL", "TICKERMAN_CONTACT_EMAIL", "CONTACT_EMAIL")
                      if os.environ.get(k, "").strip()), "")
# The SEC's own example format: "Company Name admin@example.com".
USER_AGENT = f"Tickerman personal research {CONTACT_EMAIL}" if CONTACT_EMAIL else f"Tickerman/{VERSION} (personal research use)"

# How long each kind of data is kept before it is fetched again (seconds).
TTL = {
    "live": 10 * 60,          # SEC current-filings feeds, Form 4s, Federal Register
    "daily": 6 * 60 * 60,     # FRED series, USAspending, Grants.gov
    "slow": 24 * 60 * 60,     # World Bank, IMF, company facts, 13F holdings
    "forever": 30 * 24 * 60 * 60,  # filed documents never change
}

# Optional keys. The dashboard works without them.
ANTHROPIC_MODEL = os.environ.get("GAINS_MODEL", "claude-opus-5-5")
# Optional free price keys, used only if the free no-key price sources fail.
TIINGO_KEY = os.environ.get("TIINGO_KEY", "")
STOOQ_KEY = os.environ.get("STOOQ_KEY", "")
DATA_GOV_IN_KEY = os.environ.get("DATA_GOV_IN_KEY", "")  # free key from data.gov.in
# Free keys for analyst data, news and the economic calendar (each feature switches on when its key is set).
FMP_KEY = os.environ.get("FMP_API_KEY", "").strip()          # financialmodelingprep.com: targets, ratings, estimates
FINNHUB_KEY = os.environ.get("FINNHUB_API_KEY", "").strip()  # finnhub.io: recommendation trends, company news
ALPHAVANTAGE_KEY = (os.environ.get("ALPHAVANTAGE_API_KEY") or os.environ.get("ALPHA_VANTAGE_API_KEY") or "").strip()  # alphavantage.co: targets, ratings, forward P/E, EPS estimates (25 calls/day free)
SENTISENSE_KEY = os.environ.get("SENTISENSE_API_KEY", "").strip()  # sentisense.ai: average/low/high price targets (1,000 calls/month free)
FRED_KEY = os.environ.get("FRED_API_KEY", "").strip()        # fred.stlouisfed.org: economic release dates

# SEC allows at most 10 requests a second; we stay well under it.
SEC_MIN_INTERVAL = 0.15

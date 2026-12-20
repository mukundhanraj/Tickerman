"""Sign in with Google and keep each person's saved data (portfolio, watchlist, stars, screener settings).

Free pieces only:
  - Google Identity Services draws the "Sign in with Google" button and hands the page a signed ID token.
    The server checks it with Google (tokeninfo), then sets its own signed session cookie for 30 days.
  - Saved data goes to an Upstash Redis database (free plan, connected through Vercel's Storage tab, which adds
    KV_REST_API_URL and KV_REST_API_TOKEN). On a PC it goes to a file in .cache/ instead.
Settings (environment variables):
  GOOGLE_CLIENT_ID   the OAuth client ID from Google Cloud (Web application)
  ALLOWED_EMAILS     comma-separated Google emails that may sign in (required: this is a personal site)
  TICKERMAN_SECRET   optional; signs the session cookie (otherwise derived from the database token)
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.parse
import urllib.request

import config

COOKIE = "tm_session"
MAX_AGE = 30 * 86400
MAX_BODY = 1_000_000
_lock = threading.Lock()


def _env(*names):
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""


def client_id():
    return _env("GOOGLE_CLIENT_ID", "TICKERMAN_GOOGLE_CLIENT_ID")


def allowed():
    return {e.strip().lower() for e in _env("ALLOWED_EMAILS", "TICKERMAN_ALLOWED_EMAILS").split(",") if e.strip()}


def kv():
    url = _env("KV_REST_API_URL", "UPSTASH_REDIS_REST_URL")
    token = _env("KV_REST_API_TOKEN", "UPSTASH_REDIS_REST_TOKEN")
    return (url.rstrip("/"), token) if url and token else None


def storage_kind():
    if kv():
        return "cloud"
    return "none" if config.HOSTED else "file"   # Vercel's disk is wiped between visits, so no file storage there


def _secret():
    s = _env("TICKERMAN_SECRET")
    if s:
        return s.encode()
    k = kv()
    if k:
        return hashlib.sha256(("tickerman-session|" + k[1]).encode()).digest()
    f = config.CACHE_DIR / "session-secret"
    with _lock:
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(base64.urlsafe_b64encode(os.urandom(32)).decode(), encoding="utf-8")
        return f.read_text(encoding="utf-8").strip().encode()


# ---------- session cookie: base64(email|expiry).signature ----------

def make_session(email):
    payload = base64.urlsafe_b64encode(f"{email}|{int(time.time()) + MAX_AGE}".encode()).decode()
    sig = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_session(cookie_header):
    for part in (cookie_header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE and "." in v:
            payload, _, sig = v.rpartition(".")
            if not hmac.compare_digest(sig, hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()):
                return None
            try:
                email, _, exp = base64.urlsafe_b64decode(payload.encode()).decode().partition("|")
            except Exception:
                return None
            if int(exp) < time.time() or email.lower() not in allowed():
                return None
            return email.lower()
    return None


def cookie_header(value, max_age):
    secure = "; Secure" if config.HOSTED else ""
    return ("Set-Cookie", f"{COOKIE}={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}")


# ---------- Google ID token ----------

def verify_google(credential):
    """Ask Google whether the ID token is genuine; returns the verified email."""
    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": credential})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Tickerman"}), timeout=15) as r:
        info = json.loads(r.read().decode("utf-8"))
    if info.get("aud") != client_id():
        raise ValueError("This sign-in was made for a different app")
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("Not a Google sign-in")
    if int(info.get("exp", 0)) < time.time():
        raise ValueError("The sign-in expired; try again")
    if str(info.get("email_verified")).lower() != "true":
        raise ValueError("Google has not verified this email")
    return info["email"].lower()


# ---------- saved data ----------

def _kv_cmd(*cmd):
    url, token = kv()
    req = urllib.request.Request(url, data=json.dumps(list(cmd)).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8")).get("result")


def _key(email):
    return "tickerman:user:" + hashlib.sha256(email.encode()).hexdigest()[:32]


def load(email):
    if kv():
        raw = _kv_cmd("GET", _key(email))
        return json.loads(raw) if raw else {"data": {}, "updated": None}
    f = config.CACHE_DIR / "accounts.json"
    with _lock:
        allu = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    return allu.get(email, {"data": {}, "updated": None})


def save(email, data):
    rec = {"data": data, "updated": time.time()}
    if kv():
        _kv_cmd("SET", _key(email), json.dumps(rec))
        return rec
    f = config.CACHE_DIR / "accounts.json"
    with _lock:
        allu = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        allu[email] = rec
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(allu), encoding="utf-8")
    return rec


# ---------- the /api/account/* requests ----------

def _json(status, obj, headers=None):
    return status, "application/json; charset=utf-8", json.dumps(obj).encode(), [("Cache-Control", "no-store")] + (headers or [])


def handle(method, name, cookie, body, ctype):
    email = read_session(cookie)
    if name == "config":
        return _json(200, {"client_id": client_id(), "enabled": bool(client_id() and allowed()),
                           "storage": storage_kind(), "email": email,
                           "missing": [n for n, ok in (("GOOGLE_CLIENT_ID", client_id()), ("ALLOWED_EMAILS", allowed()),
                                                        ("database (KV_REST_API_URL)", storage_kind() != "none")) if not ok]})
    if method != "POST" and name != "data":
        return _json(405, {"error": "Use POST"})
    if method == "POST" and not (ctype or "").startswith("application/json"):
        return _json(415, {"error": "JSON only"})   # blocks cross-site form posts
    if len(body or b"") > MAX_BODY:
        return _json(413, {"error": "Too much data"})
    try:
        payload = json.loads(body.decode("utf-8")) if body else {}
    except ValueError:
        return _json(400, {"error": "Bad JSON"})
    if name == "login":
        if not (client_id() and allowed()):
            return _json(503, {"error": "Sign-in is not set up: add GOOGLE_CLIENT_ID and ALLOWED_EMAILS in Vercel"})
        try:
            who = verify_google(str(payload.get("credential", "")))
        except ValueError as exc:
            return _json(401, {"error": str(exc)})
        except Exception as exc:
            return _json(502, {"error": f"Could not check the sign-in with Google ({str(exc)[:100]})"})
        if who not in allowed():
            return _json(403, {"error": f"{who} is not allowed to sign in to this site"})
        return _json(200, {"email": who}, [cookie_header(make_session(who), MAX_AGE)])
    if name == "logout":
        return _json(200, {"ok": True}, [cookie_header("", 0)])
    if name == "data":
        if not email:
            return _json(401, {"error": "Not signed in"})
        if storage_kind() == "none":
            return _json(503, {"error": "No database connected: add Upstash Redis in Vercel's Storage tab"})
        try:
            if method == "POST":
                data = payload.get("data")
                if not isinstance(data, dict):
                    return _json(400, {"error": "data must be an object"})
                return _json(200, save(email, data))
            return _json(200, load(email))
        except Exception as exc:
            return _json(502, {"error": f"Database error ({str(exc)[:120]})"})
    return _json(404, {"error": "Unknown account request"})

"""Cached HTTP fetching shared by every data source.

Each response is stored on disk under .cache/ for the TTL the caller asks for, so the
dashboard stays fast and polite to the free government APIs it reads.
"""
import hashlib
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import config

_locks = {}
_locks_guard = threading.Lock()
_last_sec_call = [0.0]
_sec_lock = threading.Lock()


class FetchError(Exception):
    pass


def _lock_for(key):
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def _cache_path(key):
    digest = hashlib.sha256(key.encode()).hexdigest()[:32]
    return config.CACHE_DIR / f"{digest}.bin"


def _throttle(url):
    host = urllib.parse.urlparse(url).hostname or ""
    if host.endswith("sec.gov"):
        with _sec_lock:
            wait = config.SEC_MIN_INTERVAL - (time.time() - _last_sec_call[0])
            if wait > 0:
                time.sleep(wait)
            _last_sec_call[0] = time.time()


def fetch(url, ttl="daily", params=None, body=None, headers=None, timeout=30):
    """Return the response bytes for url, from cache when fresh enough.

    body: a dict sends a JSON POST. ttl: a key of config.TTL or seconds.
    Returns (bytes, fetched_at_epoch).
    """
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    seconds = config.TTL[ttl] if isinstance(ttl, str) else ttl
    key = url + "\n" + (json.dumps(body, sort_keys=True) if body is not None else "")
    path = _cache_path(key)
    with _lock_for(key):
        if path.exists() and time.time() - path.stat().st_mtime < seconds:
            return path.read_bytes(), path.stat().st_mtime
        hdrs = {"User-Agent": config.USER_AGENT, "Accept-Encoding": "identity"}
        hdrs.update(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=hdrs)
        _throttle(url)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if path.exists():  # serve stale data rather than nothing
                return path.read_bytes(), path.stat().st_mtime
            raise FetchError(f"{urllib.parse.urlparse(url).hostname}: {exc}") from exc
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(content)
        tmp.replace(path)
        return content, time.time()


def forget(url, params=None, body=None):
    """Drop a cached response (for example a rate-limit message that came back as a normal 200 reply)."""
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    key = url + "\n" + (json.dumps(body, sort_keys=True) if body is not None else "")
    try:
        _cache_path(key).unlink()
    except OSError:
        pass


def get_json(url, ttl="daily", **kw):
    content, at = fetch(url, ttl=ttl, **kw)
    return json.loads(content.decode("utf-8")), at


def get_text(url, ttl="daily", **kw):
    content, at = fetch(url, ttl=ttl, **kw)
    return content.decode("utf-8", errors="replace"), at

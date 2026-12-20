"""Tickerman: a personal investing research dashboard.

Run:  python3 app.py        then open http://127.0.0.1:8000

The server does two jobs: it serves the page in web/, and it answers /api/... by calling
the data sources in sources/ (free government APIs), caching what they return.
"""
import json
import mimetypes
import os
import sys
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config
from core.http import FetchError
from core.registry import load_sources

ROUTES = load_sources()


def list_sections():
    return sorted(p.name for p in (config.WEB_DIR / "sections").glob("*.js"))


def handle(method, path, query_string, auth_header="", cookie="", body=b"", ctype=""):
    """One request in, (status, content_type, body_bytes, extra_headers) out.
    Shared by the local server below and by wsgi.py (the hosted website)."""
    if config.PASSWORD and not _authorised(auth_header):
        return 401, "text/plain; charset=utf-8", b"Password needed", [("WWW-Authenticate", 'Basic realm="Tickerman"')]
    if path.startswith("/api/account/"):
        from core import account
        return account.handle(method, path[len("/api/account/"):].strip("/"), cookie, body, ctype)
    if method != "GET":
        return 405, "text/plain; charset=utf-8", b"Method not allowed", []
    if path.startswith("/api/"):
        status, obj = api(path[len("/api/"):].strip("/"), query_string)
        return status, "application/json; charset=utf-8", json.dumps(obj, default=str).encode(), [("Cache-Control", "no-store")]
    return static(path)


def _authorised(header):
    import base64
    import hmac
    if not header.startswith("Basic "):
        return False
    try:
        _, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except Exception:
        return False
    return hmac.compare_digest(pw, config.PASSWORD)


def api(name, query_string):
    if name == "health":
        return 200, {"ok": True, "contact_set": bool(config.CONTACT_EMAIL), "contact_looks_valid": "@" in config.CONTACT_EMAIL,
                     "contact_env_names": sorted(k for k in os.environ if "CONTACT" in k.upper()), "version": config.VERSION,
                     "hosted": config.HOSTED}
    if name == "routes":
        return 200, {k: {"description": v["description"], "params": v["params"]} for k, v in sorted(ROUTES.items())}
    if name == "sections":
        return 200, list_sections()
    entry = ROUTES.get(name)
    if not entry:
        return 404, {"error": f"No API route named {name}"}
    query = {k: v[-1] for k, v in urllib.parse.parse_qs(query_string).items()}
    args = {k: v for k, v in query.items() if k in entry["params"]}
    try:
        return 200, entry["fn"](**args)
    except FetchError as exc:
        return 502, {"error": f"Could not reach the data source ({exc})"}
    except (TypeError, ValueError, KeyError) as exc:
        traceback.print_exc()
        return 400, {"error": str(exc)}
    except Exception as exc:  # keep the server alive whatever one source does
        traceback.print_exc()
        return 500, {"error": f"{type(exc).__name__}: {exc}"}


def static(path):
    rel = "index.html" if path in ("", "/") else path.lstrip("/")
    root = config.WEB_DIR.resolve()
    target = (config.WEB_DIR / rel).resolve()
    if root not in target.parents or not target.is_file():
        if "." in rel.rsplit("/", 1)[-1]:
            return 404, "text/plain; charset=utf-8", b"Not found", []
        target = root / "index.html"  # a page address such as /stock/LLY: the page's own router draws it
    ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype.endswith("javascript") or ctype.endswith("json"):
        ctype += "; charset=utf-8"
    return 200, ctype, target.read_bytes(), [("Cache-Control", "no-cache")]


class Handler(BaseHTTPRequestHandler):
    server_version = "Tickerman/2.0"

    def log_message(self, fmt, *args):
        if "--quiet" not in sys.argv:
            sys.stderr.write("%s\n" % (fmt % args))

    def do_GET(self):
        self._serve("GET")

    def do_POST(self):
        self._serve("POST")

    def _serve(self, method):
        url = urllib.parse.urlparse(self.path)
        n = min(int(self.headers.get("Content-Length") or 0), 2_000_000)
        data = self.rfile.read(n) if n else b""
        status, ctype, body, headers = handle(method, url.path, url.query, self.headers.get("Authorization", ""),
                                              self.headers.get("Cookie", ""), data, self.headers.get("Content-Type", ""))
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


def main():
    if not config.CONTACT_EMAIL:
        print("Tip: set GAINS_CONTACT_EMAIL to your email. The SEC asks automated tools to identify themselves.")
    server = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    url = f"http://{config.HOST}:{config.PORT}"
    print(f"Tickerman {config.VERSION} running at {url}  ({len(ROUTES)} data routes). Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()

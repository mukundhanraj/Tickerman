"""The hosted website's entry point (Vercel runs this; any WSGI server can too).

    gunicorn wsgi:app      or      python3 -m wsgiref.simple_server style servers
"""
import app as gains


def app(environ, start_response):
    try:
        n = min(int(environ.get("CONTENT_LENGTH") or 0), 2_000_000)
    except ValueError:
        n = 0
    data = environ["wsgi.input"].read(n) if n else b""
    status, ctype, body, headers = gains.handle(
        environ.get("REQUEST_METHOD", "GET"), environ.get("PATH_INFO", "/") or "/",
        environ.get("QUERY_STRING", ""), environ.get("HTTP_AUTHORIZATION", ""),
        environ.get("HTTP_COOKIE", ""), data, environ.get("CONTENT_TYPE", ""))
    reason = {200: "OK", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
              413: "Payload Too Large", 415: "Unsupported Media Type", 500: "Internal Server Error",
              502: "Bad Gateway", 503: "Service Unavailable"}.get(status, "OK")
    start_response(f"{status} {reason}", [("Content-Type", ctype), ("Content-Length", str(len(body)))] + headers)
    return [body]

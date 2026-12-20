"""The hosted website's entry point (Vercel runs this; any WSGI server can too).

    gunicorn wsgi:app      or      python3 -m wsgiref.simple_server style servers
"""
import app as gains


def app(environ, start_response):
    status, ctype, body, headers = gains.handle(
        environ.get("REQUEST_METHOD", "GET"), environ.get("PATH_INFO", "/") or "/",
        environ.get("QUERY_STRING", ""), environ.get("HTTP_AUTHORIZATION", ""))
    reason = {200: "OK", 400: "Bad Request", 401: "Unauthorized", 404: "Not Found", 500: "Internal Server Error",
              502: "Bad Gateway"}.get(status, "OK")
    start_response(f"{status} {reason}", [("Content-Type", ctype), ("Content-Length", str(len(body)))] + headers)
    return [body]

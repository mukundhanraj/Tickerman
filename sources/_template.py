"""Template for a new data source. Copy to sources/my_source.py (no leading underscore).

1. Fetch with core.http (cached, and polite to the API).
2. Register one function per thing the page needs with @route.
3. Return plain dicts/lists. The page reads them from /api/<route>?param=value.
"""
from core.http import get_json
from core.registry import route


@route("example/hello", "Example route: returns a greeting")
def hello(name="investor"):
    return {"message": f"Hello, {name}"}


# A real one looks like this:
# @route("worldbank/indicator", "One World Bank indicator for one country")
# def indicator(country, code):
#     data, at = get_json(f"https://api.worldbank.org/v2/country/{country}/indicator/{code}",
#                         ttl="slow", params={"format": "json", "per_page": 100})
#     return {"fetched_at": at, "points": [...]}

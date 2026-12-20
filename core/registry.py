"""The plug-in registry. A data source registers API routes with @route.

    from core.registry import route

    @route("fred/series", "One FRED series as dates and values")
    def series(id):            # query-string parameters become arguments
        return {...}           # anything JSON-serialisable

The route is then served at /api/fred/series?id=UNRATE.
"""
import importlib
import inspect
import pkgutil

ROUTES = {}


def route(path, description=""):
    def wrap(fn):
        ROUTES[path] = {"fn": fn, "description": description,
                        "params": list(inspect.signature(fn).parameters)}
        return fn
    return wrap


def load_sources():
    """Import every module in sources/ so their routes register themselves."""
    import sources
    for mod in pkgutil.iter_modules(sources.__path__):
        if not mod.name.startswith("_"):
            importlib.import_module(f"sources.{mod.name}")
    return ROUTES

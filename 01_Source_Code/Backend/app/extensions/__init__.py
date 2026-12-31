"""The extensions of the brief. Every folder in here is found and loaded by itself.

``app/extensions/<name>/__init__.py`` registers its hooks, and ``router.py`` with a variable ``router`` gets the address
``/api/extensions/<name>``.
"""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec
import logging
from pkgutil import iter_modules

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import REPO_ROOT, Settings

PREFIX = "/api/extensions"
CONSOLE = REPO_ROOT / "Other_Files" / "extension-console"
logger = logging.getLogger(__name__)


def load(app: FastAPI, settings: Settings) -> list[str]:
    """Load every extension and the console. A broken extension stops the start: a test must see it, not a citizen."""
    from app.extensions import clock

    app.include_router(clock.router, prefix=PREFIX)
    names = [module.name for module in iter_modules(__path__) if module.ispkg]
    for name in names:
        import_module(f"{__name__}.{name}")
        if find_spec(f"{__name__}.{name}.router"):
            router = import_module(f"{__name__}.{name}.router").router
            app.include_router(router, prefix="" if router.prefix.startswith(PREFIX) else f"{PREFIX}/{name}")
    if settings.is_development_env() and CONSOLE.is_dir():
        app.mount("/extension-console", StaticFiles(directory=CONSOLE, html=True), name="extension-console")
    return names

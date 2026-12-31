"""Reads the official pages of the schemes again and again, and says what changed there.

It never rewrites a fact by itself: a changed page puts a note on the scheme until a person has checked
``data/schemes.json``, and a scheme that is new on a list is shown with its official name and link only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import html
import logging
import re
import threading
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import store
from app.services import schemes

logger = logging.getLogger(__name__)

LISTS = (
    "https://nanded.gov.in/en/schemes/",
    "https://nanded.gov.in/en/schemes/page/2/",
    *(f"https://sjsa.maharashtra.gov.in/en/schemes-programmes/page/{page}/" for page in range(1, 8)),
)
_HOSTS = {"nanded.gov.in", "sjsa.maharashtra.gov.in"}
_LARGEST = 3_000_000
_PAUSE = 1.0  # Between two pages, so that a small government server does not notice us.
_LINK = re.compile(r'<a\b([^>]*href="(https://[a-z.]+/en/scheme/[a-z0-9-]+/)"[^>]*)>(.*?)</a>', re.DOTALL | re.IGNORECASE)
_SPOKEN = re.compile(r'aria-label="([^"]+)"', re.IGNORECASE)
_NO_NAME = re.compile(r"^(?:view details(?: (?:about|of))?|details|read more|view|more)(?:\s+|$)|,?\s*view details$", re.IGNORECASE)
_NOT_TEXT = re.compile(r"<!--.*?-->|<(script|style)\b.*?</\1>", re.DOTALL | re.IGNORECASE)
_STATE, _PAGE, _NEW = "scheme_watch", "scheme_page", "scheme_new"


def _plain(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", _NOT_TEXT.sub(" ", markup)))).strip()


def _text(page: str) -> str | None:
    """The words of the page itself, without its menus. None: this is not the page that we know."""
    main = re.search(r"<main\b.*?</main>", page, re.DOTALL | re.IGNORECASE)
    text = _plain(main.group(0)) if main else ""
    return text if len(text) > 200 else None


def _read(client: httpx.Client, url: str) -> str | None:
    """Only from the hosts above, also after a redirect."""
    if urlparse(url).hostname not in _HOSTS:
        return None
    try:
        with client.stream("GET", url) as answer:
            if answer.status_code != 200 or answer.url.host not in _HOSTS:
                return None
            content = b""
            for part in answer.iter_bytes():
                content += part
                if len(content) > _LARGEST:
                    return None
        return content.decode("utf-8", "replace")
    except httpx.HTTPError as exc:
        logger.warning("A scheme page could not be read (%s)", type(exc).__name__)
        return None


def _on_list(page: str) -> dict[str, str]:
    """Address and name of every scheme on a list. Many links only say "Details"; then the name stands in their label."""
    found: dict[str, str] = {}
    for tag, url, inside in _LINK.findall(page):
        spoken = _SPOKEN.search(tag)
        names = [_NO_NAME.sub("", _plain(text)) for text in (inside, spoken.group(1) if spoken else "")]
        name = max([found.get(url, ""), *names], key=len)
        found[url] = name[:200]
    return {url: name or urlparse(url).path.strip("/").rsplit("/", 1)[-1].replace("-", " ").capitalize() for url, name in found.items()}


def _slug(url: str) -> str:
    return urlparse(url).hostname + urlparse(url).path


def check(repo: DatabaseRepository, client: httpx.Client, stop: threading.Event | None = None) -> dict[str, int]:
    """One round. The first round only learns how the pages look."""
    stop = stop or threading.Event()
    now = datetime.now(timezone.utc).isoformat()
    count = {"read": 0, "changed": 0, "new": 0}
    for scheme in schemes.all_schemes():
        page = _read(client, scheme["source_url"])
        text = _text(page) if page else None
        if text:
            count["read"] += 1
            seen = hashlib.sha256(text.encode()).hexdigest()
            old = store.get(repo, _PAGE, scheme["id"])
            # A newly checked catalogue is the new beginning.
            if old is None or old["data"].get("checked_on") != schemes.checked_on():
                store.put(repo, _PAGE, scheme["id"], {"hash": seen, "changed_at": None, "checked_on": schemes.checked_on()})
            elif old["data"]["hash"] != seen:
                store.put(repo, _PAGE, scheme["id"], {**old["data"], "hash": seen, "changed_at": now})
                count["changed"] += 1
        if stop.wait(_PAUSE):
            return count
    ours = {_slug(scheme["source_url"]) for scheme in schemes.all_schemes()}
    for address in LISTS:
        page = _read(client, address)
        if page:
            count["read"] += 1
            # Each list has its own beginning: one that could not be read at first is not full of news later.
            first = store.get(repo, _STATE, address) is None
            for url, name in _on_list(page).items():
                if urlparse(url).hostname not in _HOSTS or _slug(url) in ours:
                    continue
                if store.put_once(repo, _NEW, _slug(url), {"url": url, "title": name, "found_at": None if first else now}) and not first:
                    count["new"] += 1
            store.put(repo, _STATE, address, {"read_at": now})
        if stop.wait(_PAUSE):
            return count
    if count["read"]:
        store.put(repo, _STATE, "last", {"read_at": now})
    return count


def news(repo: DatabaseRepository, days: int = 60) -> dict[str, Any]:
    """When the pages were last read, which ones changed since our check, and what is new on the official lists."""
    last = store.get(repo, _STATE, "last")
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    changed = {
        row["key"]: row["data"]["changed_at"]
        for row in store.find(repo, _PAGE)
        if row["data"].get("changed_at") and row["data"].get("checked_on") == schemes.checked_on()
    }
    new = [row["data"] for row in store.find(repo, _NEW) if (row["data"].get("found_at") or "") > since]
    return {
        "read_at": last["data"]["read_at"] if last else None,
        "changed": changed,
        "new": sorted(new, key=lambda one: one["found_at"], reverse=True)[:10],
    }


def _due(repo: DatabaseRepository, hours: float) -> bool:
    last = store.get(repo, _STATE, "last")
    return last is None or datetime.fromisoformat(last["data"]["read_at"]) <= datetime.now(timezone.utc) - timedelta(hours=hours)


def start(repo: DatabaseRepository, cfg: Settings, stop: threading.Event) -> threading.Thread:
    """In a thread of its own: a slow government server never holds up the deadlines of the complaints."""

    def run() -> None:
        wait = 20.0
        while not stop.wait(wait):
            wait = 900.0
            try:
                if _due(repo, cfg.scheme_watch_hours):
                    with httpx.Client(timeout=20, follow_redirects=True, max_redirects=3) as client:
                        logger.info("Scheme pages: %s", check(repo, client, stop))
            except Exception as exc:
                logger.error("Reading the scheme pages failed (%s)", type(exc).__name__)

    thread = threading.Thread(target=run, name="scheme-watch", daemon=True)
    thread.start()
    return thread

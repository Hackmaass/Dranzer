"""What an extension does when something happens to a case. Everything runs after the case is saved.

    @on("case_filed")       (repo, cfg, case)
    @on("status_changed")   (repo, cfg, case, before)   before: the old status, as text
    @on("disputed")         (repo, cfg, case)
    @on("sweep")            (repo, cfg, now)

A server that stops between saving and the hook loses that call, so a hook that must not be missed looks again in "sweep".
"""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any, TypeVar

EVENTS = ("case_filed", "status_changed", "disputed", "sweep")
Hook = TypeVar("Hook", bound=Callable[..., Any])
_hooks: dict[str, list[Callable[..., Any]]] = {event: [] for event in EVENTS}
logger = logging.getLogger(__name__)


def on(event: str) -> Callable[[Hook], Hook]:
    waiting = _hooks[event]  # A wrong name fails at once.

    def register(hook: Hook) -> Hook:
        waiting.append(hook)
        return hook

    return register


def fire(event: str, repo: Any, cfg: Any, *more: Any) -> None:
    """One failing hook never stops the others or the case. The log names the hook and the kind of fault, not the case."""
    for hook in list(_hooks[event]):
        try:
            hook(repo, cfg, *(dict(item) if isinstance(item, dict) else item for item in more))
        except Exception as exc:
            logger.error("Extension %s failed at %s (%s)", hook.__module__, event, type(exc).__name__)

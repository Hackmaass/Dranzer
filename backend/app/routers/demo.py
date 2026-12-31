"""The way to the second server for the guided demo. It has made-up cases in memory, and no key, database or phone line.

The browser only ever talks to the real server. This passes on the few addresses the two apps need, and nothing of the real
server goes along: no cookie, no address of the visitor, no setting. Without ``DEMO_SERVER_URL`` there is no demo.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
import httpx

from app.config import Settings, get_settings
from app.security import extract_client_ip

AWAY = "The demo is away right now. Please try again in a minute."
MOST_BYTES = 12 * 1024 * 1024  # One photo of 10 MB with its form.
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/demo", include_in_schema=False)

_PASSED_ON = re.compile(
    r"api/(auth/citizen|auth/officer/(demo|me|logout)|district|categories|departments|schemes|chat|tts|media/upload|grievances|field"
    r"|audit-logs|work-orders|admin|extensions/(escalation|evidence|hotspots|policy|security|silence|tasks))(/|$)"
)
# What would change the demo for everybody else, or belongs to a phone line.
_KEPT_BACK = re.compile(r"api/admin/(officers|drill|demo-scenarios|extension-show)(/|$)|api/grievances/[^/]+/voice-gather$")
_PLAIN = re.compile(r"[A-Za-z0-9_.:-]+(/[A-Za-z0-9_.:-]+)*/?")
_ASKS_WITH = ("authorization", "content-type", "accept")
_ANSWERS_WITH = ("content-type", "content-disposition", "cache-control", "retry-after", "x-tts-provider", "x-tts-language")


def _allowed(method: str, path: str) -> bool:
    if not _PLAIN.fullmatch(path) or ".." in path or not _PASSED_ON.match(path) or _KEPT_BACK.match(path):
        return False
    return method == "GET" or not path.startswith("api/extensions/policy")


async def demo_client(request: Request, cfg: Settings = Depends(get_settings)) -> httpx.AsyncClient | None:
    if not cfg.demo_server_url:
        return None
    state = request.app.state
    if not getattr(state, "demo_client", None):
        # The live updates send a sign of life every few seconds, so a silent minute means that the demo is gone.
        state.demo_client = httpx.AsyncClient(
            base_url=cfg.demo_server_url, timeout=httpx.Timeout(60, connect=3), trust_env=False,
            limits=httpx.Limits(max_connections=200),
        )
    return state.demo_client


async def _body(request: Request) -> bytes:
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > MOST_BYTES:
            raise HTTPException(status_code=413, detail="This file is too large.")
    return bytes(body)


@router.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "DELETE"])
async def pass_on(
    path: str,
    request: Request,
    cfg: Settings = Depends(get_settings),
    client: httpx.AsyncClient | None = Depends(demo_client),
) -> StreamingResponse:
    if not client or not _allowed(request.method, path):
        raise HTTPException(status_code=404, detail="Not Found")
    ok, wait = request.app.state.demo_limiter.consume_attempt(extract_client_ip(request, cfg))
    if not ok:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment.", headers={"Retry-After": str(wait)})
    asked = client.build_request(
        request.method, f"/{path}", params=request.query_params, content=await _body(request),
        headers={name: request.headers[name] for name in _ASKS_WITH if name in request.headers},
    )
    try:
        answer = await client.send(asked, stream=True)
    except httpx.HTTPError as exc:
        logger.warning("The demo server did not answer (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail=AWAY, headers={"Retry-After": "10"}) from None

    async def parts() -> AsyncIterator[bytes]:
        try:
            async for part in answer.aiter_bytes():
                yield part
        except httpx.HTTPError:
            return  # The browser connects again by itself.
        finally:
            await answer.aclose()

    return StreamingResponse(
        parts(), status_code=answer.status_code,
        headers={name: answer.headers[name] for name in _ANSWERS_WITH if name in answer.headers} | {"X-Accel-Buffering": "no"},
    )

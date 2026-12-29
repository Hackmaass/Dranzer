"""Langfuse traces: what the system decided and why, never what the citizen said.

Only the fields listed here leave the server. Anything else is replaced by "[WITHHELD]", so a new
field stays private until someone decides that it is safe.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from functools import lru_cache
import threading
from typing import Any
import uuid

from langfuse import Langfuse
from langfuse.span_filter import is_langfuse_span
from opentelemetry.context import Context, attach, detach

from app.config import Settings
from app.security import scrub_dict_for_trace
from app.services.ai_client import start

_LINK_SECONDS = 1.5  # The first link needs one question to Langfuse. Nobody waits longer for it.


@lru_cache(maxsize=1)
def _connection(public_key: str, secret_key: str, address: str) -> Langfuse:
    """One for all cases: it remembers the project, which every link needs. Only our own steps are sent."""
    return Langfuse(
        public_key=public_key, secret_key=secret_key, base_url=address, timeout=5, should_export_span=is_langfuse_span
    )


def connect(settings: Settings) -> Langfuse | None:
    if not settings.has_langfuse:
        return None
    return _connection(settings.langfuse_public_key.strip(), settings.langfuse_secret_key.strip(), settings.langfuse_address)


def forget_connection() -> None:
    _connection.cache_clear()


def _link(client: Langfuse, trace_id: str) -> str | None:
    try:
        return start(lambda: client.get_trace_url(trace_id=trace_id)).result(timeout=_LINK_SECONDS)
    except Exception:
        return None  # The steps are still recorded. Only the link is missing.


def warm_up(settings: Settings) -> None:
    """At the start of the server, so that the first case gets its link at once."""
    client = connect(settings)
    if client is not None:
        start(lambda: client.get_trace_url(trace_id="0" * 32))


def _safe_flush(client: Langfuse) -> None:
    """Flush buffered Langfuse telemetry without blocking API responses."""
    try:
        client.flush()
    except Exception:
        pass


_SAFE = frozenset(
    """grievance_id language category_id service department_id taluka status priority priority_points
    confidence_score category_sensitive category_identity_hiding auto_resolution_allowed human_review_required
    ai_auto_closed policy_rule rules_version location_precision retrieved_case_ids duplicate_group_id
    duplicate_cluster_size duplicate_candidate_ids sla_days due_at sla_risk_score sla_alert_status
    work_order_id work_order_status explained_by_model sorted_by says event tool allowed security_rules""".split()
)
# What the problem is about and where. For a private case even this says too much.
_HINTS = frozenset({"category_id", "service", "department_id", "taluka", "priority_points", "language", "says"})


def safe_for_trace(payload: dict[str, Any], *, private: bool = False) -> dict[str, Any]:
    allowed = _SAFE - _HINTS if private else _SAFE
    clean = scrub_dict_for_trace(payload)
    return {key: value if key in allowed else "[WITHHELD]" for key, value in clean.items()}


class TraceSession:
    """Manages one end-to-end grievance pipeline trace with child node spans."""

    def __init__(
        self, settings: Settings, *, grievance_id: str, private: bool = False,
        name: str = "takrarsathi_grievance_pipeline", continues: str | None = None,
    ) -> None:
        """``continues``: the trace of the case, so that one trace shows its whole life."""
        self.private = private
        self.name = name
        # A case that was filed without Langfuse has a number of ours, which Langfuse does not know.
        self._continues = continues if continues and not continues.startswith("local-") else None
        self.settings = settings
        self.grievance_id = grievance_id
        self.trace_id: str = f"local-{uuid.uuid4().hex[:16]}"
        self.trace_url: str | None = None
        self._client = connect(settings)
        self._root_cm: Any = None
        self._root_span: Any = None
        self._request: Any = None

    def _publish(self) -> None:
        """Every step says it. The steps travel in several parcels, and in one copy that Langfuse keeps, a later
        parcel without the mark makes the trace private again."""
        if self._client is not None and not self.private:
            with suppress(Exception):
                self._client.set_current_trace_as_public()

    def __enter__(self) -> TraceSession:
        if self._client is not None:
            # The web server makes a step of its own around every request. It is not sent, so ours starts a new trace.
            self._request = attach(Context())
            try:
                self._root_cm = self._client.start_as_current_observation(
                    name=self.name,
                    as_type="agent",
                    **({"trace_context": {"trace_id": self._continues}} if self._continues else {}),
                    input={"grievance_id": self.grievance_id},
                    metadata={"project": "HackFusion-4.0", "brand": "Takrarsathi"},
                )
                self._root_span = self._root_cm.__enter__()
                self._publish()
                tid = self._client.get_current_trace_id()
                if tid:
                    self.trace_id = tid
                    self.trace_url = None if self.private else _link(self._client, tid)
            except Exception:
                self._root_cm = None
                self._root_span = None
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            self._close()
        finally:
            if self._request is not None:
                detach(self._request)
                self._request = None

    def _close(self) -> None:
        if self._root_cm is not None:
            try:
                self._root_cm.__exit__(None, None, None)  # The error text could quote the citizen.
            finally:
                if self._client is not None:
                    client_ref = self._client
                    # Flush traces off the request thread so HTTP responses return without network stall
                    threading.Thread(
                        target=lambda: _safe_flush(client_ref),
                        daemon=True,
                    ).start()

    @contextmanager
    def span(
        self,
        *,
        name: str,
        as_type: str = "chain",
        input_data: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Record a child span with automatic PII scrubbing on inputs and outputs."""
        safe_in = safe_for_trace(input_data or {}, private=self.private)
        output_bucket: dict[str, Any] = {}
        if self._client is None or self._root_span is None:
            yield output_bucket
            return

        cm = None
        obs = None
        try:
            cm = self._client.start_as_current_observation(
                name=name,
                as_type=as_type,  # type: ignore[arg-type]
                input=safe_in,
            )
            obs = cm.__enter__()
            self._publish()
        except Exception:
            cm = None
            obs = None

        try:
            yield output_bucket
        except Exception as exc:
            if obs is not None:
                try:
                    obs.update(level="ERROR", status_message=type(exc).__name__)
                except Exception:
                    pass
            raise
        finally:
            if cm is not None:
                if obs is not None and output_bucket:
                    try:
                        obs.update(output=safe_for_trace(output_bucket, private=self.private))
                    except Exception:
                        pass
                try:
                    cm.__exit__(None, None, None)
                except Exception:
                    pass

    def finalize_output(self, output_data: dict[str, Any]) -> None:
        """Attach sanitized final pipeline outcome to the root trace span."""
        if self._root_span is not None:
            try:
                self._root_span.update(output=safe_for_trace(output_data, private=self.private))
            except Exception:
                pass

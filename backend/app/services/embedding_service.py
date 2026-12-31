"""Multimodal embedding service using Gemini Embedding 2 (768-dim unified vector space)."""

from __future__ import annotations

import hashlib
import math
from typing import Any

from google.genai import types

from app.config import Settings
from app.security import scrub_pii
from app.services.ai_client import ask_twice_if_slow, gemini_client
from app.services.media_service import decode_audio_payload


# Most answers take 0.3 to 0.6 seconds. Now and then one hangs while the next one comes at once.
_PATIENCE, _SECONDS = 1.2, 6.0


# They stand in every sentence, so sharing one says nothing about the problem or the place.
_SMALL_WORDS = frozenset("a an the and or of on in at to for from with by is are was were be been has have had it its this that there".split())


def _deterministic_fallback_embedding(text: str, dims: int = 768) -> list[float]:
    """Generate a deterministic unit vector for offline tests without a Gemini key."""
    vec = [0.0] * dims
    words = (text or "grievance").lower().split()
    tokens = [t for t in words if t not in _SMALL_WORDS] or words
    if not tokens:
        tokens = ["grievance"]
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dims
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


class EmbeddingService:
    """Embeds text, audio, and image complaints into the shared 768-dim vector space."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = gemini_client(settings)

    def embed_complaint(
        self,
        *,
        english_text: str,
        audio_base64: str | None = None,
        audio_mime_type: str | None = None,
        image_bytes: bytes | None = None,
        image_mime_type: str | None = None,
        task_type: str = "RETRIEVAL_QUERY",
    ) -> list[float] | None:
        """Search numbers for similar cases. None: the service is away, and the search goes by words and place."""
        safe_text = scrub_pii(english_text or "")
        if self._client is None:
            return _deterministic_fallback_embedding(
                safe_text, dims=self.settings.embedding_dimensions
            )

        contents: list[Any] = []
        if safe_text:
            contents.append(safe_text)
        if audio_base64:
            decoded = decode_audio_payload(audio_base64, audio_mime_type)
            if decoded is not None:
                raw_audio, norm_mime = decoded
                contents.append(types.Part.from_bytes(data=raw_audio, mime_type=norm_mime))
        if image_bytes:
            contents.append(
                types.Part.from_bytes(data=image_bytes, mime_type=image_mime_type or "image/jpeg")
            )

        if not contents:
            contents = ["civic grievance"]

        def ask() -> list[float]:
            resp = self._client.models.embed_content(
                model=self.settings.gemini_embedding_model,
                contents=contents,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.settings.embedding_dimensions,
                ),
            )
            vector = [float(v) for v in resp.embeddings[0].values]
            if len(vector) != self.settings.embedding_dimensions or not all(map(math.isfinite, vector)):
                raise ValueError("The embedding has the wrong shape")
            return vector

        return ask_twice_if_slow(ask, patience=_PATIENCE, seconds=_SECONDS)

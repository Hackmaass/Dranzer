"""Gemini 2.5 Flash service for multilingual text/audio/vision intake and admin explanations."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from google import genai
from google.genai import types

from app.config import Settings
from app.security import scrub_pii
from app.services.geo_service import NANDED_TALUKA_CENTROIDS
from app.services.media_service import decode_audio_payload

logger = logging.getLogger(__name__)

_KEYWORD_CATEGORY_HINTS: list[tuple[tuple[str, ...], str]] = [
    (("exposed wire", "exposed electric wire", "live wire", "live electric", "electric wire", "electric shock", "short circuit", "sparking wire", "sparking", "तार", "करंट", "बिजली", "स्पार्किंग", "वीज"), "C010"),
    (("harassment", "stalking", "women safety", "molest", "eve teasing", "महिला", "छेड़छाड़", "छेडछाड", "पाठलाग"), "C017"),
    (("child", "minor", "child labour", "child abuse", "बाल", "मुलगा", "मुलगी"), "C018"),
    (("threat", "attack", "violence", "weapon", "assault", "public safety", "धमकी", "हल्ला"), "C026"),
    (("medical", "hiv", "confidential", "abortion", "mental health", "clinic privacy", "गोपनीय"), "C030"),
    (("wrong department", "misrouted"), "C028"),
    (("repeated", "unresolved", "still not fixed", "पुन्हा", "बार बार"), "C029"),
    (("storm", "flooding", "cyclone", "पूर", "वादळ", "अतिवृष्टी"), "C027"),
    (("streetlight", "street light", "lamp", "dark road", "दिवा", "बत्ती", "अंधार", "अंधारात"), "C009"),
    (("footpath", "sidewalk", "pavement", "पदपथ"), "C002"),
    (("pothole", "tar road", "damaged road", "खड्डा", "खड्डे", "रस्ता", "सड़क"), "C001"),
    (("dirty water", "contaminated", "muddy", "water quality", "अस्वच्छ पाणी", "गंदा पानी", "दुर्गंधी"), "C005"),
    (("irregular water", "no water", "water supply", "पानी सप्लाई", "अनियमित पाणी", "नल", "पाणी पुरवठा"), "C004"),
    (("leak", "pipeline", "pipe", "water leaking", "पाइप", "पाईपलाईन", "गळती", "लीकेज"), "C003"),
    (("drain", "drainage", "waterlogging", "sewer", "नाला", "गटार", "नाली"), "C008"),
    (("dump", "litter", "garbage pile", "open dumping", "कचरा ढीग"), "C007"),
    (("garbage", "waste", "trash", "waste collection", "कचरा", "कचरा गाडी"), "C006"),
    (("toilet", "sanitation", "स्वच्छता", "शौचालय"), "C012"),
    (("hospital", "phc", "health centre", "doctor", "दवाखाना", "अस्पताल", "आरोग्य केंद्र"), "C011"),
    (("land record", "mutation", "ferfar", "फेरफार"), "C014"),
    (("certificate", "residence", "revenue", "record", "प्रमाणपत्र", "दाखला", "उत्पन्नाचा"), "C013"),
    (("gram panchayat", "gramsevak", "panchayat", "ग्रामपंचायत", "ग्रामसेवक"), "C015"),
    (("park", "garden", "playground", "उद्यान", "बगीचा"), "C016"),
    (("welfare", "pension", "scheme", "योजना", "पेन्शन"), "C019"),
    (("school", "classroom", "शालेय", "शाळा", "स्कूल", "वर्ग"), "C020"),
    (("bus", "shelter", "bus stop", "transport", "बस"), "C021"),
    (("canal", "irrigation", "कालवा", "सिंचन"), "C023"),
    (("crop", "fertilizer", "agriculture", "शेती", "किसान", "खत", "शेतकरी", "पीक"), "C022"),
    (("veterinary", "livestock", "cattle", "पशु", "वैद्यकीय"), "C024"),
    (("ration", "pds", "grain", "wheat", "rice", "राशन", "रेशन", "धान्य"), "C025"),
]


def _matches_keyword(text: str, kw: str) -> bool:
    """Match keywords on word/script boundaries to avoid mid-word collisions ('park' != 'sparking', 'पूर' != 'अर्धापूर')."""
    if any("\u0900" <= ch <= "\u097f" for ch in kw):
        return re.search(rf"(?<![\u0900-\u097f]){re.escape(kw)}(?![\u0900-\u097f])", text) is not None
    return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?:s|es|ed|ing)?(?![a-z0-9])", text) is not None


class GeminiService:
    """Handles multimodal complaint understanding, translation, vision checks, and explanations."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = (
            genai.Client(api_key=settings.gemini_api_key) if settings.has_gemini else None
        )

    def _heuristic_intake(
        self,
        *,
        complaint_text: str,
        categories: list[dict[str, Any]],
        taluka: str | None,
        locality: str | None,
        has_audio: bool,
        has_image: bool,
        language: str,
    ) -> dict[str, Any]:
        cat_map = {c["category_id"]: c for c in categories}
        safe_text = scrub_pii(complaint_text or "").strip()
        if not safe_text and has_audio:
            # Never default untranscribed audio to C001 (Potholes); route to coordination review with low confidence.
            fallback_cid = "C028" if "C028" in cat_map else (categories[0]["category_id"] if categories else "C028")
            cat = cat_map.get(fallback_cid, {})
            return {
                "detected_language": language if language != "auto" else "mr",
                "transcript_text": "[Voice recording needs manual text verification]",
                "english_complaint_text": "Spoken audio complaint awaiting manual transcript and category verification.",
                "suggested_category_id": cat.get("category_id", fallback_cid),
                "urgency": "MEDIUM",
                "sentiment": "Concerned",
                "confidence_score": 0.35,
                "missing_details": [
                    "Voice audio could not be transcribed automatically; please edit transcript text and pick the matching category before submitting."
                ],
                "ai_summary": f"Voice grievance awaiting citizen transcript confirmation in {locality or taluka or 'Nanded'}.",
                "ai_image_assessment": (
                    "AI Visual Assessment (Recommendation Only, not verified fact): Complaint attachment received for officer review."
                    if has_image
                    else None
                ),
            }

        lower = safe_text.lower()

        matched_id: str | None = None
        matched_conf = 0.55
        for keywords, cid in _KEYWORD_CATEGORY_HINTS:
            if any(_matches_keyword(lower, kw) for kw in keywords):
                matched_id = cid
                matched_conf = 0.90
                break

        if matched_id is None:
            matched_id = "C028" if "C028" in cat_map else (categories[0]["category_id"] if categories else "C028")

        cat = cat_map.get(matched_id) or (categories[0] if categories else {})

        detected_lang = language if language != "auto" else (
            "mr" if any("\u0900" <= ch <= "\u097f" for ch in safe_text) else "en"
        )
        missing: list[str] = []
        if not taluka:
            missing.append("Broad taluka (defaulted to Nanded if unspecified)")
        if not locality:
            missing.append("Nearby locality or landmark")
        if len(safe_text.strip()) < 20:
            missing.append("More detail about when the issue started or severity")
        if matched_conf < 0.85:
            missing.append("Low automatic confidence — verify suggested category before confirming")

        img_note = (
            "AI Visual Assessment (Recommendation Only, not verified fact): Complaint attachment received for officer review."
            if has_image
            else None
        )

        return {
            "detected_language": detected_lang,
            "transcript_text": safe_text,
            "english_complaint_text": safe_text,
            "suggested_category_id": cat.get("category_id", matched_id),
            "urgency": cat.get("default_priority", "MEDIUM"),
            "sentiment": "Urgent" if cat.get("sensitive") else "Concerned",
            "confidence_score": matched_conf,
            "missing_details": missing,
            "ai_summary": f"{cat.get('subcategory', 'Civic issue')} reported in {locality or taluka or 'Nanded'}.",
            "ai_image_assessment": img_note,
        }

    def analyze_intake(
        self,
        *,
        complaint_text: str,
        categories: list[dict[str, Any]],
        taluka: str | None = None,
        locality: str | None = None,
        language: str = "auto",
        audio_base64: str | None = None,
        audio_mime_type: str | None = None,
        image_bytes: bytes | None = None,
        image_mime_type: str | None = None,
    ) -> dict[str, Any]:
        """Convert text/audio/image complaint into a structured English draft (PII scrubbed)."""
        scrubbed_input = scrub_pii(complaint_text or "")
        if self._client is None:
            return self._heuristic_intake(
                complaint_text=scrubbed_input,
                categories=categories,
                taluka=taluka,
                locality=locality,
                has_audio=bool(audio_base64),
                has_image=bool(image_bytes),
                language=language,
            )

        category_catalog = "\n".join(
            f"- {c['category_id']}: {c['category']} -> {c['subcategory']}"
            for c in categories
        )
        taluka_list = ", ".join(NANDED_TALUKA_CENTROIDS.keys())
        prompt = f"""
You are Nivaran's Civic Grievance Intake Agent for Nanded district, Maharashtra.
Analyze the citizen's complaint (text, optional spoken audio in Marathi/Hindi/Marathwada dialect/Hinglish/English, and/or optional photo).
Audio guidance:
- Listen carefully to Marathi, Hindi, Hinglish, or rural spoken audio; transcribe verbatim in original script into transcript_text before normalizing accurately into english_complaint_text.
- Canonical Nanded talukas: {taluka_list}.
- If audio is silent or unintelligible and complaint_text is empty, set confidence_score <= 0.40 and add a missing_details note asking the citizen to type or re-record. Never fabricate complaint details.
NEVER include personal names, phone numbers, emails, or house numbers in any output field.

Allowed Categories (choose the single best category_id):
{category_catalog}

User hints:
- Language hint: {language}
- Taluka hint: {taluka or 'unknown'}
- Locality hint: {locality or 'unknown'}
- Text input: {scrubbed_input or '[Voice/Image only]'}

Return strict JSON matching this schema:
{{
  "detected_language": "en" | "mr" | "hi",
  "transcript_text": "exact clean transcript in original language (PII redacted)",
  "english_complaint_text": "accurate English translation/normalization for RAG search (PII redacted)",
  "suggested_category_id": "C001..C030",
  "urgency": "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
  "sentiment": "Calm" | "Concerned" | "Frustrated" | "Urgent" | "Distressed",
  "confidence_score": 0.0 to 1.0,
  "missing_details": ["list any missing location/timeframe/severity details"],
  "ai_summary": "concise 1-2 sentence neutral summary",
  "ai_image_assessment": "null if no image, else 'AI Visual Assessment (Recommendation Only): ...'"
}}
"""
        parts: list[Any] = [prompt]
        if audio_base64:
            decoded_audio = decode_audio_payload(audio_base64, audio_mime_type)
            if decoded_audio is None or len(decoded_audio[0]) < 128:
                return self._heuristic_intake(
                    complaint_text=scrubbed_input,
                    categories=categories,
                    taluka=taluka,
                    locality=locality,
                    has_audio=True,
                    has_image=bool(image_bytes),
                    language=language,
                )
            raw_audio, norm_audio_mime = decoded_audio
            parts.append(types.Part.from_bytes(data=raw_audio, mime_type=norm_audio_mime))
        if image_bytes:
            parts.append(
                types.Part.from_bytes(
                    data=image_bytes,
                    mime_type=image_mime_type or "image/jpeg",
                )
            )

        try:
            resp = self._client.models.generate_content(
                model=self.settings.gemini_model,
                contents=parts,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            data = json.loads(resp.text)
            data["transcript_text"] = scrub_pii(str(data.get("transcript_text") or scrubbed_input))
            data["english_complaint_text"] = scrub_pii(
                str(data.get("english_complaint_text") or data["transcript_text"])
            )
            return data
        except Exception as exc:
            logger.warning("Gemini intake fallback triggered (%s)", type(exc).__name__)
            return self._heuristic_intake(
                complaint_text=scrubbed_input,
                categories=categories,
                taluka=taluka,
                locality=locality,
                has_audio=bool(audio_base64),
                has_image=bool(image_bytes),
                language=language,
            )

    def generate_admin_explanation(
        self,
        *,
        english_text: str,
        category: dict[str, Any],
        department: dict[str, Any],
        taluka: str,
        locality: str,
        retrieved_cases: list[dict[str, Any]],
        policy_gate_reason: str,
        sla_risk_score: float,
    ) -> str:
        """Produce a grounded officer-facing explanation with playbook steps."""
        case_refs = ", ".join(c["grievance_id"] for c in retrieved_cases[:3]) or "None"
        satisfied_notes = [
            f"{c['grievance_id']}: {c['resolution_text']}"
            for c in retrieved_cases
            if c.get("resolution_text")
        ][:3]

        fallback = (
            f"Issue: {scrub_pii(english_text)}\n"
            f"Routing: {category['category']} ({category['subcategory']}) -> {department['department_name']} "
            f"for {locality}, {taluka} (SLA: {category['sla_days']} days, Risk Score: {sla_risk_score:.2f}).\n"
            f"Policy Gate: {policy_gate_reason}\n"
            f"Supporting RAG Precedents ({case_refs}): "
            + ("; ".join(satisfied_notes) if satisfied_notes else "No prior resolutions retrieved.")
        )

        if self._client is None:
            return fallback

        prompt = f"""
You are assisting a District Grievance Officer on the Nivaran Admin Command Centre.
Write a clear, concise, factual briefing (max 140 words) with:
1. Plain-English issue summary and why {department['department_name']} ({category['category_id']}) fits.
2. What the retrieved historical precedents ({case_refs}) suggest as a 2-step action playbook.
3. Policy & SLA note: {policy_gate_reason} (SLA {category['sla_days']}d, predicted breach risk {sla_risk_score:.0%}).
Remember: treat all AI findings and retrieved precedents as recommendations, not verified facts. Do not invent facts or include PII.

Complaint (PII-scrubbed): {scrub_pii(english_text)}
Location: {locality}, {taluka}
Historical precedents: {json.dumps(retrieved_cases[:3], default=str)}
"""
        try:
            resp = self._client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.2),
            )
            return scrub_pii(resp.text.strip()) or fallback
        except Exception:
            return fallback

    def assess_before_after_repair(
        self,
        *,
        before_bytes: bytes | None,
        after_bytes: bytes,
        complaint_summary: str,
    ) -> str:
        """Advisory before/after visual verification check (recommendation only)."""
        disclaimer = "AI Visual Verification (Recommendation Only, not verified fact): "
        if self._client is None:
            return (
                disclaimer
                + "After-repair photo uploaded; officer and citizen confirmation remains authoritative."
            )

        parts: list[Any] = [
            (
                "Compare the grievance context and repair photo(s). State concisely whether the civic "
                "issue appears addressed. Begin strictly with 'AI Visual Verification (Recommendation Only): '. "
                f"Context: {scrub_pii(complaint_summary)}"
            )
        ]
        if before_bytes:
            parts.append(types.Part.from_bytes(data=before_bytes, mime_type="image/jpeg"))
        parts.append(types.Part.from_bytes(data=after_bytes, mime_type="image/jpeg"))

        try:
            resp = self._client.models.generate_content(
                model=self.settings.gemini_model,
                contents=parts,
                config=types.GenerateContentConfig(temperature=0.1),
            )
            text = resp.text.strip()
            if not text.startswith("AI Visual Verification"):
                text = disclaimer + text
            return text
        except Exception:
            return disclaimer + "Repair photo attached for human and citizen review."

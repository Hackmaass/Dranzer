"""Pydantic request and response schemas for Takrarsathi API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

# Longer than a one-minute recording or a full page. Without a limit one person can keep the server busy.
ComplaintText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=10_000)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class Incoming(BaseModel):
    """Anything sent to us. Characters that no database can store are left out first."""

    @model_validator(mode="before")
    @classmethod
    def _drop_broken_characters(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        return {
            key: value.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8") if isinstance(value, str) else value
            for key, value in data.items()
        }


class DemoTokenRequest(Incoming):
    role: str = "citizen"
    user_id: str | None = None
    name: str | None = None
    phone: str | None = None
    department_id: str | None = None


class CitizenOtpStartRequest(Incoming):
    phone: str = Field(min_length=8, max_length=32)


class CitizenOtpStartResponse(BaseModel):
    status: Literal["pending"] = "pending"
    message: str


class CitizenOtpVerifyRequest(Incoming):
    phone: str = Field(min_length=8, max_length=32)
    code: str = Field(min_length=4, max_length=12)
    name: str | None = Field(default=None, max_length=120)


class OfficerLogin(Incoming):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class RoleChoice(Incoming):
    role: str = Field(min_length=1, max_length=40)
    department_id: str | None = Field(default=None, max_length=20)
    taluka: str | None = Field(default=None, max_length=60)


class PasswordChange(Incoming):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class NewOfficer(Incoming):
    full_name: str = Field(max_length=120)
    username: str = Field(max_length=60)
    role: str = Field(max_length=40)
    department_id: str | None = Field(default=None, max_length=20)
    taluka: str | None = Field(default=None, max_length=100)


class OfficerChange(Incoming):
    """Only what is sent changes."""

    full_name: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=40)
    department_id: str | None = Field(default=None, max_length=20)
    taluka: str | None = Field(default=None, max_length=100)
    active: bool = True


class FieldWorkerRequest(Incoming):
    officer_id: str | None = Field(default=None, max_length=60)  # Nobody: take the work back.
    instruction: str = Field(default="", max_length=500)


class FieldDone(Incoming):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    after_attachment_id: str | None = Field(default=None, max_length=64)


class FieldCase(BaseModel):
    """What a field worker sees of a case."""

    grievance_id: str
    state: Literal["given", "started", "done"]
    service: str
    place: str
    taluka: str
    due: str
    late: bool
    urgent: bool
    private: bool
    words: str
    photo: bool
    after_photo: bool
    instruction: str
    note: str


class DemoTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Literal["citizen"]
    display_name: str
    auth_type: Literal["registered", "unverified", "anonymous"]
    is_anonymous: bool

    @model_validator(mode="after")
    def _validate_auth_invariants(self) -> "DemoTokenResponse":
        if self.is_anonymous != (self.auth_type == "anonymous"):
            raise ValueError("is_anonymous must match citizen auth_type.")
        return self


class CitizenStartRequest(Incoming):
    phone: str = Field(min_length=8, max_length=32)
    name: str | None = Field(default=None, max_length=120)


class CitizenStartResponse(BaseModel):
    """``code_sent``: ask for the code. ``signed_in``: this server cannot send codes, so the number stays unchecked."""

    status: Literal["code_sent", "signed_in"]
    session: DemoTokenResponse | None = None


class CategoryOut(BaseModel):
    category_id: str
    category: str
    subcategory: str
    responsible_department_id: str
    responsible_department: str
    default_assignee: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    default_priority: str
    auto_resolution_allowed: bool
    policy_note: str


class DepartmentOut(BaseModel):
    department_id: str
    department_name: str
    service_scope: str
    jurisdiction_type: str
    jurisdiction_mapping: str
    contact_email_demo: str
    contact_channel: str
    mock_webhook_id: str
    is_real_contact: bool
    notes: str | None = None


class HistoricalGrievanceOut(BaseModel):
    grievance_id: str
    complaint_text: str
    category_id: str
    category: str
    subcategory: str
    department_id: str
    broad_location_taluka: str
    broad_location_locality: str
    submission_date: date | str
    resolution_date: date | str | None = None
    status: str
    resolution_text: str | None = None
    citizen_feedback: str | None = None
    priority: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    resolution_actor: str
    ai_auto_closed: bool


class IntakeDraftRequest(Incoming):
    complaint_text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] = ""
    language: Literal["en", "mr", "hi", "auto"] = "auto"
    taluka: str | None = Field(default=None, max_length=100)
    locality: str | None = Field(default=None, max_length=200)
    geo_lat: Latitude | None = None
    geo_lng: Longitude | None = None
    attachment_id: str | None = None
    describe_photo: bool = False  # As in the chat: without it no AI sees the photo.
    image_url: str | None = None
    # A 60-second recording is about 1.5 MB of base64.
    audio_base64: str | None = Field(default=None, max_length=8_000_000)
    audio_mime_type: str | None = None
    audio_seconds: float | None = Field(default=None, ge=0, le=120)
    # Sent once, with the answer to follow_up_question. After that no question is asked again.
    follow_up_answer: str | None = Field(default=None, max_length=1000)
    anonymous: bool = False


class IntakeDraftResponse(BaseModel):
    needs_clarification: bool = False
    detected_language: str
    transcript_text: str
    english_complaint_text: str
    suggested_category_id: str
    suggested_category: str
    suggested_subcategory: str
    broad_location_taluka: str
    broad_location_locality: str
    geo_lat: float | None = None
    geo_lng: float | None = None
    urgency: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    sentiment: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    missing_details: list[str] = Field(default_factory=list)
    ai_summary: str
    ai_image_assessment: str | None = None
    requires_human_review_preview: bool
    identity_hiding_preview: bool
    draft_token: str | None = None
    follow_up_question: str | None = None
    answer_preview: str | None = None  # Only for a simple question about the official directory.
    advisory_disclaimer: str = (
        "AI extraction and image analysis are recommendations only, not verified facts."
    )


class ChatRequest(Incoming):
    """One message of the citizen: words, a recording, a photo, a tapped button or a place."""

    message_id: str = Field(min_length=8, max_length=64)  # Made by the app. The same one again is the same message.
    language: Literal["en", "mr", "hi"] = "mr"
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    audio_base64: str | None = Field(default=None, max_length=8_000_000)
    audio_mime_type: str | None = Field(default=None, max_length=60)
    audio_seconds: float | None = Field(default=None, ge=0, le=120)
    attachment_id: str | None = Field(default=None, max_length=64)
    describe_photo: bool = False  # The person allowed the AI to look at this one photo. Without it the photo is only kept as proof.
    button: str | None = Field(default=None, max_length=80)
    lat: Latitude | None = None
    lng: Longitude | None = None
    place_refused: bool = False  # The phone could not or may not give its place.
    speak: bool = False  # Also send the answer as sound.

    @model_validator(mode="after")
    def _says_something(self) -> "ChatRequest":
        if not (self.text or self.audio_base64 or self.attachment_id or self.button):
            raise ValueError("Send words, a recording, a photo or a button.")
        return self


class ChatButton(BaseModel):
    id: str
    label: str


class ChatHelp(BaseModel):
    number: str
    label: str


class ChatDraft(BaseModel):
    """What the helper wrote down. Nothing is filed before the person says yes to it."""

    what: str
    place: str
    taluka: str  # In the person's language.
    taluka_id: str
    since: str
    photo: bool
    name_hidden: bool
    private: bool
    kind: str = ""  # The type from the official list, in the person's language. Empty: not clear yet, or private.
    urgency: Literal["", "LOW", "MEDIUM", "HIGH", "CRITICAL"] = ""
    sent: str = ""  # Of a separate public request: every word that the office will read.
    missing: list[Literal["place", "since"]] = []  # Asked, but the person does not know.


class ChatCase(BaseModel):
    grievance_id: str
    stage: Literal["received", "working", "fixed", "closed", "reopened"]
    service: str
    due: str
    due_at: str = ""  # The same date for counting the days. Older messages in the chat do not have it.
    late: bool
    answered: bool = False  # It was a question, answered from the official list. Nobody was sent out.


class ChatMessage(BaseModel):
    id: str
    sender: Literal["me", "helper"] = Field(alias="from")
    at: datetime
    text: str
    say: str | None = None  # What the voice reads, when that is more than the text.
    voice: bool = False
    photo: bool = False
    buttons: list[ChatButton] = Field(default_factory=list)
    needs: Literal["location"] | None = None
    help: list[ChatHelp] = Field(default_factory=list)
    draft: ChatDraft | None = None
    case: ChatCase | None = None


class ChatSpeech(BaseModel):
    audio_base64: str
    mime_type: str


class ChatHistory(BaseModel):
    messages: list[ChatMessage]


class ChatTurn(ChatHistory):
    speech: ChatSpeech | None = None


class GrievanceSubmitRequest(Incoming):
    raw_complaint_text: ComplaintText
    english_complaint_text: ComplaintText
    original_language: str = Field(default="en", max_length=20)
    category_id: str
    # Never filled in for the citizen: a wrong place sends the case to the wrong team.
    broad_location_taluka: str | None = Field(default=None, max_length=100)
    broad_location_locality: str | None = Field(default=None, max_length=200)
    geo_lat: Latitude | None = None
    geo_lng: Longitude | None = None
    attachment_id: str | None = None
    image_url: str | None = None
    ai_image_assessment: str | None = None
    # A 60-second recording is about 1.5 MB of base64.
    audio_base64: str | None = Field(default=None, max_length=8_000_000)
    audio_mime_type: str | None = None
    sentiment: str = Field(default="Neutral", max_length=50)
    confidence_score: float = Field(default=0.85, ge=0.0, le=1.0)
    anonymous: bool = False
    citizen_name: str | None = Field(default=None, max_length=120)
    citizen_phone: str | None = Field(default=None, max_length=32)
    citizen_email: str | None = Field(default=None, max_length=254)
    precise_address: str | None = Field(default=None, max_length=500)
    draft_token: str | None = Field(default=None, max_length=2000)
    # Answers to the questions of the active policy, by field_id. A wrong or missing one is asked later; nothing is lost.
    details: dict[str, Any] | None = Field(default=None, max_length=30)
    confirmed_by_citizen: bool = False
    answer_acknowledged: bool = False


class GrievanceOut(BaseModel):
    grievance_id: str
    vault_id: str | UUID | None = None
    duplicate_group_id: str | UUID | None = None
    anonymized_alias: str | None = None
    original_language: str
    raw_complaint_text: str
    english_complaint_text: str
    image_url: str | None = None
    before_media_version: str | None = None
    ai_image_assessment: str | None = None
    after_image_url: str | None = None
    after_media_version: str | None = None
    ai_verification_assessment: str | None = None
    category_id: str
    department_id: str
    assigned_officer: str
    broad_location_taluka: str
    broad_location_locality: str
    geo_lat: float | None = None
    geo_lng: float | None = None
    location_precision: str
    priority: str
    status: str
    sensitive: bool
    identity_hiding: bool
    auto_resolution_allowed: bool
    ai_summary: str
    ai_explanation: str
    sentiment: str | None = None
    confidence_score: float
    policy_gate_reason: str
    retrieved_case_ids: list[dict[str, Any]] | list[str] = Field(default_factory=list)
    sla_days: int
    due_at: datetime
    sla_risk_score: float
    sla_alert_status: str
    langfuse_trace_id: str | None = None
    langfuse_trace_url: str | None = None
    resolution_actor: str
    resolution_text: str | None = None
    ai_auto_closed: bool
    dispute_reason: str | None = None
    dispute_count: int = 0
    appeal: dict[str, Any] | None = None  # For the citizen: which level has the open appeal, and until when.
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class OfficerCaseOut(GrievanceOut):
    """What the office sees of a case. Never sent to the citizen."""

    case_notes: dict[str, Any] = Field(default_factory=dict)
    field: dict[str, Any] | None = None  # The field worker who has it, and how far the work is.
    linked_reports: int = 0  # Other reports that are probably about the same problem.


class GmailRequest(Incoming):
    kind: Literal["work_order", "reminder", "question"]
    to: str | None = Field(default=None, max_length=300)


class OpenLink(BaseModel):
    url: str


class DetailQuestion(Incoming):
    about: Literal["place", "since"]


class CallMade(BaseModel):
    status: str  # SIMULATED_SENT in mock mode. Then nobody was called.
    words: str  # What the computer voice says.


class AssignUpdateRequest(Incoming):
    department_id: str | None = None
    assigned_officer: str = Field(min_length=2, max_length=120)
    reason: str = Field(default="Reassigned by officer", max_length=1000)


class CategoryCorrectionRequest(Incoming):
    category_id: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=3, max_length=500)


class WorkOrderCompletionRequest(Incoming):
    summary: str = Field(min_length=3, max_length=1000)
    # JPEG, PNG or WebP in base64, at most 10 MB as a file.
    photo: str | None = Field(default=None, max_length=14_000_000)


class StatusUpdateRequest(Incoming):
    status: Literal[
        "Submitted",
        "In Review",
        "In Progress",
        "Resolved",
        "Closed",
        "Escalated",
    ]
    resolution_text: str | None = Field(default=None, max_length=2000)
    after_attachment_id: str | None = None
    after_image_url: str | None = None
    # A supervisor accepts a repair without the photos that the policy asks for, and says why.
    proof_exception: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)] | None = None


class BeforePhoto(Incoming):
    attachment_id: str = Field(max_length=64)


class DisputeRequest(Incoming):
    action: Literal["confirm", "dispute"]
    reason: str | None = Field(default=None, max_length=1000)
    reason_code: Literal["not_done", "partly", "wrong_note", "came_back"] | None = None  # An appeal with a chosen reason.


class WorkOrderCreateRequest(Incoming):
    grievance_id: str
    department_id: str | None = None
    notes: str = Field(default="Dispatched from Admin Command Centre", max_length=1000)


class DuplicateGroupUpdateRequest(Incoming):
    status: Literal["CONFIRMED", "DISMISSED"]


class TranscriptionRequest(Incoming):
    audio_base64: str = Field(min_length=1, max_length=8_000_000)
    audio_mime_type: str
    language: Literal["en", "mr", "hi", "auto"] = "auto"
    media_consent: bool = False
    anonymous: bool = False


class TTSRequest(Incoming):
    media_consent: bool | None = None
    private: bool = False
    text: str = Field(min_length=1, max_length=2000)
    language: Literal["en", "mr", "hi"] = "en"


class CitizenNotifyRequest(Incoming):
    channels: list[Literal["whatsapp", "sms", "voice_call", "email"]] = Field(
        default_factory=lambda: ["whatsapp"]
    )
    custom_message: str | None = Field(default=None, max_length=600)


class AssistantTurn(Incoming):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class CommandAssistantRequest(Incoming):
    question: str = Field(min_length=2, max_length=1500)
    active_grievance_id: str | None = None
    history: list[AssistantTurn] = Field(default_factory=list, max_length=12)

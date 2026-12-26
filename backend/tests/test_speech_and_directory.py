"""Network-free contract tests. Audio stubs do not measure speech quality."""
import base64
from io import BytesIO

import httpx
import pytest
from PIL import Image

from app.services.media_service import process_uploaded_image

CLIP = base64.b64encode(b"demo audio" * 30).decode()


@pytest.mark.parametrize("lang,example", [("mr", "रस्ता खचला"), ("hi", "पाइप फटा है"), ("en", "No water")])
def test_consent_and_voice_contract(client, citizen_headers, settings, monkeypatch, lang, example):
    settings.allow_cloud_media = True
    settings.sarvam_api_key = "offline-stub"
    recorded = []
    sound = b"ID3" + bytes(range(100))

    def post(url, **kw):
        recorded.append(url)
        assert kw["headers"]["api-subscription-key"] == "offline-stub"
        assert not kw["follow_redirects"]
        if url.endswith("/speech-to-text"):
            assert kw["data"]["language_code"] == lang + "-IN"
            assert kw["files"]["file"][2] == "audio/webm"
            payload = {"transcript": example, "language_code": lang + "-IN"}
        else:
            assert kw["json"]["language_code"] == lang + "-IN"
            assert kw["json"]["text"] == example
            payload = {"audios": [base64.b64encode(sound).decode()]}
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    url = "/api/media/transcribe"
    data = dict(audio_base64=CLIP, audio_mime_type="audio/webm;codecs=opus", language=lang)
    assert client.post(url, headers=citizen_headers, json=data).status_code == 403
    data["media_consent"] = True
    assert client.post(url, headers=citizen_headers, json={**data, "anonymous": True}).status_code == 403
    assert not recorded
    r = client.post(url, headers=citizen_headers, json=data)
    assert r.json()["transcript_text"] == example and r.json()["confirmation_required"]
    request = {"text":example, "language":lang, "media_consent":True}
    tts = client.post("/api/tts", headers=citizen_headers, json=request)
    assert tts.status_code == 200 and tts.content == sound
    assert client.post("/api/tts", headers=citizen_headers, json={**request, "private":True}).status_code == 204
    assert len(recorded) == 2
    assert client.get("/api/grievances/my", headers=citizen_headers).json() == []


def test_timeout_never_creates_speech_or_ticket(client, citizen_headers, settings, monkeypatch):
    settings.allow_cloud_media = True
    settings.sarvam_api_key = "offline-stub"

    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("vendor timeout")

    monkeypatch.setattr(httpx, "post", timeout)
    payload = {"audio_base64": CLIP, "audio_mime_type": "audio/mp4", "media_consent":True}
    assert client.post("/api/media/transcribe", headers=citizen_headers, json=payload).status_code == 503
    payload["audio_base64"] = "%%%invalid%%%"
    assert client.post("/api/media/transcribe", headers=citizen_headers, json=payload).status_code == 422
    assert client.post("/api/tts", headers=citizen_headers,
                       json={"text":"test", "media_consent":True}).status_code == 204
    draft = client.post("/api/grievances/intake-draft", headers=citizen_headers, json={
        "audio_base64":CLIP, "audio_mime_type":"audio/mp4", "language":"mr"
    }).json()
    assert draft["needs_clarification"] and draft["requires_human_review_preview"]
    assert not draft["transcript_text"] and not draft["suggested_category_id"]


def test_webp_copy_has_no_exif():
    im = Image.new("RGB", (2200, 240))
    metadata = im.getexif()
    metadata[270] = "personal notes"
    buf = BytesIO()
    im.save(buf, "JPEG", exif=metadata)
    copy = process_uploaded_image(buf.getvalue(), "image/jpeg", webp_copy=True)
    restored = Image.open(BytesIO(copy.data))
    assert restored.format == "WEBP" and restored.width <= 2048
    assert not restored.getexif() and copy.exif_stripped


def test_reference_cache_never_overrides_live_policy(client, settings, repo, monkeypatch, citizen_headers):
    settings.redis_rest_url = "https://cache.invalid"
    settings.redis_rest_token = "offline-stub"
    commands = []
    store = {}

    def command(url, **kw):
        cmd, key, *args = kw["json"]
        commands.append(cmd)
        if cmd == "SET":
            assert args[-2:] == ["EX", 60]
            store[key] = args[0]
        return httpx.Response(200, json={"result":store.get(key)}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", command)
    assert client.get("/api/categories").status_code == 200
    repo._categories["C001"]["sensitive"] = True
    assert client.get("/api/categories").status_code == 200
    res = client.post("/api/grievances/intake-draft", headers=citizen_headers,
                      json={"complaint_text":"Which department handles potholes?", "taluka":"Bhokar"}).json()
    assert res["identity_hiding_preview"] and not res["answer_preview"]
    assert commands == ["GET", "SET", "GET"]
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: (_ for _ in ()).throw(httpx.TimeoutException("down")))
    assert len(client.get("/api/departments").json()) == 20

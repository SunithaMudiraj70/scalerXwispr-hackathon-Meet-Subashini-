"""Tests for Sarvam STT/TTS adapters, missing-key handling, invalid audio, errors, caching, and demo mode."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.voice.base import (
    AudioInput,
    MissingAPIKeyError,
    SynthesisRequest,
    UnsupportedAudioFormatError,
    VoiceProviderError,
)
from app.voice.sarvam import SarvamSTTProvider, SarvamTTSProvider


def test_sarvam_providers_raise_clear_error_when_key_missing() -> None:
    stt = SarvamSTTProvider(api_key="")
    tts = SarvamTTSProvider(api_key="")

    with pytest.raises(MissingAPIKeyError):
        asyncio.run(stt.transcribe(AudioInput(audio_bytes=b"1234", language_code="te-IN")))

    with pytest.raises(MissingAPIKeyError):
        asyncio.run(tts.synthesize(SynthesisRequest(text="నమస్కారం", language_code="te-IN")))


def test_voice_endpoints_in_demo_and_forced_live_missing_key(tmp_path) -> None:
    settings = Settings(
        database_path=str(tmp_path / "voice.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    client = TestClient(create_app(settings))

    # Demo mode TTS works offline
    tts_demo = client.post(
        "/api/voice/synthesize",
        json={"text": "నమస్కారం", "language_code": "te-IN"},
    )
    assert tts_demo.status_code == 200
    assert tts_demo.json()["is_demo"] is True
    assert tts_demo.json()["provider"] == "demo-mock"
    assert tts_demo.json()["audio_base64"] is not None

    # Forced live TTS without key gracefully falls back to text instead of crashing
    tts_live_missing = client.post(
        "/api/voice/synthesize",
        json={"text": "నమస్కారం", "language_code": "te-IN", "use_demo": False},
    )
    assert tts_live_missing.status_code == 200
    assert tts_live_missing.json()["fallback_to_text"] is True
    assert "SARVAM_API_KEY" in tts_live_missing.json()["message"]

    # Forced live STT without key returns clear 503 error
    stt_live_missing = client.post(
        "/api/voice/transcribe",
        data={"language_code": "te-IN", "use_demo": "false"},
        files={"file": ("test.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert stt_live_missing.status_code == 503
    assert "SARVAM_API_KEY" in stt_live_missing.json()["detail"]

    # Demo STT with hint transcript succeeds clearly marked as demo
    stt_demo = client.post(
        "/api/voice/transcribe",
        data={
            "language_code": "te-IN",
            "use_demo": "true",
            "demo_hint_transcript": "నా పేరు లక్ష్మి దేవి.",
        },
        files={"file": ("test.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert stt_demo.status_code == 200
    assert stt_demo.json()["is_demo"] is True
    assert stt_demo.json()["transcript"] == "నా పేరు లక్ష్మి దేవి."


def test_invalid_audio_format_returns_415(tmp_path) -> None:
    settings = Settings(
        database_path=str(tmp_path / "voice_fmt.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="dummy-test-key",
        app_demo_mode=False,
    )
    client = TestClient(create_app(settings))
    res = client.post(
        "/api/voice/transcribe",
        data={"language_code": "te-IN", "use_demo": "false"},
        files={"file": ("notes.txt", b"not-audio", "text/plain")},
    )
    assert res.status_code == 415
    assert "Unsupported audio format" in res.json()["detail"]


def test_mocked_sarvam_stt_success_errors_and_timeouts(monkeypatch) -> None:
    captured_headers: dict[str, str] = {}

    def success_handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_headers
        captured_headers = dict(request.headers)
        assert str(request.url) == "https://api.sarvam.ai/speech-to-text"
        return httpx.Response(
            200,
            json={
                "request_id": "req-123",
                "transcript": "నా పేరు లక్ష్మి దేవి.",
                "language_code": "te-IN",
                "language_probability": 0.97,
            },
        )

    transport = httpx.MockTransport(success_handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    stt = SarvamSTTProvider(api_key="secret-test-key", model="saaras:v4", mode="transcribe")
    result = asyncio.run(
        stt.transcribe(
            AudioInput(
                audio_bytes=b"RIFF....WAVEfmt ",
                filename="speech.webm",
                content_type="audio/webm;codecs=opus",
                language_code="te-IN",
            )
        )
    )
    assert captured_headers["api-subscription-key"] == "secret-test-key"
    assert result.is_demo is False
    assert result.provider == "sarvam-saaras"
    assert result.transcript == "నా పేరు లక్ష్మి దేవి."
    assert result.language_code == "te-IN"
    assert result.low_confidence is False

    # Simulated 401 auth error
    auth_fail_transport = httpx.MockTransport(lambda req: httpx.Response(401, text="Unauthorized"))
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=auth_fail_transport, **kwargs),
    )
    with pytest.raises(VoiceProviderError, match="authentication failed"):
        asyncio.run(stt.transcribe(AudioInput(audio_bytes=b"1234", language_code="te-IN")))

    # Simulated timeout
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    timeout_transport = httpx.MockTransport(timeout_handler)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=timeout_transport, **kwargs),
    )
    with pytest.raises(VoiceProviderError, match="timed out"):
        asyncio.run(stt.transcribe(AudioInput(audio_bytes=b"1234", language_code="te-IN")))


def test_mocked_sarvam_tts_bulbul_v4_flash_caching_and_speaker_fallback(monkeypatch) -> None:
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        assert request.headers["api-subscription-key"] == "secret-test-key"
        assert body["model"] == "bulbul:v4-flash"
        assert body["language_code"] == "te-IN"
        if body.get("speaker") == "unavailable_te_voice":
            return httpx.Response(400, json={"error": "Invalid speaker persona"})
        return httpx.Response(200, json={"request_id": "tts-1", "audios": ["UklGRg=="]})

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    tts = SarvamTTSProvider(
        api_key="secret-test-key",
        model="bulbul:v4-flash",
        speaker="unavailable_te_voice",
    )
    first = asyncio.run(tts.synthesize(SynthesisRequest(text="మీ పూర్తి పేరు ఏమిటి?", language_code="te-IN")))
    assert first.audio_base64 == "UklGRg=="
    assert first.is_demo is False
    # First call failed on unavailable speaker and retried without speaker -> 2 HTTP calls
    assert len(calls) == 2
    assert "speaker" not in calls[1]

    # Second identical request must be served from LRU cache without hitting Sarvam again
    second = asyncio.run(tts.synthesize(SynthesisRequest(text="మీ పూర్తి పేరు ఏమిటి?", language_code="te-IN")))
    assert second.audio_base64 == "UklGRg=="
    assert len(calls) == 2


def test_autonomous_voice_language_switch_and_stt_autodetect(tmp_path, monkeypatch) -> None:
    """Speaking Telugu while UI is English (via STT autodetect or script/command) switches cleanly."""
    seen_form_fields: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_form_fields.append(request.content)
        return httpx.Response(
            200,
            json={
                "request_id": "auto-lang-1",
                "transcript": "నా పేరు లక్ష్మి దేవి",
                "language_code": "te-IN",
                "language_probability": 0.96,
            },
        )

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    stt = SarvamSTTProvider(api_key="secret-test-key", model="saaras:v4", mode="transcribe")
    stt_res = asyncio.run(
        stt.transcribe(
            AudioInput(
                audio_bytes=b"RIFF....WAVEfmt ",
                filename="speech.webm",
                content_type="audio/webm",
                language_code="en-IN",
                auto_detect=True,
            )
        )
    )
    assert stt_res.detected_language_code == "te-IN"
    assert b"unknown" in seen_form_fields[0]

    settings = Settings(
        database_path=str(tmp_path / "autolang.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    client = TestClient(create_app(settings))
    sess = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, tok = sess["session_id"], sess["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    # Case 1: Pure voice command ("Switch to Telugu") shifts session to te-IN immediately
    sw = client.post(
        f"/api/sessions/{sid}/turn",
        headers=hdrs,
        json={"transcript": "Switch to Telugu please", "confidence": 0.95},
    )
    assert sw.status_code == 200
    assert sw.json()["language_code"] == "te-IN"
    assert sw.json()["language_switched_from"] == "en-IN"
    assert "పేరు" in sw.json()["assistant_message"]

    # Switch back to English and answer directly in Telugu script + STT detection
    client.post(f"/api/sessions/{sid}/language", headers=hdrs, json={"language_code": "en-IN"})
    ans = client.post(
        f"/api/sessions/{sid}/turn",
        headers=hdrs,
        json={
            "transcript": "నా పేరు లక్ష్మి దేవి",
            "confidence": 0.96,
            "detected_language_code": "te-IN",
        },
    )
    assert ans.status_code == 200
    body = ans.json()
    assert body["language_code"] == "te-IN"
    assert body["language_switched_from"] == "en-IN"
    assert body["fields"]["full_name"]["value"] == "లక్ష్మి దేవి"
    assert body["state"] == "CONFIRM"


def test_wispr_flow_stt_provider_and_registry_selection(monkeypatch) -> None:
    """WisprFlowSTTProvider formats Bearer auth, base64 WAV, and BoloForm dictionary_context cleanly."""
    from app.voice.registry import VoiceProviderRegistry
    from app.voice.wispr import WisprFlowSTTProvider

    captured_payload: dict = {}
    captured_auth: str = ""

    def wispr_handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload, captured_auth
        captured_auth = request.headers.get("authorization", "")
        captured_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "text": "నా పేరు లక్ష్మి దేవి",
                "detected_language": "te",
                "confidence": 0.96,
            },
        )

    transport = httpx.MockTransport(wispr_handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    wispr = WisprFlowSTTProvider(api_key="wispr-test-token", transport="rest")
    res = asyncio.run(
        wispr.transcribe(
            AudioInput(
                audio_bytes=b"RIFF\x24\x00\x00\x00WAVEfmt ",
                filename="voice.wav",
                content_type="audio/wav",
                language_code="en-IN",
                auto_detect=True,
            )
        )
    )
    assert captured_auth == "Bearer wispr-test-token"
    assert "language" not in captured_payload
    assert "Rangareddy" in captured_payload["context"]["dictionary_context"]
    assert res.provider == "wispr-flow"
    assert res.detected_language_code == "te-IN"
    assert res.transcript == "నా పేరు లక్ష్మి దేవి"
    assert res.metadata["transport"] == "rest"

    # Client-JWT REST routing switches /api -> /client_api
    captured_urls: list[str] = []

    def client_jwt_handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        return httpx.Response(200, json={"text": "hello world", "detected_language": "en", "confidence": 0.94})

    jwt_transport = httpx.MockTransport(client_jwt_handler)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=jwt_transport, **kwargs),
    )
    wispr_jwt = WisprFlowSTTProvider(client_token="jwt-short-lived", transport="rest")
    jwt_res = asyncio.run(
        wispr_jwt.transcribe(
            AudioInput(audio_bytes=b"RIFF\x24\x00\x00\x00WAVEfmt ", content_type="audio/wav", language_code="en-IN")
        )
    )
    assert captured_urls[0].endswith("/client_api")
    assert jwt_res.transcript == "hello world"

    cfg = Settings(
        sarvam_api_key="",
        wispr_api_key="wispr-test-token",
        voice_stt_provider="wispr",
        app_demo_mode=False,
    )
    reg = VoiceProviderRegistry(cfg)
    assert reg.get_stt().provider_name == "wispr-flow"
    assert reg.status()["has_wispr_key"] is True
    assert reg.status()["wispr_transport"] == "auto"


def test_wispr_flow_websocket_streaming_and_missing_key(monkeypatch) -> None:
    """WisprFlowSTTProvider streams WAV PCM over official WebSocket protocol and rejects missing credentials."""
    import websockets
    from app.voice.wispr import WisprFlowSTTProvider

    no_cred = WisprFlowSTTProvider()
    with pytest.raises(MissingAPIKeyError):
        asyncio.run(
            no_cred.transcribe(
                AudioInput(audio_bytes=b"RIFF\x24\x00\x00\x00WAVEfmt ", content_type="audio/wav", language_code="en-IN")
            )
        )

    sent_frames: list[dict] = []
    connected_urls: list[str] = []

    class _FakeWS:
        def __init__(self) -> None:
            self._replies = [
                json.dumps({"status": "partial", "text": "నా పేరు"}),
                json.dumps({"status": "final", "text": "నా పేరు లక్ష్మి దేవి", "detected_language": "te", "confidence": 0.98}),
            ]

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def send(self, data: str) -> None:
            sent_frames.append(json.loads(data))

        async def recv(self) -> str:
            return self._replies.pop(0)

    def _fake_connect(url: str, **kwargs):
        connected_urls.append(url)
        return _FakeWS()

    monkeypatch.setattr(websockets, "connect", _fake_connect)

    wispr_ws = WisprFlowSTTProvider(client_token="jwt-123", transport="websocket")
    wav_sample = b"RIFF" + (b"\x00" * 40) + (b"\x01\x02" * 160)
    res = asyncio.run(
        wispr_ws.transcribe(
            AudioInput(audio_bytes=wav_sample, content_type="audio/wav", language_code="en-IN", auto_detect=True)
        )
    )
    assert "/client_ws?client_key=Bearer%20jwt-123" in connected_urls[0]
    assert sent_frames[0]["type"] == "start"
    assert sent_frames[1]["type"] == "append"
    assert sent_frames[-1]["type"] == "commit"
    assert sent_frames[-1]["total_packets"] == 1
    assert res.transcript == "నా పేరు లక్ష్మి దేవి"
    assert res.detected_language_code == "te-IN"
    assert res.metadata["transport"] == "websocket"


def test_sarvam_codemix_pace_analytics_and_interop_endpoint(tmp_path, monkeypatch) -> None:
    """Verify live Sarvam codemix mode, pace propagation, analytics telemetry, and FHIR/civic interop export."""
    captured_stt_data: list[bytes] = []
    captured_tts_body: list[dict] = []

    def multi_handler(request: httpx.Request) -> httpx.Response:
        if "/speech-to-text" in str(request.url):
            captured_stt_data.append(request.content)
            return httpx.Response(200, json={"transcript": "నా ఊరు సిద్దిపేట", "language_code": "te-IN", "language_probability": 0.94})
        captured_tts_body.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"audios": ["UklGRg=="]})

    transport = httpx.MockTransport(multi_handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_async_client(transport=transport, **kwargs))

    settings = Settings(
        database_path=str(tmp_path / "commercial.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="sarvam-key",
        app_demo_mode=False,
    )
    client = TestClient(create_app(settings))

    stt_res = client.post(
        "/api/voice/transcribe",
        data={"language_code": "te-IN", "stt_mode": "codemix", "use_demo": "false"},
        files={"file": ("voice.webm", b"audio-bytes", "audio/webm")},
    )
    assert stt_res.status_code == 200
    assert b"codemix" in captured_stt_data[0]

    tts_res = client.post(
        "/api/voice/synthesize",
        json={"text": "నమస్కారం", "language_code": "te-IN", "pace": 0.82, "use_demo": False},
    )
    assert tts_res.status_code == 200
    assert captured_tts_body[0]["pace"] == 0.82

    # Create a hospital session, populate, generate PDF, verify /analytics/summary + /interop-payload
    sess = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "hospital"}).json()
    sid, hdrs = sess["session_id"], {"Authorization": f"Bearer {sess['access_token']}"}
    for k, v in {
        "full_name": "Ramu Naik",
        "age": "64",
        "contact_number": "9876543210",
        "address": "Ramnagar",
        "reason_for_visit": "BP checkup",
        "reported_symptoms": "Mild dizziness",
    }.items():
        client.patch(f"/api/sessions/{sid}/fields/{k}", json={"value": v, "confirm": True}, headers=hdrs)
    client.post(f"/api/sessions/{sid}/generate-pdf", json={"user_confirmed": True}, headers=hdrs)

    analytics = client.get("/api/analytics/summary").json()
    assert analytics["live_telemetry"]["total_sessions"] == 1
    assert analytics["live_telemetry"]["completed_sessions"] == 1
    assert analytics["live_telemetry"]["avg_completion_seconds"] is not None

    interop = client.get(f"/api/sessions/{sid}/interop-payload", headers=hdrs).json()
    assert interop["schema_version"] == "subashini.interop.v1"
    assert interop["auto_submitted_to_portal"] is False
    assert interop["fhir_intake_draft"]["resourceType"] == "Bundle"

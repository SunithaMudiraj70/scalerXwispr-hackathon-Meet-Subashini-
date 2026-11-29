"""Sarvam AI Saaras v4 STT and Bulbul v4 Flash TTS provider adapters."""

from __future__ import annotations

import re
from collections import OrderedDict

import httpx

from app.config import LANGUAGE_REGISTRY, is_language_fully_supported
from app.voice.base import (
    AudioInput,
    MissingAPIKeyError,
    SynthesisRequest,
    SynthesisResult,
    TranscriptionResult,
    UnsupportedAudioFormatError,
    UnsupportedLanguageError,
    VoiceProviderError,
    VoiceSTTProvider,
    VoiceTTSProvider,
)

SUPPORTED_AUDIO_EXTENSIONS = {
    ".wav", ".mp3", ".aac", ".flac", ".ogg", ".opus",
    ".m4a", ".mp4", ".aiff", ".amr", ".wma", ".webm",
}

SUPPORTED_MIME_PREFIXES = (
    "audio/",
    "video/mp4",
    "video/webm",
    "application/ogg",
)


def _normalize_content_type(content_type: str, filename: str) -> str:
    """Strip codec parameters (e.g. 'audio/webm;codecs=opus' -> 'audio/webm') and validate format."""
    base_mime = (content_type or "").split(";")[0].strip().lower()
    ext = ""
    if "." in (filename or ""):
        ext = "." + filename.rsplit(".", 1)[-1].strip().lower()

    if base_mime and base_mime != "application/octet-stream":
        if not any(base_mime.startswith(p) for p in SUPPORTED_MIME_PREFIXES):
            raise UnsupportedAudioFormatError(
                f"Unsupported audio format '{base_mime}'. Please record or upload WAV, MP3, WebM, OGG, or M4A."
            )
    elif ext and ext not in SUPPORTED_AUDIO_EXTENSIONS:
        raise UnsupportedAudioFormatError(
            f"Unsupported audio file extension '{ext}'. Supported: WAV, MP3, WebM, OGG, M4A."
        )

    if ext and ext not in SUPPORTED_AUDIO_EXTENSIONS and not base_mime.startswith("audio/"):
        raise UnsupportedAudioFormatError(
            f"Unsupported audio file extension '{ext}'. Supported: WAV, MP3, WebM, OGG, M4A."
        )

    return base_mime or "audio/webm"


class SarvamSTTProvider(VoiceSTTProvider):
    """Sarvam Saaras REST API speech-to-text adapter (POST /speech-to-text)."""

    provider_name = "sarvam-saaras"
    is_demo = False

    def __init__(
        self,
        *,
        api_key: str,
        endpoint_url: str = "https://api.sarvam.ai/speech-to-text",
        model: str = "saaras:v4",
        mode: str = "transcribe",
        timeout_seconds: float = 20.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.endpoint_url = endpoint_url
        self.model = model
        self.mode = mode
        self.timeout_seconds = timeout_seconds

    async def transcribe(self, audio: AudioInput) -> TranscriptionResult:
        if not self.api_key:
            raise MissingAPIKeyError(
                "SARVAM_API_KEY is not configured. Add it to .env on the backend or use Demo Mode."
            )

        lang_cap = LANGUAGE_REGISTRY.get(audio.language_code)
        if not lang_cap or not lang_cap.stt_supported or not lang_cap.stt_code:
            raise UnsupportedLanguageError(
                f"Language '{audio.language_code}' is not configured for Sarvam STT."
            )

        clean_mime = _normalize_content_type(audio.content_type, audio.filename)

        if not audio.audio_bytes:
            return TranscriptionResult(
                transcript="",
                language_code=audio.language_code,
                confidence=0.0,
                provider=self.provider_name,
                is_demo=False,
                low_confidence=True,
                warning="Empty audio received (silence).",
            )

        active_mode = audio.stt_mode if audio.stt_mode in ("transcribe", "codemix", "verbatim") else self.mode
        headers = {"api-subscription-key": self.api_key}
        files = {
            "file": (audio.filename, audio.audio_bytes, clean_mime),
        }
        data = {
            "model": self.model,
            "mode": active_mode,
            "language_code": "unknown" if audio.auto_detect else lang_cap.stt_code,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    self.endpoint_url,
                    headers=headers,
                    files=files,
                    data=data,
                )
        except httpx.TimeoutException as exc:
            raise VoiceProviderError(
                f"Sarvam STT request timed out after {self.timeout_seconds}s."
            ) from exc
        except httpx.RequestError as exc:
            raise VoiceProviderError(f"Network error contacting Sarvam STT: {exc.__class__.__name__}") from exc

        if response.status_code in (401, 403):
            raise VoiceProviderError("Sarvam API authentication failed. Verify SARVAM_API_KEY.")
        if response.status_code == 415:
            raise UnsupportedAudioFormatError("Sarvam STT rejected the audio format.")
        if response.status_code >= 400:
            raise VoiceProviderError(
                f"Sarvam STT returned HTTP {response.status_code}: {response.text[:250]}"
            )

        payload = response.json()
        transcript = (payload.get("transcript") or "").strip()
        raw_detected = (payload.get("language_code") or "").strip()
        normalized_detected = raw_detected
        if normalized_detected and "-" not in normalized_detected:
            candidate_bcp = f"{normalized_detected.lower()}-IN"
            if candidate_bcp in LANGUAGE_REGISTRY:
                normalized_detected = candidate_bcp
        detected_lang = (
            normalized_detected
            if normalized_detected and is_language_fully_supported(normalized_detected)
            else audio.language_code
        )
        raw_prob = payload.get("language_probability")
        probability = float(raw_prob) if raw_prob is not None else (0.9 if transcript else 0.0)
        low_conf = (not transcript) or (probability < 0.55)

        return TranscriptionResult(
            transcript=transcript,
            language_code=detected_lang,
            confidence=probability,
            provider=self.provider_name,
            is_demo=False,
            low_confidence=low_conf,
            warning="Low confidence transcription; please ask user to repeat." if low_conf else None,
            detected_language_code=detected_lang,
            language_probability=probability,
            metadata={"request_id": payload.get("request_id"), "model": self.model, "mode": active_mode},
        )


def _smooth_spoken_text(text: str) -> str:
    """Smooth out UI punctuation (slashes between labels, em-dashes, brackets) so TTS speaks naturally."""
    spoken = re.sub(r"([A-Za-z\u0900-\u0DFF])\s*/\s*([A-Za-z\u0900-\u0DFF])", r"\1 or \2", text)
    spoken = spoken.replace("—", ", ").replace(" - ", ", ")
    spoken = re.sub(r"[\[\]()]+", " ", spoken)
    return re.sub(r"\s+", " ", spoken).strip()


class SarvamTTSProvider(VoiceTTSProvider):
    """Sarvam Bulbul REST API text-to-speech adapter with LRU audio caching."""

    provider_name = "sarvam-bulbul"
    is_demo = False

    def __init__(
        self,
        *,
        api_key: str,
        endpoint_url: str = "https://api.sarvam.ai/text-to-speech",
        model: str = "bulbul:v4-flash",
        speaker: str = "",
        timeout_seconds: float = 20.0,
        cache_size: int = 128,
    ) -> None:
        self.api_key = api_key.strip()
        self.endpoint_url = endpoint_url
        self.model = model
        self.speaker = speaker.strip()
        self.timeout_seconds = timeout_seconds
        self.cache_size = cache_size
        self._cache: OrderedDict[tuple[str, str, str, float, str], str] = OrderedDict()

    def _effective_speaker(self, language_code: str = "en-IN") -> str | None:
        if not self.speaker:
            return None
        # Bulbul v3 short speaker names (e.g. 'shubh') are incompatible with bulbul:v4-flash.
        if self.model == "bulbul:v4-flash" and "_" not in self.speaker:
            return None
        return self.speaker

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        if not self.api_key:
            raise MissingAPIKeyError(
                "SARVAM_API_KEY is not configured. Falling back to text prompt."
            )

        lang_cap = LANGUAGE_REGISTRY.get(request.language_code)
        if not lang_cap or not lang_cap.tts_supported or not lang_cap.tts_code:
            raise UnsupportedLanguageError(
                f"Language '{request.language_code}' is not configured for Sarvam TTS."
            )

        clean_text = _smooth_spoken_text(request.text.strip())[:2500]
        if not clean_text:
            raise VoiceProviderError("Cannot synthesize empty text.")

        speaker = self._effective_speaker(request.language_code)
        cache_key = (
            self.model,
            speaker or "__default__",
            lang_cap.tts_code,
            round(request.pace, 2),
            clean_text,
        )
        cached_b64 = self._cache.get(cache_key)
        if cached_b64 is not None:
            self._cache.move_to_end(cache_key)
            return SynthesisResult(
                audio_base64=cached_b64,
                audio_mime_type="audio/wav",
                provider=self.provider_name,
                is_demo=False,
                fallback_to_text=False,
                message="Served from TTS audio cache.",
            )

        headers = {
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json",
        }
        body: dict = {
            "text": clean_text,
            "language_code": lang_cap.tts_code,
            "model": self.model,
            "pace": request.pace,
            "speech_sample_rate": request.sample_rate,
            "output_audio_codec": "wav",
        }
        if speaker:
            body["speaker"] = speaker

        response = await self._post_tts(headers, body)
        # If a configured speaker persona is unavailable, retry once with API default voice.
        if response.status_code in (400, 422) and "speaker" in body and "speaker" in response.text.lower():
            fallback_body = {k: v for k, v in body.items() if k != "speaker"}
            response = await self._post_tts(headers, fallback_body)

        if response.status_code in (401, 403):
            raise VoiceProviderError("Sarvam TTS authentication failed. Verify SARVAM_API_KEY.")
        if response.status_code >= 400:
            raise VoiceProviderError(
                f"Sarvam TTS returned HTTP {response.status_code}: {response.text[:250]}"
            )

        payload = response.json()
        audios = payload.get("audios") or []
        if not audios:
            raise VoiceProviderError("Sarvam TTS response did not include audio data.")

        audio_b64 = audios[0]
        self._cache[cache_key] = audio_b64
        while len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)

        return SynthesisResult(
            audio_base64=audio_b64,
            audio_mime_type="audio/wav",
            provider=self.provider_name,
            is_demo=False,
            fallback_to_text=False,
        )

    async def _post_tts(self, headers: dict[str, str], body: dict) -> httpx.Response:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                return await client.post(
                    self.endpoint_url,
                    headers=headers,
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise VoiceProviderError(
                f"Sarvam TTS request timed out after {self.timeout_seconds}s."
            ) from exc
        except httpx.RequestError as exc:
            raise VoiceProviderError(f"Network error contacting Sarvam TTS: {exc.__class__.__name__}") from exc

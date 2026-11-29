"""Wispr Flow Voice Interface REST & WebSocket streaming adapter behind VoiceSTTProvider."""

from __future__ import annotations

import asyncio
import base64
import json
from typing import Literal
from urllib.parse import quote

import httpx

from app.config import LANGUAGE_REGISTRY, is_language_fully_supported
from app.voice.base import (
    AudioInput,
    MissingAPIKeyError,
    TranscriptionResult,
    UnsupportedAudioFormatError,
    UnsupportedLanguageError,
    VoiceProviderError,
    VoiceSTTProvider,
)

# Domain-specific Indian civic & healthcare terms passed in Wispr Flow `dictionary_context`
DEFAULT_SUBASHINI_DICTIONARY: tuple[str, ...] = (
    "Subashini",
    "OPD",
    "Mandal",
    "Tehsil",
    "Rangareddy",
    "Warangal",
    "Nalgonda",
    "Uppal",
    "Hyderabad",
    "Pension",
    "Passbook",
    "నల్గొండ",
    "వరంగల్",
    "రంగారెడ్డి",
    "ఉప్పల్",
)
DEFAULT_BOLOFORM_DICTIONARY = DEFAULT_SUBASHINI_DICTIONARY

# ~1 second of 16 kHz mono 16-bit PCM = 32,000 bytes per packet as recommended by Wispr Flow docs
_WS_PCM_CHUNK_BYTES = 32_000


class WisprFlowSTTProvider(VoiceSTTProvider):
    """Official Wispr Flow REST & WebSocket streaming speech-to-text adapter."""

    provider_name = "wispr-flow"
    is_demo = False

    def __init__(
        self,
        *,
        api_key: str = "",
        client_token: str = "",
        endpoint_url: str = "https://platform-api.wisprflow.ai/api/v1/dash/api",
        ws_url: str = "wss://platform-api.wisprflow.ai/api/v1/dash/ws",
        transport: Literal["auto", "websocket", "rest"] = "auto",
        timeout_seconds: float = 20.0,
        dictionary_context: tuple[str, ...] = DEFAULT_SUBASHINI_DICTIONARY,
    ) -> None:
        self.api_key = api_key.strip()
        self.client_token = client_token.strip()
        self.endpoint_url = endpoint_url.strip() or "https://platform-api.wisprflow.ai/api/v1/dash/api"
        self.ws_url = ws_url.strip() or "wss://platform-api.wisprflow.ai/api/v1/dash/ws"
        self.transport: Literal["auto", "websocket", "rest"] = transport
        self.timeout_seconds = timeout_seconds
        self.dictionary_context = list(dictionary_context)

    def _active_token(self) -> tuple[str, Literal["api_key", "client_token"]]:
        if self.api_key:
            return self.api_key, "api_key"
        if self.client_token:
            return self.client_token, "client_token"
        raise MissingAPIKeyError(
            "Both Wispr Flow's official REST API and WebSocket API require either WISPR_API_KEY "
            "or a short-lived WISPR_CLIENT_TOKEN in .env (no unauthenticated Wispr endpoint exists)."
        )

    def _resolved_rest_url(self, auth_kind: Literal["api_key", "client_token"]) -> str:
        url = self.endpoint_url.rstrip("/")
        if auth_kind == "client_token" and url.endswith("/api") and not url.endswith("/client_api"):
            return f"{url[:-4]}/client_api"
        return url

    def _resolved_ws_url(self, token: str, auth_kind: Literal["api_key", "client_token"]) -> str:
        base = self.ws_url.rstrip("/")
        encoded = quote(f"Bearer {token}", safe="")
        if auth_kind == "client_token":
            if base.endswith("/ws") and not base.endswith("/client_ws"):
                base = f"{base[:-3]}/client_ws"
            return f"{base}?client_key={encoded}"
        return f"{base}?api_key={encoded}"

    @staticmethod
    def _to_wispr_iso_list(language_code: str, auto_detect: bool) -> list[str] | None:
        """Convert BCP-47 locale like 'te-IN' -> ['te']; omit when auto_detect=True."""
        if auto_detect:
            return None
        lang_cap = LANGUAGE_REGISTRY.get(language_code)
        if not lang_cap:
            raise UnsupportedLanguageError(
                f"Language '{language_code}' is not configured for Wispr Flow STT."
            )
        iso_two = lang_cap.code.split("-", 1)[0].lower()
        return [iso_two]

    @staticmethod
    def _resolve_bcp47_from_wispr(raw_lang: str | None, fallback: str) -> str:
        if not raw_lang:
            return fallback
        cleaned = raw_lang.strip()
        if is_language_fully_supported(cleaned):
            return cleaned
        iso = cleaned.split("-", 1)[0].lower()
        candidate = f"{iso}-IN"
        return candidate if is_language_fully_supported(candidate) else fallback

    @staticmethod
    def _extract_pcm_for_ws(wav_bytes: bytes) -> bytes:
        """Strip standard 44-byte RIFF/WAVE header if present so WebSocket streams clean int16 PCM."""
        if len(wav_bytes) > 44 and wav_bytes[:4] == b"RIFF" and wav_bytes[8:12] == b"WAVE":
            data_idx = wav_bytes.find(b"data")
            if 12 <= data_idx <= 128 and data_idx + 8 <= len(wav_bytes):
                return wav_bytes[data_idx + 8 :]
            return wav_bytes[44:]
        return wav_bytes

    def _build_context(self) -> dict:
        return {
            "app": {"name": "Subashini", "type": "other"},
            "dictionary_context": self.dictionary_context,
            "textbox_contents": {"before_text": "", "selected_text": "", "after_text": ""},
        }

    def _build_result(
        self,
        *,
        payload: dict,
        fallback_lang: str,
        transport_used: str,
    ) -> TranscriptionResult:
        transcript = (
            payload.get("text")
            or payload.get("transcript")
            or payload.get("body", {}).get("text", "")
            if isinstance(payload.get("body"), dict)
            else (payload.get("text") or payload.get("transcript") or "")
        )
        transcript = str(transcript).strip()
        detected_raw = payload.get("detected_language") or payload.get("language")
        if isinstance(detected_raw, list):
            detected_raw = detected_raw[0] if detected_raw else None
        detected_lang = self._resolve_bcp47_from_wispr(detected_raw, fallback_lang)
        probability = float(payload.get("confidence", 0.92 if transcript else 0.0))
        low_conf = (not transcript) or (probability < 0.55)

        return TranscriptionResult(
            transcript=transcript,
            language_code=detected_lang,
            confidence=probability,
            provider=self.provider_name,
            is_demo=False,
            low_confidence=low_conf,
            warning="Low confidence transcription; please repeat." if low_conf else None,
            detected_language_code=detected_lang,
            language_probability=probability,
            metadata={"provider": "wispr-flow", "transport": transport_used},
        )

    async def _transcribe_via_websocket(
        self,
        audio: AudioInput,
        *,
        token: str,
        auth_kind: Literal["api_key", "client_token"],
        iso_langs: list[str] | None,
    ) -> TranscriptionResult:
        import websockets

        ws_endpoint = self._resolved_ws_url(token, auth_kind)
        pcm_bytes = self._extract_pcm_for_ws(audio.audio_bytes)
        if not pcm_bytes:
            pcm_bytes = audio.audio_bytes

        start_msg: dict = {
            "type": "start",
            "context": self._build_context(),
        }
        if iso_langs:
            start_msg["language"] = iso_langs

        chunks = [
            pcm_bytes[i : i + _WS_PCM_CHUNK_BYTES]
            for i in range(0, len(pcm_bytes), _WS_PCM_CHUNK_BYTES)
        ] or [pcm_bytes]

        final_payload: dict = {}
        async with websockets.connect(ws_endpoint, open_timeout=self.timeout_seconds) as ws:
            await ws.send(json.dumps(start_msg))
            for idx, chunk in enumerate(chunks):
                await ws.send(
                    json.dumps(
                        {
                            "type": "append",
                            "audio": base64.b64encode(chunk).decode("ascii"),
                            "position": idx,
                        }
                    )
                )
            await ws.send(json.dumps({"type": "commit", "total_packets": len(chunks)}))

            while True:
                raw_reply = await asyncio.wait_for(ws.recv(), timeout=self.timeout_seconds)
                msg = json.loads(raw_reply) if isinstance(raw_reply, str) else {}
                status = str(msg.get("status", "")).lower()
                msg_type = str(msg.get("type", "")).lower()
                if msg.get("error"):
                    raise VoiceProviderError(f"Wispr Flow WebSocket error: {msg['error']}")
                if msg.get("text") or msg.get("transcript") or isinstance(msg.get("body"), dict):
                    final_payload = msg
                if msg_type in ("final", "commit", "done") or status in ("final", "completed", "done"):
                    break
                if final_payload and msg.get("final", True) is True and not status:
                    break

        return self._build_result(
            payload=final_payload,
            fallback_lang=audio.language_code,
            transport_used="websocket",
        )

    async def _transcribe_via_rest(
        self,
        audio: AudioInput,
        *,
        token: str,
        auth_kind: Literal["api_key", "client_token"],
        iso_langs: list[str] | None,
    ) -> TranscriptionResult:
        body: dict = {
            "audio": base64.b64encode(audio.audio_bytes).decode("ascii"),
            "context": self._build_context(),
        }
        if iso_langs:
            body["language"] = iso_langs

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        rest_url = self._resolved_rest_url(auth_kind)

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(rest_url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise VoiceProviderError(
                f"Wispr Flow STT request timed out after {self.timeout_seconds}s."
            ) from exc
        except httpx.RequestError as exc:
            raise VoiceProviderError(
                f"Network error contacting Wispr Flow STT: {exc.__class__.__name__}"
            ) from exc

        if response.status_code in (401, 403):
            raise VoiceProviderError("Wispr Flow API authentication failed. Verify WISPR_API_KEY / WISPR_CLIENT_TOKEN.")
        if response.status_code >= 400:
            raise VoiceProviderError(
                f"Wispr Flow STT returned HTTP {response.status_code}: {response.text[:250]}"
            )

        return self._build_result(
            payload=response.json(),
            fallback_lang=audio.language_code,
            transport_used="rest",
        )

    async def transcribe(self, audio: AudioInput) -> TranscriptionResult:
        token, auth_kind = self._active_token()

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

        is_wav = audio.audio_bytes[:4] == b"RIFF" or "wav" in (audio.content_type or "").lower()
        if not is_wav:
            raise UnsupportedAudioFormatError(
                "Wispr Flow API requires 16kHz mono PCM WAV audio bytes."
            )

        iso_langs = self._to_wispr_iso_list(audio.language_code, audio.auto_detect)

        if self.transport == "rest":
            return await self._transcribe_via_rest(
                audio,
                token=token,
                auth_kind=auth_kind,
                iso_langs=iso_langs,
            )

        if self.transport == "websocket":
            return await self._transcribe_via_websocket(
                audio,
                token=token,
                auth_kind=auth_kind,
                iso_langs=iso_langs,
            )

        # transport == "auto": prefer official WebSocket streaming, fall back to official REST API
        try:
            return await self._transcribe_via_websocket(
                audio,
                token=token,
                auth_kind=auth_kind,
                iso_langs=iso_langs,
            )
        except VoiceProviderError:
            raise
        except Exception:
            return await self._transcribe_via_rest(
                audio,
                token=token,
                auth_kind=auth_kind,
                iso_langs=iso_langs,
            )

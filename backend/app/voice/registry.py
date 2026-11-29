"""Factory and status inspection for live Sarvam, Wispr Flow, and Demo voice providers."""

from __future__ import annotations

from app.config import Settings
from app.voice.base import VoiceSTTProvider, VoiceTTSProvider
from app.voice.mock_provider import MockVoiceSTTProvider, MockVoiceTTSProvider
from app.voice.sarvam import SarvamSTTProvider, SarvamTTSProvider
from app.voice.wispr import WisprFlowSTTProvider


class VoiceProviderRegistry:
    """Selects live Sarvam/Wispr Flow or Demo mock providers cleanly based on backend config."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mock_stt = MockVoiceSTTProvider()
        self.mock_tts = MockVoiceTTSProvider()
        self.sarvam_stt = SarvamSTTProvider(
            api_key=settings.sarvam_api_key,
            endpoint_url=settings.sarvam_stt_url,
            model=settings.sarvam_stt_model,
            mode=settings.sarvam_stt_mode,
            timeout_seconds=settings.sarvam_timeout_seconds,
        )
        self.wispr_stt = WisprFlowSTTProvider(
            api_key=settings.wispr_api_key,
            client_token=settings.wispr_client_token,
            endpoint_url=settings.wispr_api_url,
            ws_url=settings.wispr_ws_url,
            transport=settings.wispr_transport,
            timeout_seconds=settings.sarvam_timeout_seconds,
        )
        self.sarvam_tts = SarvamTTSProvider(
            api_key=settings.sarvam_api_key,
            endpoint_url=settings.sarvam_tts_url,
            model=settings.sarvam_tts_model,
            speaker=settings.sarvam_tts_speaker,
            timeout_seconds=settings.sarvam_timeout_seconds,
        )

    def _active_live_stt(self) -> VoiceSTTProvider:
        pref = self.settings.voice_stt_provider
        if pref == "wispr":
            return self.wispr_stt
        if pref == "auto" and self.settings.has_wispr_key and not self.settings.has_sarvam_key:
            return self.wispr_stt
        return self.sarvam_stt

    def get_stt(self, *, force_live: bool | None = None) -> VoiceSTTProvider:
        if force_live is True:
            return self._active_live_stt()
        if force_live is False or self.settings.effective_demo_mode:
            return self.mock_stt
        return self._active_live_stt()

    def get_tts(self, *, force_live: bool | None = None) -> VoiceTTSProvider:
        if force_live is True:
            return self.sarvam_tts
        if force_live is False or (self.settings.app_demo_mode or not self.settings.has_sarvam_key):
            return self.mock_tts
        return self.sarvam_tts

    def status(self) -> dict:
        live_stt_ready = (not self.settings.app_demo_mode) and (
            self.settings.has_sarvam_key or self.settings.has_wispr_key
        )
        live_tts_ready = self.settings.has_sarvam_key and not self.settings.app_demo_mode
        active_stt = self._active_live_stt()
        return {
            "mode": "live_sarvam" if live_stt_ready else "demo",
            "has_sarvam_key": self.settings.has_sarvam_key,
            "has_wispr_key": self.settings.has_wispr_key,
            "voice_stt_preference": self.settings.voice_stt_provider,
            "wispr_transport": self.settings.wispr_transport,
            "app_demo_mode": self.settings.app_demo_mode,
            "stt_provider": active_stt.provider_name if live_stt_ready else self.mock_stt.provider_name,
            "tts_provider": self.sarvam_tts.provider_name if live_tts_ready else self.mock_tts.provider_name,
            "stt_model": self.settings.sarvam_stt_model,
            "tts_model": self.settings.sarvam_tts_model,
        }

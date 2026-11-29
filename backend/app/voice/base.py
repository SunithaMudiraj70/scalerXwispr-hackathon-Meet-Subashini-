"""Voice provider interfaces and Pipecat-compatible frame structures."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal


class VoiceProviderError(Exception):
    """Base error raised by speech recognition or synthesis adapters."""


class MissingAPIKeyError(VoiceProviderError):
    """Raised when a live provider is invoked without configured credentials."""


class UnsupportedLanguageError(VoiceProviderError):
    """Raised when a requested language is not supported by the provider."""


class UnsupportedAudioFormatError(VoiceProviderError):
    """Raised when uploaded audio format/codec is not supported."""


@dataclass
class AudioInput:
    """Pipecat-friendly audio frame container."""

    audio_bytes: bytes
    filename: str = "recording.webm"
    content_type: str = "audio/webm"
    language_code: str = "te-IN"
    sample_rate: int = 16000
    demo_hint_transcript: str | None = None
    auto_detect: bool = True
    stt_mode: Literal["transcribe", "codemix", "verbatim"] | None = None


@dataclass
class TranscriptionResult:
    """Standardized STT output across live and demo providers."""

    transcript: str
    language_code: str
    confidence: float
    provider: str
    is_demo: bool
    low_confidence: bool = False
    warning: str | None = None
    detected_language_code: str | None = None
    language_probability: float | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class SynthesisRequest:
    """Standardized TTS request across live and demo providers."""

    text: str
    language_code: str
    pace: float = 1.0
    sample_rate: int = 22050


@dataclass
class SynthesisResult:
    """Standardized TTS output containing Base64 audio."""

    audio_base64: str | None
    audio_mime_type: str
    provider: str
    is_demo: bool
    fallback_to_text: bool = False
    message: str | None = None


class VoiceSTTProvider(ABC):
    """Abstract speech-to-text adapter compatible with future Pipecat pipelines."""

    provider_name: str = "base-stt"
    is_demo: bool = False

    @abstractmethod
    async def transcribe(self, audio: AudioInput) -> TranscriptionResult:
        """Transcribe user audio into text."""


class VoiceTTSProvider(ABC):
    """Abstract text-to-speech adapter compatible with future Pipecat pipelines."""

    provider_name: str = "base-tts"
    is_demo: bool = False

    @abstractmethod
    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        """Synthesize assistant prompt text into audio."""

"""Demo/Mock voice provider allowing complete offline testing without API keys."""

from __future__ import annotations

import base64
import io
import math
import struct
import wave

from app.voice.base import (
    AudioInput,
    SynthesisRequest,
    SynthesisResult,
    TranscriptionResult,
    VoiceSTTProvider,
    VoiceTTSProvider,
)


def _generate_gentle_chime_wav_base64() -> str:
    """Generate a short, soft 0.25s sine chime WAV so audio playback works offline."""
    sample_rate = 16000
    duration_sec = 0.22
    freq_hz = 523.25  # C5 gentle prompt tone
    num_samples = int(sample_rate * duration_sec)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            envelope = math.sin(math.pi * i / num_samples)
            val = int(4500 * envelope * math.sin(2 * math.pi * freq_hz * i / sample_rate))
            frames.extend(struct.pack("<h", val))
        wav_file.writeframes(bytes(frames))
    return base64.b64encode(buf.getvalue()).decode("ascii")


_DEMO_CHIME_B64 = _generate_gentle_chime_wav_base64()


class MockVoiceSTTProvider(VoiceSTTProvider):
    """Demo STT adapter that never pretends to be live Sarvam AI."""

    provider_name = "demo-mock"
    is_demo = True

    async def transcribe(self, audio: AudioInput) -> TranscriptionResult:
        if audio.demo_hint_transcript is not None:
            text = audio.demo_hint_transcript.strip()
            return TranscriptionResult(
                transcript=text,
                language_code=audio.language_code,
                confidence=0.92 if text else 0.0,
                provider=self.provider_name,
                is_demo=True,
                low_confidence=not bool(text),
                warning="Demo-mode simulated transcription (no external STT API called).",
            )

        if not audio.audio_bytes or len(audio.audio_bytes) < 128:
            return TranscriptionResult(
                transcript="",
                language_code=audio.language_code,
                confidence=0.0,
                provider=self.provider_name,
                is_demo=True,
                low_confidence=True,
                warning="Silence or very short recording detected in Demo Mode.",
            )

        # Clearly label demo-mode audio echo prompt so user can edit or confirm
        return TranscriptionResult(
            transcript="",
            language_code=audio.language_code,
            confidence=0.45,
            provider=self.provider_name,
            is_demo=True,
            low_confidence=True,
            warning=(
                "Demo Mode active (SARVAM_API_KEY not configured). "
                "Use Browser Voice fallback, type below, or tap a sample response."
            ),
        )


class MockVoiceTTSProvider(VoiceTTSProvider):
    """Demo TTS adapter returning a soft cue + text-display flag."""

    provider_name = "demo-mock"
    is_demo = True

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        return SynthesisResult(
            audio_base64=_DEMO_CHIME_B64,
            audio_mime_type="audio/wav",
            provider=self.provider_name,
            is_demo=True,
            fallback_to_text=True,
            message="Demo Mode active: playing cue tone alongside browser speech / text display.",
        )

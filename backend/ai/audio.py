"""WAV validation and PCM wrapping. Audio is only ever handled in memory.

The browser sends 16 kHz, mono, 16-bit PCM WAV (the format speech models
expect). The server checks the header itself, never trusting the file name or
the declared content type, and enforces the size and duration limits before
any AI call.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

EXPECTED_SAMPLE_RATE = 16_000
EXPECTED_CHANNELS = 1
EXPECTED_SAMPLE_WIDTH = 2  # bytes: 16-bit PCM


class InvalidAudioError(ValueError):
    """The upload is not acceptable audio. The message is safe to show the citizen."""


@dataclass(frozen=True)
class WavInfo:
    """Facts read from a validated WAV header."""

    sample_rate: int
    channels: int
    sample_width: int
    frames: int

    @property
    def duration_seconds(self) -> float:
        """Length of the recording."""
        return self.frames / self.sample_rate


def validate_wav(data: bytes, *, max_seconds: int, max_bytes: int) -> WavInfo:
    """Check that ``data`` is a 16 kHz mono 16-bit PCM WAV within the limits."""
    if len(data) > max_bytes:
        msg = "The recording is too large. Please keep it under a minute."
        raise InvalidAudioError(msg)
    if not (data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
        msg = "That file is not a WAV recording."
        raise InvalidAudioError(msg)
    try:
        with wave.open(io.BytesIO(data), "rb") as reader:
            info = WavInfo(
                sample_rate=reader.getframerate(),
                channels=reader.getnchannels(),
                sample_width=reader.getsampwidth(),
                frames=reader.getnframes(),
            )
    # A corrupt chunk size makes the standard library raise a bare RuntimeError.
    except (wave.Error, EOFError, RuntimeError) as exc:
        msg = "The recording could not be read. Please record again."
        raise InvalidAudioError(msg) from exc
    expected = (EXPECTED_SAMPLE_RATE, EXPECTED_CHANNELS, EXPECTED_SAMPLE_WIDTH)
    if (info.sample_rate, info.channels, info.sample_width) != expected:
        msg = "The recording is in an unexpected format. Please record again in the app."
        raise InvalidAudioError(msg)
    if info.frames == 0:
        msg = "The recording is empty. Please try again and speak after you press the button."
        raise InvalidAudioError(msg)
    if info.duration_seconds > max_seconds:
        msg = f"The recording is longer than {max_seconds} seconds. Please speak in shorter turns."
        raise InvalidAudioError(msg)
    return info


def pcm_to_wav(pcm: bytes, *, sample_rate: int, channels: int = 1, sample_width: int = 2) -> bytes:
    """Wrap raw little-endian PCM in a WAV container (TTS output, test fixtures)."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(sample_width)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm)
    return buffer.getvalue()


def silence_wav(seconds: float, *, sample_rate: int = EXPECTED_SAMPLE_RATE) -> bytes:
    """A silent 16-bit mono WAV of the given length."""
    frames = int(seconds * sample_rate)
    return pcm_to_wav(b"\x00\x00" * frames, sample_rate=sample_rate)


def sample_rate_from_mime(mime_type: str | None, default: int = 24_000) -> int:
    """Read ``rate=24000`` from a mime type such as ``audio/L16;codec=pcm;rate=24000``."""
    for part in (mime_type or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key == "rate" and value.isdigit():
            return int(value)
    return default

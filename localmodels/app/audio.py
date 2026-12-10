"""Decode the backend's 16 kHz mono 16-bit WAV into float samples. Nothing is stored."""

from __future__ import annotations

import io
import sys
import wave
from array import array

SAMPLE_RATE = 16_000
MAX_SECONDS = 60
MAX_BYTES = 2_000_000


class AudioError(ValueError):
    """The upload is not a usable recording."""


def decode_wav(data: bytes, *, max_seconds: int = MAX_SECONDS) -> list[float]:
    """Samples in [-1, 1] from a 16 kHz mono PCM16 WAV of at most ``max_seconds``."""
    if not data:
        msg = "empty recording"
        raise AudioError(msg)
    if len(data) > MAX_BYTES:
        msg = "recording too large"
        raise AudioError(msg)
    try:
        with wave.open(io.BytesIO(data), "rb") as reader:
            channels, width, rate = (
                reader.getnchannels(),
                reader.getsampwidth(),
                reader.getframerate(),
            )
            frames = reader.getnframes()
            raw = reader.readframes(frames)
    except (wave.Error, EOFError) as exc:
        msg = "not a WAV file"
        raise AudioError(msg) from exc
    if (channels, width, rate) != (1, 2, SAMPLE_RATE):
        msg = "expected 16 kHz mono 16-bit WAV"
        raise AudioError(msg)
    if frames == 0:
        msg = "empty recording"
        raise AudioError(msg)
    if frames > max_seconds * SAMPLE_RATE:
        msg = f"recording longer than {max_seconds} seconds"
        raise AudioError(msg)
    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":  # pragma: no cover - WAV is little-endian; CI is little-endian
        samples.byteswap()
    return [sample / 32768.0 for sample in samples]

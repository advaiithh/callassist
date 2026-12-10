"""Tests for WAV validation and PCM wrapping."""

from __future__ import annotations

import io
import wave

import pytest

from ai.audio import (
    InvalidAudioError,
    pcm_to_wav,
    sample_rate_from_mime,
    silence_wav,
    validate_wav,
)

LIMITS = {"max_seconds": 60, "max_bytes": 2_000_000}


def wav(seconds: float, *, rate: int = 16_000, channels: int = 1, width: int = 2) -> bytes:
    frames = int(seconds * rate)
    return pcm_to_wav(b"\x01\x00" * frames * channels * (width // 2 or 1), sample_rate=rate,
                      channels=channels, sample_width=width)  # fmt: skip


def test_accepts_16k_mono_16bit() -> None:
    info = validate_wav(wav(2.5), **LIMITS)

    assert (info.sample_rate, info.channels, info.sample_width) == (16_000, 1, 2)
    assert info.duration_seconds == pytest.approx(2.5)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"not audio at all", "not a WAV"),
        (b"RIFF\x00\x00\x00\x00WAVEjunk", "could not be read"),
        (b"RIFF....WAVEnot really", "could not be read"),  # a bogus chunk size
        (wav(1, rate=44_100), "unexpected format"),
        (wav(1, channels=2), "unexpected format"),
        (pcm_to_wav(b"", sample_rate=16_000), "empty"),
        (wav(61), "longer than 60 seconds"),
    ],
)
def test_rejects_bad_audio_with_a_friendly_message(data: bytes, message: str) -> None:
    with pytest.raises(InvalidAudioError, match=message):
        validate_wav(data, **LIMITS)


def test_rejects_oversized_uploads_before_parsing() -> None:
    with pytest.raises(InvalidAudioError, match="too large"):
        validate_wav(b"x" * 101, max_seconds=60, max_bytes=100)


def test_pcm_to_wav_header() -> None:
    data = pcm_to_wav(b"\x00\x00" * 240, sample_rate=24_000)

    with wave.open(io.BytesIO(data)) as reader:
        assert reader.getframerate() == 24_000
        assert reader.getnchannels() == 1
        assert reader.getsampwidth() == 2
        assert reader.getnframes() == 240


def test_silence_wav_is_valid_input() -> None:
    assert validate_wav(silence_wav(0.5), **LIMITS).duration_seconds == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("mime", "rate"),
    [
        ("audio/L16;codec=pcm;rate=24000", 24_000),
        ("audio/L16; rate=16000", 16_000),
        ("audio/wav", 24_000),
        (None, 24_000),
    ],
)
def test_sample_rate_from_mime(mime: str | None, rate: int) -> None:
    assert sample_rate_from_mime(mime) == rate

"""Latency with the real weights (run by hand: ``python -m pytest -m slow -s``).

Put five short 16 kHz mono WAV clips in ``recordings/`` named ``<lang>_<n>.wav``
(for example ``hi_1.wav``) and point ``MODELS_DIR`` at the downloaded weights.
The test prints the latency per clip and per 30 seconds of audio for PROGRESS.md.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from app.audio import SAMPLE_RATE, decode_wav

RECORDINGS = Path(__file__).resolve().parent.parent / "recordings"


@pytest.mark.slow
def test_latency_on_five_clips() -> None:  # pragma: no cover - needs the weights
    clips = sorted(RECORDINGS.glob("*.wav"))[:5]
    if len(clips) < 5:
        pytest.skip("put five clips in localmodels/recordings/")
    from app.engines import load_engines  # noqa: PLC0415

    engines = load_engines(os.environ.get("MODELS_DIR", "/models"))
    assert engines.asr is not None

    for clip in clips:
        language = clip.stem.split("_")[0]
        samples = decode_wav(clip.read_bytes())
        started = time.perf_counter()
        transcript = engines.asr.transcribe(samples, language)
        seconds = time.perf_counter() - started
        audio_seconds = len(samples) / SAMPLE_RATE
        per_30 = seconds * 30 / audio_seconds
        sys.stdout.write(
            f"{clip.name}: {audio_seconds:.1f} s audio, {seconds:.2f} s to transcribe "
            f"({per_30:.2f} s per 30 s clip): {transcript[:60]}\n"
        )
        assert transcript

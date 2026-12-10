"""CallAssist local models: speech, translation and name-finding on your own server.

Privacy mode (BUILD_PROMPT Phase 9): the backend sends recordings here instead
of to a cloud provider, and uses IndicNER to mask people's names before any
text goes to an LLM. Nothing is stored; logs carry timings only.

Environment:
- ``LOCALMODELS_FAKE=1``: instant fake engines (tests, CI, demos without weights)
- ``MODELS_DIR``: where the weights were downloaded at build time
- ``LOCAL_MODELS_KEY``: when set, every model call needs ``X-Local-Models-Key``

Run with ``uvicorn app.main:create_app --factory``.
"""

from __future__ import annotations

import hmac
import logging
import os
import time
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.audio import MAX_BYTES, AudioError, decode_wav
from app.engines import Engines, EntityLabel, fake_engines, load_engines
from app.languages import ASR_LANGUAGES, is_translatable

VERSION = "1.0.0"
MAX_TEXT = 5000

logger = logging.getLogger("localmodels")


class AsrResponse(BaseModel):
    transcript: str
    language: str
    latency_ms: int


class TranslateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT)
    source: str
    target: str


class TranslateResponse(BaseModel):
    text: str
    latency_ms: int


class NerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT)


class EntityOut(BaseModel):
    start: int
    end: int
    label: EntityLabel
    text: str


class NerResponse(BaseModel):
    entities: list[EntityOut]
    latency_ms: int


def _elapsed(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def create_app(engines: Engines | None = None, *, api_key: str | None = None) -> FastAPI:
    """The service. Engines and key default to the environment."""
    if engines is None:  # pragma: no cover - chosen by the deployment
        engines = (
            fake_engines()
            if os.environ.get("LOCALMODELS_FAKE") == "1"
            else load_engines(os.environ.get("MODELS_DIR", "/models"))
        )
    key = os.environ.get("LOCAL_MODELS_KEY", "") if api_key is None else api_key
    app = FastAPI(title="CallAssist local models", version=VERSION, docs_url=None, redoc_url=None)

    def require_key(x_local_models_key: Annotated[str, Header()] = "") -> None:
        if key and not hmac.compare_digest(x_local_models_key.encode(), key.encode()):
            raise HTTPException(status_code=401, detail="missing or wrong key")

    guarded = [Depends(require_key)]

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "version": VERSION,
            "models": {
                "asr": engines.asr.name if engines.asr else None,
                "translate": engines.translation.name if engines.translation else None,
                "ner": engines.ner.name if engines.ner else None,
            },
        }

    @app.post("/asr", dependencies=guarded)
    async def asr(
        audio: Annotated[UploadFile, File()], language: Annotated[str, Form()]
    ) -> AsrResponse:
        if engines.asr is None:
            raise HTTPException(status_code=503, detail="speech model not installed")
        if language not in ASR_LANGUAGES:
            raise HTTPException(status_code=422, detail="unsupported language")
        data = await audio.read(MAX_BYTES + 1)
        try:
            samples = decode_wav(data)
        except AudioError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        started = time.perf_counter()
        transcript = engines.asr.transcribe(samples, language)
        latency = _elapsed(started)
        logger.info(
            "asr language=%s seconds=%.1f latency_ms=%d", language, len(samples) / 16_000, latency
        )
        return AsrResponse(transcript=transcript, language=language, latency_ms=latency)

    @app.post("/translate", dependencies=guarded)
    def translate(body: TranslateRequest) -> TranslateResponse:
        if engines.translation is None:
            raise HTTPException(status_code=503, detail="translation model not installed")
        if not is_translatable(body.source, body.target):
            raise HTTPException(status_code=422, detail="unsupported language pair")
        started = time.perf_counter()
        text = engines.translation.translate(body.text, body.source, body.target)
        latency = _elapsed(started)
        logger.info("translate %s->%s chars=%d latency_ms=%d", body.source, body.target,
                    len(body.text), latency)  # fmt: skip
        return TranslateResponse(text=text, latency_ms=latency)

    @app.post("/ner", dependencies=guarded)
    def ner(body: NerRequest) -> NerResponse:
        if engines.ner is None:
            raise HTTPException(status_code=503, detail="name model not installed")
        started = time.perf_counter()
        found = engines.ner.entities(body.text)
        latency = _elapsed(started)
        logger.info("ner chars=%d entities=%d latency_ms=%d", len(body.text), len(found), latency)
        return NerResponse(
            entities=[
                EntityOut(start=e.start, end=e.end, label=e.label, text=e.text) for e in found
            ],
            latency_ms=latency,
        )

    return app

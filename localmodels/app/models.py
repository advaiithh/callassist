"""The real AI4Bharat models on CPU. Imported only by ``load_engines``.

- ASR: ai4bharat/indic-conformer-600m-multilingual (CTC decoding, 22 languages)
- Translation: ai4bharat/indictrans2-indic-en-dist-200M and -en-indic-dist-200M
  (gated on Hugging Face: accept the terms, then build with an HF token)
- NER: ai4bharat/IndicNER (PER, LOC, ORG)

Covered by ``tests/test_integration.py`` (``pytest -m slow``), not by unit tests,
so it is omitted from unit-test coverage.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.engines import Engines, Entity, EntityLabel
from app.languages import FLORES

logger = logging.getLogger("localmodels")

ASR_MODEL = "ai4bharat/indic-conformer-600m-multilingual"
INDIC_EN_MODEL = "ai4bharat/indictrans2-indic-en-dist-200M"
EN_INDIC_MODEL = "ai4bharat/indictrans2-en-indic-dist-200M"
NER_MODEL = "ai4bharat/IndicNER"
_LABELS: dict[str, EntityLabel] = {"PER": "PER", "LOC": "LOC", "ORG": "ORG"}


def _path(models_dir: str, model_id: str) -> Path:
    return Path(models_dir) / model_id.replace("/", "--")


class ConformerAsr:
    name = "indic-conformer-600m"

    def __init__(self, models_dir: str) -> None:
        import torch  # noqa: PLC0415
        from transformers import AutoModel  # noqa: PLC0415

        self._torch = torch
        self._model = AutoModel.from_pretrained(
            str(_path(models_dir, ASR_MODEL)), trust_remote_code=True
        )

    def transcribe(self, samples: list[float], language: str) -> str:
        wav = self._torch.tensor(samples, dtype=self._torch.float32).unsqueeze(0)
        with self._torch.inference_mode():
            text: str = self._model(wav, language, "ctc")
        return text.strip()


class IndicTrans2:
    name = "indictrans2-dist-200M"

    def __init__(self, models_dir: str) -> None:
        import torch  # noqa: PLC0415
        from IndicTransToolkit.processor import IndicProcessor  # noqa: PLC0415
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer  # noqa: PLC0415

        self._torch = torch
        self._processor = IndicProcessor(inference=True)
        self._models: dict[str, tuple[Any, Any]] = {}
        for direction, model_id in (("indic-en", INDIC_EN_MODEL), ("en-indic", EN_INDIC_MODEL)):
            path = str(_path(models_dir, model_id))
            self._models[direction] = (
                AutoTokenizer.from_pretrained(path, trust_remote_code=True),
                AutoModelForSeq2SeqLM.from_pretrained(path, trust_remote_code=True).eval(),
            )

    def translate(self, text: str, source: str, target: str) -> str:
        direction = "indic-en" if target == "en" else "en-indic"
        tokenizer, model = self._models[direction]
        source_code, target_code = FLORES[source], FLORES[target]
        lines = text.split("\n")
        batch = self._processor.preprocess_batch(
            [line or " " for line in lines], src_lang=source_code, tgt_lang=target_code
        )
        inputs = tokenizer(batch, truncation=True, padding="longest", return_tensors="pt")
        with self._torch.inference_mode():
            generated = model.generate(
                **inputs, use_cache=True, min_length=0, max_length=512, num_beams=4
            )
        decoded = tokenizer.batch_decode(
            generated, skip_special_tokens=True, clean_up_tokenization_spaces=True
        )
        translated = self._processor.postprocess_batch(decoded, lang=target_code)
        return "\n".join(
            out if line.strip() else "" for line, out in zip(lines, translated, strict=True)
        )


class IndicNer:
    name = "indic-ner"

    def __init__(self, models_dir: str) -> None:
        from transformers import pipeline  # noqa: PLC0415

        self._pipeline = pipeline(
            "token-classification",
            model=str(_path(models_dir, NER_MODEL)),
            aggregation_strategy="simple",
        )

    def entities(self, text: str) -> list[Entity]:
        found: list[Entity] = []
        for item in self._pipeline(text):
            label = _LABELS.get(str(item["entity_group"]))
            if label is not None:
                start, end = int(item["start"]), int(item["end"])
                found.append(Entity(start, end, label, text[start:end]))
        return found


def _try(name: str, build: Any) -> Any:
    try:
        return build()
    except Exception:  # a missing or gated model should not stop the others
        logger.exception("could not load %s", name)
        return None


def load_all(models_dir: str) -> Engines:
    """Load whichever models are present in ``models_dir``."""
    return Engines(
        asr=_try("asr", lambda: ConformerAsr(models_dir)),
        translation=_try("translation", lambda: IndicTrans2(models_dir)),
        ner=_try("ner", lambda: IndicNer(models_dir)),
    )

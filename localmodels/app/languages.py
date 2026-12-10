"""The languages the self-hosted models serve, and their codes in each model's own scheme."""

from __future__ import annotations

from typing import Final

#: Our two-letter (or three-letter) code → IndicTrans2's FLORES-200 code.
FLORES: Final[dict[str, str]] = {
    "en": "eng_Latn",
    "as": "asm_Beng",
    "bn": "ben_Beng",
    "brx": "brx_Deva",
    "doi": "doi_Deva",
    "gu": "guj_Gujr",
    "hi": "hin_Deva",
    "kn": "kan_Knda",
    "ks": "kas_Arab",
    "kok": "gom_Deva",
    "mai": "mai_Deva",
    "ml": "mal_Mlym",
    "mni": "mni_Mtei",
    "mr": "mar_Deva",
    "ne": "npi_Deva",
    "or": "ory_Orya",
    "pa": "pan_Guru",
    "sa": "san_Deva",
    "sat": "sat_Olck",
    "sd": "snd_Arab",
    "ta": "tam_Taml",
    "te": "tel_Telu",
    "ur": "urd_Arab",
}

#: Languages IndicConformer-600M transcribes (the 22 scheduled languages).
ASR_LANGUAGES: Final[frozenset[str]] = frozenset(FLORES) - {"en"}


def is_translatable(source: str, target: str) -> bool:
    """IndicTrans2 translates between English and an Indian language, in either direction."""
    return source in FLORES and target in FLORES and source != target and "en" in {source, target}

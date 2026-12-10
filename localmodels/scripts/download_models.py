"""Download the AI4Bharat weights into ``MODELS_DIR`` (run at Docker build time).

The IndicTrans2 models are gated: accept their terms on Hugging Face first,
then pass a token with the build secret ``hf_token``. Set ``MODELS`` to a
comma-separated subset (``asr,translate,ner``) to build a smaller image.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

MODELS = {
    "asr": ["ai4bharat/indic-conformer-600m-multilingual"],
    "translate": [
        "ai4bharat/indictrans2-indic-en-dist-200M",
        "ai4bharat/indictrans2-en-indic-dist-200M",
    ],
    "ner": ["ai4bharat/IndicNER"],
}


def main() -> int:
    from huggingface_hub import snapshot_download  # noqa: PLC0415 - only in the image

    target = Path(os.environ.get("MODELS_DIR", "/models"))
    wanted = [name.strip() for name in os.environ.get("MODELS", "asr,translate,ner").split(",")]
    token_file = Path("/run/secrets/hf_token")
    token = token_file.read_text(encoding="utf-8").strip() if token_file.exists() else None
    for group in wanted:
        for model_id in MODELS[group]:
            sys.stdout.write(f"downloading {model_id}\n")
            snapshot_download(
                repo_id=model_id,
                local_dir=target / model_id.replace("/", "--"),
                token=token,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

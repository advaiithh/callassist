"""Download the AI4Bharat weights into ``MODELS_DIR`` (run at Docker build time).

All four repositories are gated: accept their terms on Hugging Face first,
then pass a token with the build secret ``hf_token``. Set ``MODELS`` to a
comma-separated subset (``asr,translate,ner``) to build a smaller image.

Each model is pinned to a commit, because ``trust_remote_code`` runs the
repository's own code: an upstream change is only picked up by editing this
file on purpose (docs/DECISIONS.md, D-085).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

#: Model repository → the commit to download (checked 2026-12-10).
REVISIONS = {
    "ai4bharat/indic-conformer-600m-multilingual": "2a77d305038dfc502fd9464e7d028b90381976cb",
    "ai4bharat/indictrans2-indic-en-dist-200M": "d66a2122ad6d28184f3dc3797b652bd80ae3f65f",
    "ai4bharat/indictrans2-en-indic-dist-200M": "2cfd0a20057756d756bf3e53528f492afc52f91a",
    "ai4bharat/IndicNER": "b56cb5e9bdf37cb0d653e658b3d4dbe563bebf34",
}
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
                revision=REVISIONS[model_id],
                local_dir=target / model_id.replace("/", "--"),
                token=token,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

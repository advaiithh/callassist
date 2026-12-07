# localmodels (Phase 9, optional)

A small FastAPI service that runs AI4Bharat's open models on CPU, so speech and translation can stay on our own server ("privacy mode"):

| Endpoint | Model |
|---|---|
| `/asr` | `ai4bharat/indic-conformer-600m-multilingual` |
| `/translate` | `ai4bharat/indictrans2-indic-en-dist-200M`, `ai4bharat/indictrans2-en-indic-dist-200M` |
| `/ner` | `ai4bharat/IndicNER` (adds PERSON masking to redaction) |

The backend routes here when `SPEECH_PROVIDER=local` (`LOCAL_MODELS_URL`). This folder gets its Dockerfile (ARM64 and x86), the model download at build time, and the Oracle Cloud Always Free deployment notes in Phase 9.

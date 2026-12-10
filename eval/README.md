# eval (Phase 11)

The evaluation harness's data and reports. The code lives in [`backend/evaluation/`](../backend/evaluation/) and runs in the backend's environment, calling the same functions the API calls.

## Run it

```
make eval                                    # fake mode: a plumbing check, no keys needed
make eval EVAL_MODE=live                     # the models configured in .env
make eval EVAL_MODE=live EVAL_ARGS="--languages hi,ta --limit 10 --pause 4"
```

Each run writes `reports/<date>.md` (`<date>-fake.md` in fake mode) and a JSON file with every prediction, for digging into mistakes. A full live run makes about 800 model calls. On a free tier, sample it with `--limit` (scenarios per language) and `--pause` (seconds between items). The other options are `--pipeline-items`, `--no-translations`, `--datasets` and `--out`.

The harness keeps nothing: it uses `core.settings_eval`, with in-memory data and no daily quota, so it never writes to Firestore.

## What it measures

| Metric | Module | Measured on |
|---|---|---|
| WER and CER, per language and speech provider | `wer.py` (`jiwer`) | recorded clips |
| chrF++ into English and from English | `chrf.py` (`sacrebleu`) | 240 translated items |
| Extraction precision, recall and F1, per field | `extraction_f1.py` | 300 text items |
| Authority top-1 and top-3; route accuracy | `routing.py` | 300 text items |
| Closure-verdict accuracy | `report.py` | 25 government replies |
| Latency p50/p95 per stage, and to the first draft | `latency.py` | every timed call |

[D-094](../docs/DECISIONS.md#d-094--how-the-metrics-are-defined) defines each metric exactly. In short, failed calls count as misses, a wrong value is both a false positive and a false negative, and WER normalises text by Unicode category so Indic vowel signs survive.

## Datasets

| File | Holds |
|---|---|
| `datasets/text/scenarios.jsonl` | 60 problems in English, each with the extraction a correct model gives |
| `datasets/text/{hi,bn,mr,ta}.jsonl` | the same 60 problems in Hindi, Bengali, Marathi and Tamil |
| `datasets/closure/closure.jsonl` | 25 closure replies with the grievance's points and the right verdict |
| `datasets/audio/manifest.jsonl` | the 100 clips to record: 20 scenarios × 5 languages |
| `RECORDING_CHECKLIST.md` | how to record those clips, one row per clip |

- **Record shape:** the loader joins these files into records of the documented shape: `id, language, audio_path?, reference_transcript, reference_english, expected_extraction`.
- **Expected values:** every expected authority comes from the closed list of 69 in `backend/legal/data/authorities.json`. Every expected state uses its canonical name. The loader refuses anything else.
- **Recordings:** they stay out of git (`datasets/audio/clips/` is ignored), because voices are personal data.

## Reviewing (owner)

The scenarios and translations were generated for this build and are marked `"reviewed": false`. Each report states how much of the data is reviewed.

1. Read each line, ideally with a native speaker for each language.
2. Fix anything unnatural or wrong.
3. Set `"reviewed": true` on the lines you have checked.

A text item counts as reviewed only when both its scenario and its translation are.

**Adding a language:** add `datasets/text/<code>.jsonl` with one line per scenario, then add the code to `LANGUAGES` in `backend/evaluation/datasets.py`.

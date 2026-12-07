# eval (Phase 11)

The evaluation harness that turns quality claims into numbers.

- `datasets/`: one record per item: `id, language, audio_path?, reference_transcript, reference_english, expected_extraction.json`. It holds a hand-reviewed text set (60 scenarios × 5 languages) and about 100 recorded clips.
- Scripts: `wer.py` (WER/CER with `jiwer`), `chrf.py` (chrF++ with `sacrebleu`), `extraction_f1.py`, `routing.py` (authority top-1/top-3) and `latency.py` (p50/p95).
- `reports/`: `make eval` writes `reports/<date>.md` with tables and short commentary.

Until Phase 11, `make eval` prints this status and exits non-zero.

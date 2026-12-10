"""The evaluation harness (Phase 11): quality claims turned into numbers.

``python -m evaluation`` (``make eval``) runs the datasets in ``eval/datasets``
through the same AI tasks the app uses and writes ``eval/reports/<date>.md``.
Each metric lives in a small module of its own (``wer``, ``chrf``,
``extraction_f1``, ``routing``, ``latency``) so it can be unit-tested on tiny
known examples.
"""

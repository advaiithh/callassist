"""Cases: Pydantic models, the ``CaseRepository`` and REST views (Phase 1).

The repository has two implementations behind one protocol: Firestore for
production and an in-memory fake for tests; both pass the same contract tests.
"""

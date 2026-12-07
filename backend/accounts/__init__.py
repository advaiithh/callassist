"""Firebase ID-token authentication, consent records and account deletion (Phase 1).

Personal details (name, address, phone, email) live here and in their own
Firestore collection. Nothing in ``ai/`` may import from this package's
personal-data modules; a test enforces that boundary.
"""

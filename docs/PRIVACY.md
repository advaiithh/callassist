# Privacy

> **Status:** these principles are fixed from Phase 0. The full privacy notice (DPDP Rules 2025 readiness, retention periods, and the in-app notice text in each language) is written in Phase 10.

## Principles

1. **Personal details never go to an AI provider.** Name, address, phone, email and ID numbers are typed into a separate form, stored in their own Firestore collection (`users/{uid}/personal`), and merged into the final draft only on our server.
2. **What the citizen says is masked before any text model sees it.** Aadhaar, PAN, phone, email, PIN code and account-like numbers are replaced with placeholders, then restored on our server.
3. **Audio and photos are never stored.** They are processed in memory and discarded. Firebase Cloud Storage is not used at all.
4. **The free tier has a caveat, and we say so.** On the Gemini API free tier, Google may use inputs to improve its products. Because the voice itself goes to Gemini, the app tells users this before recording, asks them not to speak ID numbers, and offers a self-hosted speech mode (Phase 9) for sensitive cases.
5. **Consent comes first.** A plain-language notice in the user's language, read aloud, says what is processed, by whom (Google Gemini or Groq) and why. Consent is recorded with its version, language and time.
6. **Deleting is real.** "Delete my data" removes the user's cases, personal details and consent records (`DELETE /api/me/`).
7. **Logs never contain content.** AI calls log provider, latency, token counts and outcome only. Transcripts and personal data are filtered out of logs (Phase 10).
8. **What stays on the phone is short-lived.**
   - **The journey** (turns, analysis, drafts) is kept in the tab's `sessionStorage`. It is gone when the tab closes, and cleared on sign-out and on "Delete all my data".
   - **Recordings made offline** wait in IndexedDB on the device and are deleted as soon as they have been transcribed.
   - **Not kept in the browser:** typed personal details, only the id of their server record.
   - **Not cached:** the service worker caches the app and fonts, never API responses (D-060, D-063, D-064).
9. **Reminder emails use only what the citizen typed for them.**
   - **The address:** the optional email in "Your details" (D-076).
   - **The email itself:** the case title, the deadline and its date.
   - **The logs:** counts only.

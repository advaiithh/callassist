# CallAssist AI: build plan

This is `BUILD_PROMPT.md` restated in my own words, one phase at a time. Each phase ends with green tests, an entry in `PROGRESS.md`, a commit and a `phase-N-done` tag. The next phase starts only when the owner says so.

Where `BUILD_PROMPT.md` and the earlier PDF build guide disagree, `BUILD_PROMPT.md` wins (see D-001 in `DECISIONS.md`).

## Guiding rules for every phase

- **Rs 0 to run.** Only free tiers: Gemini, Groq, Firebase Spark (Auth, Firestore, Hosting; no Cloud Storage), Render free, GitHub Actions.
- **The citizen files.** We prepare text and PDFs and link to the official portal. We never scrape, fill forms or solve CAPTCHAs.
- **Law lives in code.** Deadlines, routing, templates and the escalation ladder are plain, tested Python. The AI only extracts facts and words items.
- **Personal data never reaches an AI provider.** It is typed into a separate form, stored in a separate collection, and merged into the draft on our server.
- **No audio or images are kept.** They are processed in memory and dropped.
- **Everything works offline in `AI_MODE=fake`.** Tests, CI and the demo need no keys.

## Phase 0: scaffold, tooling, CI

**Goal:** a production-shaped monorepo that does almost nothing yet, but proves the whole toolchain end to end.

- A Django 5.2 LTS API with one endpoint, `GET /api/health/`. It returns `status`, `ai_mode` and the git short SHA.
- A React 18 + Vite + TypeScript (strict) + Tailwind app whose Home page calls that endpoint and shows "Backend: ok".
- Tooling: ruff, mypy (strict), pytest + coverage, ESLint, Prettier, Vitest, Playwright and pre-commit. A cross-platform `Makefile` (works on Windows and Linux) with `setup`, `dev`, `test`, `lint`, `format`, `smoke` and `eval`.
- GitHub Actions CI: backend lint and tests with coverage, frontend lint, unit tests and build, and a headless Playwright smoke test against the real backend.
- Docs: this plan, decisions, progress, a Mermaid architecture diagram, and a README with setup steps.

**Done when:** `make lint` and `make test` pass locally and in CI, and `phase-0-done` is tagged.

## Phase 1: auth, consent and the data layer

**Goal:** signed-in users own their cases, and personal details live apart from case content.

- A DRF authentication class that verifies Firebase ID tokens. Tests use a fake verifier that accepts `Bearer test:<uid>`.
- A `CaseRepository` interface with a Firestore version and an in-memory version, both passing the same contract tests (the Firestore one runs against the emulator).
- Collections `users/{uid}/cases`, `users/{uid}/personal` and `users/{uid}/consents`.
- Endpoints for case CRUD, recording consent, and deleting everything a user has (`DELETE /api/me/`).
- Firestore security rules (owner-only), with their own tests.
- A test that fails if anything in `ai/` touches personal data.
- Frontend: Firebase Auth (Google, email and anonymous), a token-attaching API client and a minimal Cases page.

## Phase 2: legal core (no AI)

**Goal:** a deterministic legal engine with 100% test coverage.

- `rules.py` holds every statutory number as a named, cited constant.
- `deadlines.py` computes typed RTI and grievance deadlines, each tagged with its rule and section. It covers 48 hours, APIO +5, deemed refusal, FAA 30/45, the CIC's 45-day early second appeal, and leap years.
- `portal.py` makes text RTI Online-safe: ASCII transliteration, allowed characters only, at most 3,000 characters, and a PDF flag when the text is longer.
- `router.py` picks the right channel and handles exclusions and Central vs state.
- `escalation.py` is the escalation ladder as a strict state machine.
- Five logic-free templates.
- JSON data (authorities, state portals with `verified: false` fees, the 22 languages), validated by Pydantic.
- Hypothesis property tests for deadlines and portal text.

## Phase 3: AI provider layer, redaction, prompts

**Goal:** provider-agnostic, validated AI calls that are fully fake-able.

- Protocols for LLM, Speech, Vision, TTS and Embedder, plus a registry driven by `AI_MODE`.
- `complete_json()`: Gemini first, then Groq on 429, 5xx or timeout, with backoff and a timeout. Output is validated by Pydantic with one repair retry. Logs record metadata only, never content.
- `redact.py` masks Aadhaar, PAN, phone, email, PIN and account numbers, including Indic digits, with an exact restore.
- Versioned prompts that treat citizen text as data.
- A per-user daily usage limit and a kill switch.
- A live smoke script (needs keys; I will ask for them).

## Phase 4: speech in and out

**Goal:** speak, see the transcript and an English translation, and hear the draft read back.

- Browser recording to 16 kHz mono WAV, with a 60 s cap, a level meter, a timer and a friendly message when microphone access is denied.
- `transcribe()` uses Gemini, with Groq Whisper (plus LLM translation) as the fallback.
- `speak()` uses Gemini TTS, or tells the browser to use its own `speechSynthesis`.
- Upload validation on the server.
- A live probe script that records which of the 22 languages actually work. The language picker trusts its results.

## Phase 5: conversation engine

**Goal:** a short voice conversation that ends in validated drafts.

- A session state machine: collecting, clarifying (at most 4 follow-ups), confirming, drafted. It stores masked text only.
- `/api/analyze/` runs redact, extract and route, then asks one follow-up question in the user's language.
- `/api/draft/` has the LLM write only the numbered items, then fills the template, makes the portal-safe version, translates it and restores personal data.
- Multi-subject RTIs are split. Excluded matters are redirected, never drafted.
- 25 golden scenarios, including a spy test proving no personal data reaches the fake LLM.

## Phase 6: frontend experience

**Goal:** a phone-first PWA that people with low literacy can use.

- Screens: language, consent, talk, details, review, output and the cases dashboard.
- UI in 11 languages (machine-translated, flagged `needs_review`).
- Print-to-PDF views with Noto Sans for each script.
- WCAG 2.1 AA, offline shell and queue, cold-start messaging, a disclaimer on every output.
- Tests: Playwright happy paths in Hindi and Tamil, axe and Lighthouse budgets.

## Phase 7: closure checker, reply checker, escalation

**Goal:** the post-filing features that Samadhan Didi lacks.

- Check a closure reply (photo or text): the AI gives a verdict, and code decides the next step and its date.
- Check an RTI reply for unreasoned Section 8 refusals and missing FAA details, then draft the first appeal.
- Auto-draft CPGRAMS appeals, the "action taken on grievance no. X" RTI, and first and second appeals.

## Phase 8: reminders

**Goal:** nobody misses a statutory date.

- A secret-protected cron endpoint sends emails in the user's language 7, 3 and 1 day before a deadline and on the day. It never sends the same reminder twice.
- A GitHub Actions cron runs it daily at 09:00 IST, which also wakes the Render server.

## Phase 9: privacy mode (optional)

**Goal:** speech and translation that never leave our own server.

- A FastAPI service running AI4Bharat IndicConformer, IndicTrans2 and IndicNER on CPU (Docker, ARM64 and x86).
- `SPEECH_PROVIDER=local` routes speech there, and IndicNER adds name masking.
- Contract tests, plus a slow latency test.

## Phase 10: security and privacy hardening

- Throttling, strict CORS, security headers and a CSP.
- Upload size and type checks.
- A log filter that strips personal data.
- `pip-audit`, `npm audit` and gitleaks in CI.
- A complete `PRIVACY.md` (DPDP Rules 2025 readiness) and a working "Delete my data" button.

## Phase 11: evaluation harness

- Datasets: 60 scenarios × 5 languages of text, plus about 100 audio clips that the owner records.
- Metric scripts: WER/CER, chrF++, extraction F1, routing top-1/top-3, closure accuracy, latency p50/p95.
- `make eval` writes a dated report.

## Phase 12: deploy and launch

- `render.yaml`, Firebase Hosting config with a CSP, production settings and a production smoke test.
- The final README with demo, results and honest limits.
- Tag `v1.0.0`.

## Open questions (none block Phase 0)

1. **License.** The repo will be public, and without a license nobody else may reuse the code. MIT is common for portfolio projects; the choice is yours.
2. **CPGRAMS appeal filing window.** It is not confirmed, so in Phase 2 it is stored as configurable data with `verified: false`.
3. **State RTI fees.** These are unverified until checked; also stored with `verified: false` in Phase 2.
4. **API keys.** Phase 3 needs Gemini and Groq keys for the live smoke test, and Phase 1 needs a Firebase project. I will ask at that point.

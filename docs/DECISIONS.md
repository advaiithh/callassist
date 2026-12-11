# Decisions

Defaults chosen without asking, and every place where the build deviates from `BUILD_PROMPT.md` (rule 1 and rule 10 of its section 2). Newest decisions go at the bottom.

## Phase 0

### D-001 · `BUILD_PROMPT.md` is the source of truth over the PDF build guide
The earlier PDF guide ("AI Voice Assistant for Complaints and RTI – Build Guide", 7 Dec 2026) and `BUILD_PROMPT.md` disagree in several places. The owner re-issued `BUILD_PROMPT.md` as the instruction to build, so it wins:

| Topic | PDF guide | Decision (`BUILD_PROMPT.md`) |
|---|---|---|
| PDF output | jsPDF / @react-pdf/renderer | Print-styled HTML + Noto Sans and the browser's "Save as PDF"; JS PDF libraries mis-shape Indic conjuncts |
| Firestore paths | `cases/{uid}/items/{caseId}` | `users/{uid}/cases/{caseId}`, with personal details in `users/{uid}/personal` |
| Reminders | 3 days before | 7, 3 and 1 days before, and on the day; idempotent |
| Authority output | one `authority` | top-3 `authority_candidates` with score and reason |
| Request types | 4 | 6 (adds `cpgrams_appeal`, `excluded`) |
| TTS fallback | Indic Parler-TTS, then browser | browser `speechSynthesis` |
| Frontend language | JavaScript | TypeScript (strict) |
| Deadline engine | no APIO +5, no Section 6(3) restart, no CIC 45-day early appeal | all of these, table-tested (Phase 2) |
| Redaction | Aadhaar, phone, email, PIN | adds PAN, bank-account-like numbers and Indic digits (Phase 3) |

### D-002 · Repository location
The repo is `callassist/` inside the owner's `VOICE ASSISTANT` folder, next to the PDF guide, which stays outside the repo. That folder is synced by OneDrive. Git ignores `.venv/` and `node_modules/`, but OneDrive still syncs them. If npm ever fails with `EPERM`/"file in use", pause OneDrive sync or clone the repo outside OneDrive.

### D-003 · A cross-platform Makefile
The owner develops on Windows; CI runs on Linux. GNU make 4.4.1 was installed on Windows with `winget install ezwinports.make`. On Windows the Makefile forces `SHELL := cmd.exe`, so it behaves the same from PowerShell and Git Bash. Every recipe is a single `cd <dir> && <command>`, which means the same thing in `cmd` and `sh`. `make help` uses `$(info)` so its layout is identical everywhere.

### D-004 · Windows Smart App Control
Smart App Control (SAC) is on and blocks unsigned or low-reputation native binaries. Observed so far:
- The venv's `*.exe` launchers (`pip-compile.exe`, `mypy.exe`, …) are blocked. **Every Python tool runs as `python -m <tool>`**, in the Makefile and in the docs.
- mypy ≥ 1.19 needs the compiled `librt` extension, whose DLL is blocked. **mypy is pinned `>=1.18,<1.19`** (1.18.2's compiled wheel loads fine). The matching stubs are `django-stubs` 5.2.x and `djangorestframework-stubs` 3.16.x; 5.2.x is the line that targets Django 5.2 LTS anyway.
- pre-commit's own hook environments hit the same launcher block, so the `pre-commit-hooks` entries are overridden to run as `python -m pre_commit_hooks.<hook>`.
- ruff, Node, Vite 8, Vitest and Playwright's Chromium all run.

SAC stays on: turning it off is the owner's call and cannot be undone without reinstalling Windows. CI uses the same pins, so local and CI results match. Revisit the mypy pin when `librt` stops being blocked.

### D-005 · Django 5.2 LTS
"Django 5.x" is met with 5.2, the long-term-support release (security fixes until April 2028).

### D-006 · No SQL database
Firestore is the only datastore, so `DATABASES = {}`, which Django fills with its no-op "dummy" backend. No `contrib.auth`, admin or sessions are installed; DRF runs with `UNAUTHENTICATED_USER = None`. pytest-django's `live_server` needs a SQL database, so the tests use a small stdlib WSGI server fixture (`tests/conftest.py::api_server`) that still exercises real HTTP.

### D-007 · Deny-by-default API, JSON only
DRF's default permission is `IsAuthenticated`, so every new view needs auth unless it opts out, as `/api/health/` does. Only the JSON renderer and parser are enabled (no browsable API). Unknown URLs and server errors return JSON with plain-language, translatable messages.

### D-008 · How `/api/health/` finds its version
`APP_VERSION`, then `RENDER_GIT_COMMIT` (set by Render), then `GITHUB_SHA` (set by Actions), then `git rev-parse --short=7 HEAD`, then `"unknown"`. Full 40-character SHAs are shortened to 7 characters. The result is computed once per process.

### D-009 · Hermetic test settings
`core/settings_test.py` sets `AI_MODE=fake` and a test-only secret *before* importing the main settings, so a developer's `.env` (for example `AI_MODE=live`) can never leak into tests. The mypy Django plugin uses the same module, so `make lint` never needs real secrets.

### D-010 · Secret-key guard
`DJANGO_SECRET_KEY` values of `""` or `change-me` are refused at startup when `DJANGO_DEBUG` is off. Only in DEBUG does a clearly named development key stand in. Startup fails loudly rather than running production with a known key.

### D-011 · Time zone
`TIME_ZONE = "Asia/Kolkata"` with `USE_TZ = True`. Statutory deadlines are Indian calendar dates, so "today" must mean today in IST. Datetimes are still stored timezone-aware, and ruff's `DTZ` rules forbid naive datetimes.

### D-012 · Backend dependency pinning
Top-level dependencies live in `requirements.in` and `requirements-dev.in`, pinned with pip-tools into `requirements.txt` (used by Render) and `requirements-dev.txt`; run `make lock`. The locks were compiled on Windows, so they include `tzdata` and `colorama`, which are harmless on Linux.

### D-013 · Frontend versions
- React **18.3** as the stack specifies, even though React 19 exists.
- Vite 8, TypeScript 6.0 (typescript-eslint supports `<6.1`), and Tailwind CSS 4 through `@tailwindcss/vite` (no config file needed).
- TanStack Query and i18next from day one, so data fetching has one pattern and every string is translatable from the first commit.
- React Router waits for Phase 1, when a second page exists.
- TypeScript 6 no longer auto-includes `@types/*`, so every `tsconfig` lists its `types` explicitly.

### D-014 · ESLint 10 without `eslint-plugin-jsx-a11y`
`eslint-plugin-jsx-a11y` 6.10 supports ESLint ≤ 9, and ESLint 9 is end-of-life. The supported linter comes first: ESLint 10 with `typescript-eslint` `strictTypeChecked`, react-hooks and react-refresh. Accessibility is enforced by **axe-core in Playwright**: any serious or critical violation fails CI. Phase 6 adds Lighthouse. Re-add jsx-a11y when it supports ESLint 10.

### D-015 · Extra-strict TypeScript
On top of `strict`: `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noImplicitReturns` and `noUnused*`. API responses are checked at runtime by type guards before the UI sees them.

### D-016 · Local API calls go through the Vite proxy
In development the browser calls relative `/api/...`, and Vite proxies it to Django on `127.0.0.1:8000`, so CORS does not come into play locally. In production `VITE_API_URL` points at Render, and Django's CORS allow-list names the Firebase Hosting origin.

### D-017 · End-to-end tests use the real stack
Playwright starts real Django (`AI_MODE=fake`) and the Vite dev server. It runs on a desktop Chromium profile and a Pixel 7 profile, because the app is phone-first. There are **no retries**: a flaky test gets fixed (BUILD_PROMPT rule 5).

### D-018 · `.env.example` changes
Section 5 puts four email variables on one line (`EMAIL_HOST= EMAIL_PORT=587 …`). Dotenv parsers need one variable per line, so they are split. `LOG_LEVEL` was added.

### D-019 · Files that wait for their phase
- `reminders.yml` → Phase 8. A daily cron hitting an endpoint that doesn't exist yet would fail every day.
- `render.yaml` and `firebase.json` → Phase 12.
- The full `PRIVACY.md` → Phase 10.
- Noto fonts → Phase 6.

The backend packages from section 4 already exist, each with a docstring saying which phase fills it.

### D-020 · `make eval` and `make deploy`
Both exist, as section 4 asks, but print which phase delivers them and exit non-zero. A placeholder that "passes" would be misleading.

### D-021 · Lint rules that encode the quality bar
ruff enables `T20` (no print debugging), `ERA` (no commented-out code), `TD003` (every TODO needs an issue link), `S` (bandit), `DTZ` (no naive datetimes) and `BLE` (no blind `except`). ESLint bans `console.log`. These turn section 9's quality bar into failing checks instead of reminders.

### D-022 · CI shape
Three parallel jobs (backend, frontend, e2e) with pip, npm and Playwright-browser caches, `permissions: contents: read`, and cancel-superseded concurrency. Actions are pinned to current major tags (checkout/setup-python/setup-node/upload-artifact v7, cache v6, as of Dec 2026). Pinning to commit SHAs is part of Phase 10 hardening.

### D-023 · Pre-commit scope
The hooks are file hygiene, private-key detection, ruff, ESLint and Prettier. mypy and the test suites are too slow to run on every commit; `make check` and CI run them.

## Phase 1

### D-024 · More version holds for Smart App Control
The same block as D-004 hit two more brand-new native binaries, so both are held at the newest release that loads:
- **grpcio and grpcio-status at 1.76.** Firestore's client needs grpcio, and grpcio 1.86's `cygrpc` DLL is blocked. google-api-core warns that grpcio < 1.83 lacks post-quantum TLS and will be required from April 2027, so this pin must be lifted before then. Test this on the owner's PC first.
- **Vite at exactly 8.4.1, in both npm packages.** Vite 8.4.2 brings rolldown 1.4.0, whose native binding is blocked; 8.4.1 (rolldown 1.3.4) loads.

The tests ignore the two warnings this causes: grpcio's post-quantum notice, and google-crc32c's pure-Python fallback.

### D-025 · Demo modes for sign-in and storage
Two settings make the whole app usable offline with no accounts, which section 9 asks for:
- `AUTH_MODE=fake` accepts `Bearer test:<uid>`.
- `DATA_BACKEND=memory` keeps data in process.

The frontend switches to a matching demo sign-in whenever no Firebase web config is set. `core.env.ensure_safe_for_production` refuses both modes whenever `DJANGO_DEBUG` is off, so neither can ever run in production by mistake. Production values are `AUTH_MODE=firebase` and `DATA_BACKEND=firestore`.

### D-026 · Firestore rules are stricter than "read and write your own"
Section 8 asks that users "read and write only their own documents". The rules let a signed-in user **read** their own documents but **write nothing**. The Django API, through the Admin SDK, is the only writer, so a browser can never hand-edit a deadline or a status, and the API stays the single place that validates data. The frontend never talks to Firestore directly, so nothing is lost. 13 emulator tests cover the rules.

### D-027 · How the Firestore emulator fits into the tests
- **Tooling package:** firebase-tools, the rules tests and their dependencies live in a small `firebase/` npm package, so the frontend stays lean. `firebase.json` stays at the repo root for Hosting (Phase 12).
- **Backend tests:** `make test-backend` runs the whole suite under `firebase emulators:exec`, so the Firestore half of the repository contract tests, and the coverage gate, always run against a real Firestore.
- **Quick runs:** `make test-backend-fast`, or a bare `pytest`, deselects the `emulator` tests (deselected, not skipped) for quick feedback without Java.

### D-028 · Endpoints for personal details
`POST /api/me/personal/` and `GET`/`PUT /api/me/personal/{id}/` were added now, though the "Your details" form arrives in Phase 6, because the storage layer is part of Phase 1. A case points to them through `personal_ref`, which may be empty until the citizen fills in the form; section 7 shows it as a plain `str`.

### D-029 · Timestamps
- **One format:** every stored datetime uses one fixed-width UTC format (`2026-12-08T08:30:04.000123Z`), so Firestore's string ordering equals time ordering.
- **No repeats:** `core.timeutil.utc_now()` never returns the same value twice in a process. Windows' clock can tick in ~15 ms steps, so without this two cases created back to back could be listed in the wrong order.

### D-030 · Frontend: React Router 7 and zod
- **React Router 7:** React Router 8 requires React 19, while the stack fixes React 18. Router 7 supports React 18 and has the same API.
- **zod:** API responses are now validated with zod schemas instead of hand-written type guards. It's the most widely used option, and later phases validate much larger payloads (extractions, drafts).

### D-031 · No Django user table
`FirebaseUser` is a small frozen dataclass with `uid`, `sign_in_provider` and `is_authenticated`. Users are identified only by their Firebase uid. A request for another user's case returns 404, never 403, so the API never confirms that someone else's case exists.

## Phase 2

### D-032 · Choices inside the deadline engine
- **Counting days:** the day of the triggering event is excluded, so the last day is the base date plus N days, the usual legal convention.
- **48 hours** becomes 2 calendar days, because deadlines are tracked as dates.
- **APIO +5 days** applies to both the 30-day and the 48-hour periods. The Act adds the 5 days to "the period for response specified under sub-section (1) of section 7", which includes the proviso.
- **Transfers (Section 6(3)):** `rti_deadlines` takes an extra `transferred_on` argument. The reply clock restarts on that date, and a `transfer_due` date (filing + 5 days) is added.
- **Second appeal with no FAA order:** the 90 days are counted from the **30-day** due date, not the 45-day maximum. That gives the citizen the earlier, safer last day; filing early is never wrong.
- **CIC early second appeal:** "45 days after the first appeal" is produced only for Central cases. It is CIC practice, not a rule that applies to SICs.
- **CPGRAMS appeal window:** unknown, so `null` with `verified: false` in `legal/data/cpgrams.json`. No `appeal_last_day` is invented; the UI tells the citizen to check with the authority.

### D-033 · Sections cited beyond BUILD_PROMPT section 6
Section 6 of BUILD_PROMPT gives the time limits but not every section number. These citations come straight from the Act's text: **Section 7(1)** for the 30-day reply and its 48-hour proviso, and **Section 5(2)** for the APIO's extra 5 days. Everything else cites only what section 6 names. The owner should confirm these two before launch.

### D-034 · Portal text keeps line breaks
BUILD_PROMPT lists the characters the RTI Online box accepts but says nothing about line breaks. It also asks for trimming "at a line boundary", which implies multi-line text. Line breaks are therefore kept; they keep numbered items readable. If the live portal rejects them, `legal/portal.py` can join lines with "; " in one place.

Other portal choices:
- Accented Latin letters lose their accents (é becomes e).
- ₹ becomes "Rs".
- Any non-Latin script is removed: the portal version is the English draft.
- When text overflows, the cut version ends with a fixed note saying the complete application is attached as a PDF, still within 3,000 characters.

### D-035 · Reference data is honest about what isn't known
- **State portals:** a URL is listed only where it is well known (9 grievance or RTI portals); the rest are `null`.
- **State RTI fees:** all `null`, so no amount is guessed. A state RTI application without a verified fee says "the application fee prescribed by <state> is paid", and the UI warns.
- **Union territories:** those without their own commission (Delhi, J&K, Ladakh, Chandigarh, and others) send second appeals to the CIC. This is the one case where a non-Central authority routes to the CIC; the router test exempts exactly these.
- **Verification:** every state entry is `verified: false`, and `authorities.json` is `reviewed: false`.

### D-036 · Router input is not the AI extraction
`legal/router.py` takes a small `RouteRequest` dataclass, not `ai.schemas.Extraction`, so `legal/` never imports `ai/`. Two additions to the spec's types:
- an exclusion reason of `"rti"`, meaning "this grievance is really an RTI matter": it re-routes into the RTI flow;
- `Route.confident`, which is `False` for unknown levels and for unverified state data, so the UI can ask instead of assuming.

### D-037 · Ladder entry points
A case can start at any rung (DRAFT → GRIEVANCE_FILED, RTI_FILED, FIRST_APPEAL_FILED, …), because citizens arrive at different points. From CLOSURE_CHECKED, filing an RTI is allowed directly as well as through the CPGRAMS appeal: RTI is always available, and the appeal window is unconfirmed. Every filed stage can be marked resolved or closed. A breadth-first test proves every stage is reachable and every path can reach DONE.

## Phase 3

### D-038 · Fake answers live in the package, not in `tests/`
BUILD_PROMPT puts the fake fixtures in `tests/fixtures/ai/`. They are in `backend/ai/fake_data/scenarios.json` instead, because `AI_MODE=fake` is also the offline demo and production images don't ship `tests/`. Tests script their own worst-case answers through `FakeLLM(responder=...)`.

`FakeLLM` knows which prompt it was sent from the header line every prompt starts with (`### prompt: extract.v1`). That header also makes logs and evaluation reports unambiguous about prompt versions.

### D-039 · How redaction decides what is an Aadhaar number
- **Aadhaar:** a 12-digit number is labelled `AADHAAR` only if it passes the Verhoeff checksum that UIDAI uses. Any other long run of digits (9–18) is still masked, as `ACCOUNT`, so nothing leaks either way; the label just stays honest.
- **PIN codes:** six-digit numbers written after Rs, INR, ₹ or "rupees" are treated as amounts, not PIN codes.
- **Digits in Indian scripts:** these are normalised one character at a time, so positions line up and `restore()` returns the original script exactly. A Hypothesis property test checks this for any text.

### D-040 · AI failures are typed errors
`complete_json` returns a validated model or raises one of these: `AllProvidersFailedError`, `InvalidAIOutputError`, `UsageLimitError`, `AIDisabledError` or `AIConfigurationError`. The conversation layer (Phase 5) turns each into the safe, plain-language message in `ai.errors.SAFE_MESSAGE`. A repair prompt quotes only field names and error messages, never values, and logs never contain prompt or answer text (a test proves both).

### D-041 · What counts against the daily quota
One call to `complete_json` counts as one AI operation, whatever retries or fallbacks happen inside it. Fake mode is never counted, and calls without a uid (scripts) are never counted. Days are Indian calendar days (`TIME_ZONE = Asia/Kolkata`). Counts live in `users/{uid}/usage/{date}` and are deleted by `DELETE /api/me/`.

### D-042 · `make smoke` is the live AI check
As Phase 3 specifies, `make smoke` runs `scripts/smoke_ai.py`: one Hindi and one Tamil extraction against the real providers. The earlier health check moved to `make smoke-health`.

### D-043 · Groq without its SDK
Groq is called through its OpenAI-compatible endpoint with plain `httpx`, so tests mock it with `respx`. Gemini uses the official `google-genai` SDK, with the client injected so tests never touch the network. `ai/gemini.py` is fully covered by tests that use a stand-in client.

### D-044 · Authority shortlist
The extraction prompt lists the top 25 authorities. With a Gemini embedding model configured, they are ranked by cosine similarity, and the authority vectors are computed once per process. Without one, or if embedding fails, keyword search from `legal.data` takes over. The validator accepts any name from the full closed list, never a name outside it.

## Phase 4

### D-045 · The server checks the WAV itself
`ai/audio.py` reads the RIFF header with the standard-library `wave` module and accepts only 16 kHz, mono, 16-bit PCM, non-empty, at most `MAX_AUDIO_SECONDS` long and at most `MAX_UPLOAD_BYTES`. The file name and declared content type are never trusted.
- **Before reading the body:** a request whose `Content-Length` exceeds the limit plus 64 kB is refused with 413.
- **No disk:** Django is configured with only the in-memory upload handler, so a recording is never written to disk.
- **Rejections:** each comes with a plain-language message the UI can show as it is.

### D-046 · Speech providers and translation
- **Gemini:** one call returns the transcript in the original script plus the English translation (`transcribe.v1`).
- **Groq Whisper fallback:** gives the transcript only; the English then comes from a text-only `to_english.v1` call.
- **Transcription is not one prompt:** it doesn't go through `complete_json`. It is one provider call each, in order, and an unparseable Gemini answer counts as that provider failing.
- **Quota:** one transcription counts as one AI operation.

### D-047 · Read-back defaults to the phone's voice
Gemini TTS is used only for languages the live probe marked `gemini_tts_supported`. Today none are marked, because the probe needs keys. Every other case returns `{"fallback": "browser"}`, and the frontend uses `speechSynthesis` with an `xx-IN` locale. A TTS failure also falls back to the browser instead of erroring, because reading aloud is a convenience, never a blocker.

### D-048 · Which languages offer voice input
`GET /api/languages/` returns `voice_input = gemini_asr_tested` in live mode, so the picker shows "type instead" for anything unprobed, as Phase 4's DoD asks. In fake mode `voice_input` is always true, because the scripted speech "hears" every language and the offline demo should show the voice flow.

### D-049 · How the probe picks its test sentence
`scripts/probe_languages.py` doesn't hard-code 22 translations. It asks the live LLM to translate one English sentence into each language, reads that aloud with Gemini TTS, transcribes it back, and compares the two with a character-level ratio; ≥ 0.6 counts as a pass. That tests the round trip a citizen actually uses.

### D-050 · Recording in the browser
- **Testable recorder:** `src/lib/audio.ts` reaches every browser API through an injectable `AudioDeps` object, so the recorder is unit-tested with fakes.
- **End to end:** Playwright drives it with Chromium's fake microphone (`tests/fixtures/hindi_sample.wav`, a generated 3-second tone).
- **Feedback while recording:** the level meter is decorative (`aria-hidden`); the "Listening… 0:12 of 1:00" status text carries the information for screen readers.
- **Limit:** recording stops itself at 60 seconds and tells the citizen why.

## Phase 5

### D-051 · Where masked values live
A session (`users/{uid}/sessions/{id}`) holds only masked turns and the masked extraction. The originals behind `[PHONE_0]` and the other placeholders live in their own document (`users/{uid}/vaults/{id}`), which is read only when the final draft is assembled. `DELETE /api/me/` erases both.

### D-052 · The letter is translated with tokens in place of personal details
The template is rendered with `[APPLICANT_NAME]`, `[APPLICANT_ADDRESS]`, `[APPLICANT_PHONE]` and `[APPLICANT_EMAIL]` tokens. The English letter with those tokens is what gets translated. The citizen's typed details, and the masked spoken values, replace the tokens only after the last AI call. The golden tests spy on every prompt and prove that no name, address, PIN, phone, email, spoken phone number or Aadhaar number ever reaches the model.

### D-053 · Splitting an RTI by subject
The `Extraction` schema gains an optional `subjects` list (title + items). When an RTI has two or more subjects, `/api/draft/` returns one draft per subject. Each draft is written from that subject's title and items only, never the shared summary, so subjects can't bleed into each other. The response is therefore always a `drafts` list, not the single object section 8 sketches.

### D-054 · Turns, follow-ups and states
- **Extraction input:** every turn is analysed together with the earlier ones (`Turn 1: …`), so a follow-up answer is understood in context.
- **Follow-ups:** a field is asked about at most once, and at most 4 times in all; then the session moves to `CONFIRMING`.
- **Drafting:** allowed from `CLARIFYING` too, because the citizen may skip questions. After drafting the session is `DRAFTED`, and further turns are refused with a plain message to start a new conversation.
- **Excluded matters:** these end in `CONFIRMING` with `excluded: true` and the alternative channel. Drafting them is refused.

### D-055 · Portal text
- **RTI Online and state RTI portals:** `english_portal` is the "information sought" block (or the appeal grounds), run through `portal_ready()`.
- **Grievance portals:** it is the subject, facts and relief without the 3,000-character rule, which BUILD_PROMPT states only for RTI Online.

Personal details are never in the portal text, because the portals collect them in separate fields.

### D-056 · Blanks the citizen fills in by hand
Facts the conversation doesn't know are left as `____________` lines for the citizen to complete before signing:
- the office address, the place,
- the PIO's reply summary, appeal dates,
- the applicant's details when none were saved.

A warning lists missing personal details. Nothing is invented to fill a gap.

### D-057 · The fake drafts from the facts it is given
`FakeLLM` answers `draft_items` from the bullet lines of the facts block when there are any, and from the scenario otherwise. Fake-mode drafts therefore reflect what the citizen confirmed, including their edits, in the offline demo.

### D-058 · Cases move only through recorded events
`POST /api/cases/{id}/events/` records what happened (`file_rti` on 3 December, `record_reply`, `record_faa_order`…).
- **Stage moves:** `legal.escalation` decides whether a move is allowed; a move off the ladder is a 409.
- **Facts:** the dates live in `Case.facts`, and the deadlines are recomputed from them every time. `filed_on` can no longer be set with `PATCH`, so stored deadlines always match the recorded dates.
- **Starting partway up:** a draft must be filed as the document it is (a draft grievance is filed with `file_grievance`). Climbing the ladder changes `kind` to the new document.
- **Dates:** a date in the future, or before an earlier step of the case, is a 400 with a plain message.
- **Dashboard data:** the case JSON adds `deadline_details`, `next_steps` (with `missed` and `days_left` for today in India) and `allowed_actions`. These are computed on every read and never stored.

### D-059 · The citizen edits items, not the letter
The Review screen edits the numbered items, subject and relief. `/api/draft/` accepts them as `edits` and re-renders the fixed template.
- **Privacy:** the edits are masked with the session's vault before translation, so a phone number typed into an item never reaches the model.
- **Why not free text:** the legal frame (section references, fee statement, signature block) stays in tested templates.

### D-060 · The journey lives in `sessionStorage`
Language, consent version, turns, the latest analysis and the drafts are kept in the tab's `sessionStorage`, so a reload or a dropped tab doesn't lose the conversation.
- **Personal data on the phone:** the finished drafts contain the citizen's typed details. They stay on the citizen's own device, disappear when the tab closes, and are cleared on sign-out and on "Delete all my data". The typed details themselves are never stored in the browser; only the id of the server record is.

### D-061 · Consent signs in a guest when needed
The consent screen works signed out. "I agree" signs the visitor in as a guest (Firebase anonymous auth), then records the notice version and language. A link offers a full sign-in for people who want to keep their cases.

### D-062 · Interface translations are machine-made and flagged
The ten Indian-language interface files were written by the LLM building the project, in one pass, and carry `"_meta": {"needs_review": true}`. A unit test enforces that every file has exactly the English keys and placeholders.
- **Loading:** English is bundled; the other languages load on demand.
- **Other languages:** languages beyond the eleven keep English screens but still converse and get letters in their own language.
- **Before release:** a native speaker should review each file and flip its flag.

### D-063 · Fonts are cached on first use, not precached
All nine Noto scripts plus Latin are bundled via `@fontsource` with `unicode-range`, so a phone downloads only the scripts on screen. The service worker precaches the app shell only (about 600 KB). Font files are cached `CacheFirst` the first time they are used: precaching every subset would cost about 1.8 MB on first install. The API is never cached.

### D-064 · Offline recordings wait on the phone
A recording made offline, or whose upload fails for lack of network, is kept in IndexedDB on the device. It is sent, oldest first, when the `online` event fires, then deleted from the phone as soon as it has been transcribed. The server still never stores audio.

### D-065 · "Delete all my data" arrived early
The consent notice promises deletion "at any time from My cases", so the button (wired to `DELETE /api/me/`, then sign-out) ships in Phase 6 rather than Phase 10. Phase 10 still adds its tests and the privacy page.

### D-066 · PWA checks without Lighthouse's PWA category
Lighthouse 12 removed the PWA category. Installability is checked directly in Playwright against the production build:
- the manifest fields;
- 192/512 px and maskable PNG icons;
- a controlling service worker;
- the app opening with the network switched off.

Lighthouse CI still gates accessibility (≥ 0.95) and performance (≥ 0.80, mobile).

### D-067 · The sample-case button is demo-only
"Add a sample case" shows only with the offline demo sign-in (`AUTH_MODE=fake`). Real users start from "New problem".

### D-068 · Photos of replies are read first, then masked like text
A photo or screenshot goes to a vision model (Gemini, prompt `read_document.v1`) only to copy its text. That is the one step that sees the image, and the image is never stored. The text read from it is masked like any other before the verdict model sees it.
- **What the screen says:** cover your name, address and phone number before taking the photo, or paste the text instead.
- **Caveat:** this is the same free-tier caveat as for voice (PRIVACY principle 4).

### D-069 · The citizen's own details are masked by value
Government replies quote the citizen's name and address, which patterns can't find. Before a reply check, and before translating an escalation draft, `mask_known` hides these values from the saved personal record:
- the full name and each name word of 4 or more letters;
- the address and each part of it of 6 or more characters.

**Trade-off:** over-masking (a surname matching an officer's) is accepted as the safe side. General name masking with IndicNER is Phase 9.

### D-070 · The AI labels; the rules decide
- **Closure replies:** the model returns a `ClosureVerdict`. Its `recommended_next_step` is shown only as `ai_suggestion`. The next step comes from `legal.closure`: verdict × stage × CPGRAMS appeal window (unknown, open or passed), and all 54 combinations are tested.
- **PIO replies:**
  - The model only reports whether the reply refuses, gives reasons, names the appellate authority, and which items it answers.
  - `legal.rti_reply` adds checks on the reply's own words: Section 8 without an 8(1)(a)–(j) clause, and no appellate particulars.
  - It adds the dates too: a late reply, or no reply by the due date.
  - Each problem becomes a ground of appeal citing Sections 7(1), 7(2), 7(6), 7(8)(i), 7(8)(iii) or 8(1). **The owner should confirm these citations, as for D-033.**

### D-071 · Endpoint shapes for replies and next drafts
- **The checks:** `POST /api/check-closure/` and `POST /api/check-rti-reply/` take `case_id`, `text` or an `image` (multipart, at most 2 MB, type sniffed from the bytes), and an optional `on` date. They append a `closure_checked` or `reply_checked` event but never move the stage: filings and replies are recorded by the citizen.
- **Next drafts:** `POST /api/cases/{id}/next-draft/` writes one of `cpgrams_appeal`, `rti_on_grievance`, `first_appeal` or `second_appeal`, each allowed only at the stages where it fits.

### D-072 · Cases keep their points
A saved case stores the numbered points of its document (`points`), so a reply can be checked against what was actually asked. Old cases without points are checked against the reply alone.

### D-073 · Escalation drafts are templates plus fixed grounds
- **Dates and numbers:** the next-rung letters are filled from the case's own dates and registration numbers.
- **The RTI on a grievance:** it asks for the certified copies of the file notings, correspondence and action taken report the specification names. It also asks for the dates the grievance moved and the designations of the officers who dealt with it: records, not opinions.
- **Grounds and relief:** these are fixed sentences (from the reply check, or a deemed refusal / no FAA order by default), with a standard relief. The second appeal goes to the CIC or the State Information Commission according to the government level.

### D-074 · The demo GIF comes from the end-to-end test
`make demo-gif` runs the escalation Playwright test with `CAPTURE_GIF=1` and stitches its frames with `gifenc` (pure JavaScript, no ffmpeg). The demo therefore always shows the real, tested flow.

### D-075 · Reminder bands, with catch-up
**Bands:** each deadline is reminded in four bands: 7, 3 and 1 days before, and on the day. A reminder belongs to the first day of its band, so a daily run sends exactly on those days.

**Missed runs:** if a run is missed (Render down, Actions late), the next run sends that band with the true number of days left instead of skipping it.

**Ids:** a reminder's id is `key:due-date:band`. If a deadline moves (a transfer, a late reply), the new date is reminded afresh.

**Which deadlines:** only the deadlines that matter at the case's stage (`legal.reminders.RELEVANT`):
- the PIO's reply until it arrives;
- the first appeal until it is filed;
- the FAA's decision until the order comes;
- then the second appeal.

The office's own deadlines are reminded too, worded "the office must act by this date".

### D-076 · Reminders go only to the email the citizen typed
Reminders go to the optional email in "Your details", never to the sign-in address, which is not stored. With no email, nothing is sent and the dashboard still shows every countdown. The form says so next to the field. To stop reminders, the citizen deletes the case or all their data.

### D-077 · "Sent" is recorded on the case, after the mail server accepts it
The ids of sent reminders live on the case document (`reminders_sent`). Each id is added only after `send_mail` succeeds, so a failed send is retried on the next run, and a second run on the same day sends nothing.

The job scans every case with one collection-group query (no index needed). That is fine at free-tier scale; at larger scale add a `next_reminder_on` field and query it.

### D-078 · Reminder emails in 11 languages
The wording is in `notifications/messages.json`:
- **Deadline names:** copied from the app's locale files, so email and app agree.
- **Indian languages:** machine-made and flagged `needs_review`.
- **Other languages:** fall back to English.
- **Dates:** `dd-mm-yyyy`, as on Indian government documents, which reads the same in every script.
- **Subjects:** collapsed to one line, so a case title can never inject a mail header.

### D-079 · No web push yet
Firebase Cloud Messaging web push is optional in BUILD_PROMPT. It would need VAPID keys, a push handler in the service worker and a permission prompt. Email plus the dashboard countdowns cover the need on a phone, so push is left for later.

### D-080 · Securing the cron endpoint
- **The endpoint:** `POST /api/cron/reminders/` compares `X-Cron-Secret` with `CRON_SECRET` in constant time and refuses every call (403) when no secret is configured.
- **The workflow:** `reminders.yml` runs at 03:30 UTC (09:00 IST). It skips with a notice until the `API_URL` and `CRON_SECRET` repository secrets exist, and retries for up to five minutes so a sleeping Render instance can wake. Its log shows counts only.

### D-081 · Privacy mode is two switches, and both fail closed
- **`SPEECH_PROVIDER=local`:** recordings go only to the self-hosted IndicConformer. The English comes from the self-hosted IndicTrans2. There is no cloud fallback, so a down service means "please type instead", not a silent upload to Gemini.
- **`NER_PROVIDER=local`:** IndicNER finds people's names in what the citizen says or types, in their review edits, and in government replies. They are masked like the citizen's own details: the full name, and each word of 4 or more letters. If the service is down, the request fails (503) rather than sending names unmasked.

Translation of letters still uses the configured LLM, with everything masked. Moving it to IndicTrans2 is a small follow-up.

### D-082 · The model service is tested without its weights
- **Weights:** about 3 GB, and IndicTrans2 is gated behind the owner's Hugging Face account. CI cannot download them.
- **Engines:** the service hides the models behind three small engine interfaces. Unit tests use deterministic fakes (100% coverage of the service layer), and the backend's clients are contract-tested against a mocked service (respx).
- **The image:** CI builds the Dockerfile's `test` stage, which installs the service and runs lint, mypy and tests inside the image.
- **The real models:** they load only in `app/models.py`, which is exercised by the manual `pytest -m slow` latency test.

### D-083 · Model libraries pinned to the transformers 4.x line
`requirements-models.txt` pins torch 2.9.1, transformers 4.57.3 and IndicTransToolkit 1.1.1. Newer releases exist, but AI4Bharat's remote model code (`trust_remote_code`) was written for transformers 4.x. Upgrade them together, and only after re-running the slow test.

### D-084 · The model service has its own key and listens only behind HTTPS
`LOCAL_MODELS_KEY` (header `X-Local-Models-Key`, constant-time compare) guards every model call; `/health` stays open for container health checks. The deployment notes bind the container to localhost behind Caddy (automatic HTTPS) and open only ports 80 and 443 on the Oracle VM.

### D-085 · Model-image advisories: reviewed, listed, pinned at the source
pip-audit reports advisories for `torch` 2.9.1 and `transformers` 4.57.3 in `localmodels/requirements-models.txt`. Fixes need torch ≥ 2.10 and transformers ≥ 5.10, which the AI4Bharat remote code is not known to support (D-083).

**Why they don't apply here:** each advisory needs an attacker-controlled checkpoint, `config.json` or model repository, or code the service never runs (`Trainer`, `save_pretrained`, `torch.jit`, custom generate).
- The image loads three fixed AI4Bharat repositories, downloaded at build time.
- At runtime it is offline (`TRANSFORMERS_OFFLINE=1`) and runs as a non-root user.
- It only receives audio samples and text.

**Pinned at the source:** the remaining trust boundary is the model repositories themselves, because `trust_remote_code` runs their code. `scripts/download_models.py` therefore pins each repository to an exact commit. All four are gated, which corrects D-082 (not only IndicTrans2).

**In CI:** the reviewed advisory ids are listed in the security job, so any new advisory still fails the build. Revisit when upgrading the model stack.

### D-086 · `tar` in the Firebase tooling: dev-only, waits for firebase-tools
npm audit reports a high advisory for `tar` 7.x, pulled in by `firebase-tools`, the emulator CLI used in tests. The fix is `tar` 8, under two weeks old, and even the latest firebase-tools still requires `tar` ^7.5.21.

**Why it is low risk:** tar only unpacks the emulator archives firebase-tools downloads from Google over HTTPS. It never sees user input and is not part of the deployed app.

**In CI:** the security job fails on critical advisories in `firebase/` and on high ones everywhere else. Revisit when firebase-tools moves to tar 8.

### D-087 · `@grpc/grpc-js` overridden to 1.14.7
`firebase@13.4.0` pins `@grpc/grpc-js` 1.9.x, which has high advisories. The fix ships in `firebase@13.5.0`, published the day before this phase, which is too new to adopt (the two-week rule).

**The fix:** both npm packages override `@grpc/grpc-js` to 1.14.7: patched, over a month old, and the version the newer Firestore SDK and firebase-tools already use.

**Impact:**
- **The web app:** grpc is Node-only, and the web app bundles only Firebase Auth, so nothing changes there.
- **Node:** the Firestore rules tests run Firestore from Node, and they pass with the override.

### D-088 · Rate limits: per IP, per user, and for AI calls
DRF throttles key on the client IP (every request), the Firebase uid (signed-in requests) and the uid again for AI calls (`AiThrottle`, 20/min by default). AI calls also count against the daily AI quota.
- **Live rates:** rates are read on every request from `THROTTLE_*_RATE`, not frozen at import.
- **Proxies:** `NUM_PROXIES` (1 on Render) decides which `X-Forwarded-For` hop is the client, so it can't be spoofed.
- **Health:** `/api/health/` stays unthrottled for Render's health checks and the cold-start screen.
- **Counters:** these live in the local-memory cache, which is right for the single free-tier process. Use Redis if the service scales out.

### D-089 · Size limits, checked before reading
A middleware refuses bodies whose declared length is over the limit, with a JSON 413, before Django reads them:
- JSON and forms: 1 MB (`DATA_UPLOAD_MAX_MEMORY_SIZE`);
- multipart uploads: 2.4 MB (`MAX_REQUEST_BYTES`).

The views still check the real recording (60 s, WAV) and photo (2 MB, JPEG/PNG/WebP by magic bytes).

### D-090 · Headers and CSP
- **API:** every `/api/` response gets `Cache-Control: no-store` (it can carry personal data), `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, a restrictive `Permissions-Policy`, nosniff, `X-Frame-Options: DENY` and COOP. HSTS (1 year, preload) and HTTPS redirects are on in production.
- **Web app (Firebase Hosting):**
  - **CSP:** `script-src 'self' https://apis.google.com` (Google sign-in) with no inline scripts (an e2e test checks the built `index.html`), and `frame-ancestors 'none'`.
  - **COOP:** `same-origin-allow-popups`, which popup sign-in needs.
  - **Cache:** the app shell and service worker are never cached stale.
  - **Inline styles:** `style-src` allows `'unsafe-inline'` only because React sets a few `style` attributes (the level meter). Scripts never run inline.
- **Phase 12:** the API host in `connect-src` is the intended Render host; check it when the deployment URL is known.

### D-091 · Storage limitation: conversations expire after 30 days
The daily job (`/api/cron/reminders/`) now also deletes every conversation, and its vault, unused for `SESSION_RETENTION_DAYS` (30). Saved cases and typed details stay until the citizen deletes them. `delete_user` still erases everything at once.

### D-092 · A log filter as the safety net
`core.logfilter.RedactPersonalData` runs on the console handler, so it covers every logger, including third-party ones. It rewrites any line containing a phone number, email, Aadhaar, PAN, account number or PIN code with placeholders. It never drops a line. The code itself already logs metadata only.

### D-093 · Evaluation datasets: five languages, one source of truth
- **Languages:** English plus Hindi, Bengali, Marathi (Indo-Aryan) and Tamil (Dravidian): 60 scenarios × 5 = 300 text items. Another app language is one more `text/<code>.jsonl`.
- **One source of truth:** each expected extraction is written once, in `text/scenarios.jsonl`; the language files hold only transcripts. The loader joins them into the documented record shape (`id, language, audio_path?, reference_transcript, reference_english, expected_extraction`).
- **Only defensible answers:**
  - every central scenario is something the Union government really handles (a Kendriya Vidyalaya, not a village school; CGHS, not a state hospital) and names one of the 69 listed authorities;
  - state matters name a state by its canonical name and no central authority;
  - excluded matters (court, religious, service) are not scored on level or authority.
- **Reviewed flags:** the scenarios and translations were generated for this build, so none is marked `reviewed` until the owner checks it. Every report says how much is reviewed.

### D-094 · How the metrics are defined
- **Extraction:** field-level precision, recall and F1, scored like slot filling.
  - A wrong value is both a false positive and a false negative.
  - A field left out of an item's expectation is not scored.
  - `government_level: "unknown"` counts as empty.
- **Failures count as misses:** a failed call scores as an empty prediction, a missed authority and a missed verdict, and is listed under "Errors". Provider trouble lowers the numbers instead of hiding.
- **Routing:**
  - **Top-1/top-3:** the ranked authorities, over items that expect a central authority.
  - **Route accuracy:** whether the deterministic router picks the same channel and portal for the predicted facts as for the expected ones.
  - **Unverified states:** states without a verified portal all fall back to CPGRAMS, so naming the wrong one of them shows in the `state` field score, not in route accuracy.
- **WER/CER:** `jiwer`, corpus-level, after normalising by Unicode category: NFC, case-folded, punctuation and symbols removed, native digits as ASCII, joiners dropped. It is never a `\w` regex, because Indic vowel signs are combining marks that `\w` does not match.
- **chrF++:** `sacrebleu` `CHRF(word_order=2)`, corpus-level, in both directions: into English (the speech fallback's `to_english`) and from English (the `translate` prompt that words follow-up questions and letters).
- **Latency:** percentiles interpolate linearly (NumPy's default). "First draft" times `analyze` plus `draft`:
  - typed for text items;
  - from the clip for audio, transcription included. This is the quality bar's end-of-speech-to-first-draft target (p95 under 10 s).

### D-095 · The harness runs the app's own code, in its own settings
- **Same code as the app:** `backend/evaluation/` calls what the views call (`redact`, `mask_people`, `extract`, `check_closure`, `transcribe`, `analyze`, `draft`), so the numbers describe the app, not a copy of it. Text items take the typed path: the citizen's own words go to `extract`.
- **`core.settings_eval`:** in-memory data (a run can never write to Firestore), no per-citizen daily quota, and `AI_MODE` from `--mode`. Keys and model IDs still come from `.env`.
- **Free tiers:** a full live run is about 800 model calls; `--languages`, `--limit` and `--pause` sample it.
- **Report files:** `eval/reports/<date>.md` for live runs and `<date>-fake.md` for fake ones, each with a JSON file of every prediction.

### D-096 · The first committed report is a labelled plumbing check
No API keys are available in this build, so the first report (`eval/reports/2026-12-10-fake.md`) is a fake-mode run.
- **The label:** its banner, its headline title and the README section all say it measures the harness, not Gemini or Groq.
- **Why the numbers mean nothing:** the scripted fake picks canned answers by English keywords, so most non-English items get the default answer.
- **Real numbers:** they replace these after the owner's first `make eval EVAL_MODE=live`.

### D-097 · Evaluation recordings never enter git
Voices are personal data.
- **In git:** `eval/datasets/audio/manifest.jsonl` (ids, scenarios, file names, conditions).
- **Ignored:** `eval/datasets/audio/clips/`.
- **Checklist:** `eval/RECORDING_CHECKLIST.md` asks for consent from anyone else recorded, and for the sentence only, with no names or numbers.
- **The set:** 100 clips, 20 scenarios × 5 languages, recorded in a quiet room, with a fan or TV on, and outdoors.

### D-098 · A malformed WAV now gets a 400, not a 500
The speech tests showed a gap: Python's `wave` module raises a bare `RuntimeError` on a WAV whose chunk size points past the end of the file. `validate_wav` caught only `wave.Error` and `EOFError`, so a crafted upload to `/api/transcribe/` returned a 500 instead of the friendly 400. It now catches `RuntimeError` too, and `tests/ai/test_audio.py` covers the case.

### D-099 · Evaluation dependencies follow the two-week rule
`sacrebleu` and `jiwer` pull in `regex`, `lxml` and `rapidfuzz`, and the newest release of each was only 2 to 11 days old. `requirements-dev.in` pins each to its newest release that is at least two weeks old: `regex` 2026.11.24, `lxml` 6.1.3 and `rapidfuzz` 3.14.6. pip-audit finds no known vulnerabilities in them. They are only needed by the evaluation harness, so they stay out of the production requirements.

### D-100 · Render: one process, Singapore, deployed only after CI passes
`render.yaml` describes the API on Render's free plan.
- **Region:** Singapore, the closest free region to India.
- **gunicorn:** one worker with eight threads. AI calls mostly wait on the network, and the rate-limit counters live in process memory (D-088), so one process keeps them exact. The 120 s timeout covers a draft's chain of AI calls.
- **Deploys:** `autoDeployTrigger: checksPass`, so a commit to `main` deploys only after CI passes.
- **Settings:** `PYTHON_VERSION` is pinned to the version tested locally. Secrets are `sync: false`, typed once into the dashboard. Render generates `DJANGO_SECRET_KEY` and `CRON_SECRET`.
- **Hosts:** `ALLOWED_HOSTS` keeps its `localhost` defaults and gains Render's `RENDER_EXTERNAL_HOSTNAME` automatically, so health checks and the public URL both work without hand-typed hosts. A `*` wildcard stops the deploy when `DEBUG` is off.

### D-101 · HTTPS-only cookies, although the API sets none
The API authenticates with bearer tokens and sets no cookies. `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` are still on in production, so any cookie added later can never travel over plain HTTP.

### D-102 · The production smoke test checks the guard rails, not just the health page
`scripts/smoke_prod.py` (`make smoke-prod`) checks:
- **Health:** the API is up, in live mode.
- **Headers:** `no-store`, `nosniff`, `default-src 'none'` and HSTS.
- **CORS:** the app's origin is allowed and a foreign one is refused.
- **Sign-in:** a missing token is refused, and so is the demo-only `test:` token. That proves `AUTH_MODE=fake` never reached production.
- **The web app:** it serves its CSP and manifest.

**The live check** (`--live`) signs up a throwaway anonymous Firebase user with the public web key, makes one real extraction, then deletes that user's data and the account. No personal test account or password is needed. `--fake-flow` runs the whole journey (consent, analyze, draft, case, delete) against a demo server instead. The tests run both against the real API in-process.

### D-103 · `make deploy` ships the web app and rules; the API deploys itself
- **The API:** Render redeploys it from `main` once CI passes (D-100).
- **`make deploy`:** builds the PWA with the owner's `frontend/.env.production.local` and runs `firebase deploy` for Hosting, the Firestore rules and the indexes. `FIREBASE_PROJECT` is required, so a deploy can never go to the wrong project by accident.
- **`.firebaserc`:** holds an obvious placeholder (`your-firebase-project-id`) rather than a guessed project ID.

### D-104 · `v1.0.0` waits for the live checks
Phase 12's definition of done includes three live checks:
- the public URL works on a phone;
- the production smoke test passes;
- the reminder workflow reaches production.

All three need the owner's accounts and keys. The code is complete and tagged `phase-12-done`. `v1.0.0` is tagged only after those checks pass ([docs/DEPLOY.md](DEPLOY.md), step 6), so the tag never claims more than was verified.

### D-105 · A first choice per AI task, chosen by free quota and fit
The owner asked for the best free resource for each task instead of one provider for everything. Research on 2026-12-11 found:
- **Gemini's free tier was cut sharply:** reports from October and November 2026 put Flash at about 20 requests a day per project. One complaint needs 5 to 8 AI calls, so Gemini alone would serve only a handful of people a day.
- **Groq's free tier is far larger:** about 2,000 Whisper requests a day, and around 1,000 a day for its open models.
- **No other free LLM tier is dependable now:** Mistral and Cerebras dropped their free tiers, and OpenRouter's free models allow 50 requests a day.

Each task now has its own setting, and the providers that have keys follow as backups, in order of free quota:

| Task | Setting | Default |
|---|---|---|
| Understanding and wording | `LLM_PROVIDER` | `groq` |
| Speech to text | `SPEECH_PROVIDER` | `groq` (`local` still means only the self-hosted model) |
| Translation | `TRANSLATION_PROVIDER` | `llm` (`local` IndicTrans2 or `bhashini` run first when chosen) |
| Server voice | `TTS_PROVIDER` | `gemini` |

- **Reading aloud:** the app now uses the phone's own voice first whenever the phone has one for the language. It is free, offline and unlimited; the server voice is the fallback.
- **Translation safety:** a dedicated translator's answer is used only if every placeholder (`[APPLICANT_NAME]`, `[PHONE_0]`, …) survives. Otherwise the LLM translates.
- **The privacy notice changed:** Groq now comes first, so the in-app notice names Groq and Google Gemini (and Bhashini when switched on). It also says that WhatsApp, SMS or email sending goes through that service from the phone. `CURRENT_NOTICE_VERSION` is now `2026-12-v2`, so everyone is asked again.
- **To revisit:** recheck the quotas in each console before launch, and compare providers with `make eval`.

### D-106 · Bhashini is optional, because its free APIs are for proofs of concept
Bhashini, the Government of India's language platform, offers speech, translation and voice in the 22 scheduled languages. Its own documentation says the free APIs are "for the purposes of PoC only" and that production use needs its paid plan.
- **What exists:** `ai/bhashini.py` implements the documented two-step pipeline (the config call, then the compute call, with the config cached for an hour).
- **When it runs:** only when `BHASHINI_USER_ID`, `BHASHINI_API_KEY` and `BHASHINI_PIPELINE_ID` are set. It is never the default.

### D-107 · Local complaints: one tap to send, and the citizen still sends
The owner wants "no water since morning" to be handled end to end. On 2026-12-11 the owner chose **one tap to send** over the app sending emails itself.
- **The finder** (`legal/local.py`, plain rules, no AI):
  - **The service:** it spots a water problem from keywords in all 11 app languages.
  - **The office:** it looks first at the PIN code, then at the town named in the conversation or the address, then at the state's rural water helpline. Central matters and RTI requests are never treated as local.
- **The letter:** a short `local_complaint` letter addressed to the office, with no "Ministry" line. The CPGRAMS portal link is hidden for these complaints.
- **The hand-off:** the output screen opens the office's helpline, WhatsApp, SMS or email with the complaint filled in, and the citizen presses send. "I've sent it" saves the case for tracking.
- **What is not built:** logging into portals as the citizen. It would need their password and OTP and solving CAPTCHAs, and it breaks the portals' terms.
- **The directory** (`legal/data/local_offices.json`):
  - **Contents:** Delhi, Mumbai, Bengaluru, Chennai and Lucknow, plus village water in Bihar and Uttar Pradesh.
  - **Trust:** every number names its sources and stays `verified: false` until the owner checks it, and the app says so.
  - **Omissions:** cities whose sources disagreed, such as Hyderabad, are left out on purpose. Areas not yet listed still get the letter and a "share" button, with a note to send it to the municipal office or gram panchayat.

### D-108 · More cities, statewide services, and how conflicting sources are handled
The directory grew on 2026-12-11. It now covers:
- **Cities (13):** Delhi, Mumbai, Bengaluru, Chennai, Hyderabad, Kolkata, Pune, Ahmedabad, Surat, Nagpur, Chandigarh, Lucknow and Patna.
- **Statewide services (3):** Kerala Water Authority, Rajasthan (PHED through the Rajasthan Sampark helpline 181) and Madhya Pradesh (the urban bodies' line and the CM Helpline 181).
- **Village water (2):** Bihar and Uttar Pradesh.

**Rules for what goes in:**
- **Conflicting sources:** only the number the office's own website gives, or that several sources agree on. For example:
  - **Kolkata:** the official page and other sites give different toll-free numbers, so only the control room on KMC's own pages is used.
  - **Rajasthan:** the water department's toll-free numbers conflict, so only 181, which its official FAQ names, is used.
  - **Hyderabad:** it is back in, because several sources now agree on 155313 as the complaint line.
- **Single sources:** channels found on only one third-party site are left out, such as a WhatsApp number for Kolkata or Patna.
- **PIN ranges:** given only where city limits are clear:
  - Pune and Kolkata match by town name only, because Pimpri-Chinchwad and Bidhannagar share their PIN codes;
  - Kerala's range skips Lakshadweep (6825xx);
  - Mumbai stops before Thane.
- **A new area type, `state`,** for statewide water services. The order is: a city by PIN code, then a statewide service by PIN code, then a city by name, then a statewide service by name, then the state, and finally the state's village water line.

### D-109 · "Use my current location": the phone, then OpenStreetMap, never CallAssist's server
The owner wants the app to find where the citizen is without typing. Both the problem screen and the details form now have a **📍 Use my current location** button.
- **How it works:** the phone gives its position only after the citizen taps the button and allows it. The phone then asks OpenStreetMap's Nominatim for the address there. The problem screen adds "My location: Panamaram, Wayanad, Kerala" to the citizen's words, and the details form fills in the address and PIN code. The server then finds the office from the PIN code or town as before.
- **Privacy by design:**
  - the coordinates are rounded to about 11 metres;
  - they go straight from the phone to Nominatim, never to CallAssist's server, and are not stored;
  - the button explains this before it is used, which works as a just-in-time notice;
  - `docs/PRIVACY.md` lists OpenStreetMap as a processor;
  - the web app's CSP allows `https://nominatim.openstreetmap.org` in `connect-src`.
- **Nominatim's usage policy:** one lookup per tap is light use. The browser sends the app's origin as the Referer, and the app shows "© OpenStreetMap contributors" next to the result.
- **The bug fixed alongside:** the statewide office type added in D-108 was missing from the app's response schema. So for a Kerala PIN code the app rejected a correct letter and said "We could not make your letter". The schema now accepts all three area types, with a test for each.

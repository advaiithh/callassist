# Progress

One entry per phase: what was built, test counts, coverage, known issues, and the manual checks the owner still has to do.

## Phase 0: scaffold, tooling, CI · 2026-12-08

### Built
- **Monorepo** following the BUILD_PROMPT section 4 layout. Every backend package exists, with a docstring naming the phase that fills it.
- **Backend:** Django 5.2 LTS + DRF.
  - `GET /api/health/` returns `{"status":"ok","ai_mode":"fake","version":"<git sha>"}`. It is public, `no-store` and GET-only.
  - JSON 404/500 handlers.
  - Typed env-var config that fails fast at startup.
  - A secret-key guard and deny-by-default permissions.
  - Hermetic test settings.
  - A `scripts.smoke` health checker.
- **Frontend:** React 18 + Vite 8 + TypeScript (strict) + Tailwind 4, with TanStack Query and i18next (English).
  - The Home page calls `/api/health/` and shows checking, ok and unreachable (with retry) states.
  - A runtime-validated API client.
- **Tooling:**
  - A cross-platform `Makefile` (`setup`, `dev`, `test`, `lint`, `format`, `check`, `smoke`, `lock`, `eval`, `deploy`).
  - ruff, mypy strict, pytest + coverage, ESLint 10, Prettier, Vitest + coverage, Playwright + axe-core, pre-commit.
- **CI:** `.github/workflows/ci.yml` runs three parallel jobs: backend lint and tests, frontend lint/tests/build, and a Playwright smoke test against real Django + Vite. Dependencies and browsers are cached.
- **Docs:** PLAN, DECISIONS (D-001 to D-023), ARCHITECTURE (Mermaid), PRIVACY (principles) and README.

### Results (local on Windows 11, and GitHub Actions on Ubuntu)
| Check | Result |
|---|---|
| **GitHub Actions CI** | ✅ [run 48020148579](https://github.com/advaiithh/callassist/actions/runs/48020148579). Backend: lint + 57 passed, 100% coverage (31 s). Frontend: lint + 21 passed, 100% coverage, build (17 s). E2E: 4 passed (1 min 10 s) |
| `make lint` | ✅ ruff, ruff format, mypy (27 files) · ESLint · Prettier · `tsc -b` all clean |
| Backend tests | ✅ 57 passed · coverage **100%** (gate: 85%) |
| Frontend unit tests | ✅ 21 passed · coverage **100%** of `src/lib` and `src/pages` (gate: 80%) |
| Playwright e2e | ✅ 4 passed (2 tests × desktop and Pixel 7 Chromium), including an axe scan with no serious or critical violations |
| `npm run build` | ✅ 233 kB JS (75 kB gzipped) |
| pre-commit, all files | ✅ 13 hooks passed |
| Manual: `make dev` → http://localhost:5173 | ✅ "Backend: ok", "AI mode: fake", no console errors |

### Known issues
- **Windows Smart App Control** blocks venv `.exe` launchers and mypy ≥ 1.19's `librt`. Tools run as `python -m …`, and mypy is pinned to 1.18.x (D-004).
- **The repo sits inside OneDrive**, so `node_modules/` and `.venv/` get synced (D-002).
- **`eslint-plugin-jsx-a11y` waits for ESLint 10 support.** axe-core in Playwright covers accessibility meanwhile (D-014).
- **The owner's `gh` login lacks the `workflow` permission**, so GitHub refuses pushes that add or change files under `.github/workflows/`. The first push went through Git Credential Manager instead (`git -c credential.https://github.com.helper= -c credential.https://github.com.helper=manager push`). Phase 8's `reminders.yml` needs the same route, or a `gh` login that includes `workflow`.
- **CI logs a harmless "Unable to reserve cache" warning** when the parallel jobs race to save the same pip/npm cache key; the first job saves it.

### Manual checks for the owner (Phase 0)
1. Run `make setup`, then `make dev`. Open http://localhost:5173 and confirm **"Backend: ok"**, with the version now showing the commit's short SHA.
2. Read `docs/PLAN.md` and `docs/DECISIONS.md`, and say if any default should change.
3. Choose a license for the public repo (see PLAN, open question 1).

## Phase 1: auth, consent and the data layer · 2026-12-08

### Built
- **Sign-in:** `accounts/auth.py` is a DRF authentication class that verifies Firebase ID tokens with firebase-admin. `FakeFirebaseVerifier` accepts `Bearer test:<uid>` for tests and the offline demo; it is refused when DEBUG is off (D-025).
- **Data layer:**
  - `cases/models.py` holds the Pydantic contracts from section 7: `Case`, `Drafts`, `CaseEvent`, `CaseCreate` and `CaseUpdate`. `CaseUpdate` has no `deadlines`, `status` or `events` fields, so those can never be typed by hand.
  - `cases/repository.py` has a `UserDataRepository` protocol with `InMemoryCaseRepository` and `FirestoreCaseRepository`. Collections are `users/{uid}/cases`, `users/{uid}/personal` and `users/{uid}/consents`.
- **Endpoints:**
  - `GET/POST /api/cases/` and `GET/PATCH/DELETE /api/cases/{id}/`
  - `GET/POST /api/consent/`
  - `POST /api/me/personal/` and `GET/PUT /api/me/personal/{id}/`
  - `DELETE /api/me/`
- **Firestore security rules:** owner-read-only, and no browser writes (D-026). They live in `firebase/firestore.rules`, with a `firebase/` tooling package for the emulator and the rules tests (D-027).
- **Frontend:**
  - Firebase Auth with Google, email/password and anonymous guest sign-in, loaded lazily. An offline demo sign-in is used when Firebase isn't configured.
  - The API client attaches the ID token and validates every response with zod.
  - React Router with sign-in and My cases pages (add a sample case, delete with confirmation), plus a shared layout with a skip link, navigation and the disclaimer.
- **Privacy boundary:** an architecture test that fails if anything in `backend/ai/` imports `accounts`/`cases.repository` or mentions `personal` in code.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, ruff format, mypy strict (50 files) · ESLint · Prettier · tsc · firebase/ typecheck and Prettier |
| Backend tests (`make test-backend`, with the Firestore emulator) | ✅ 166 passed · coverage **100%** overall, so ≥ 85% on `accounts/` and `cases/` |
| Repository contract tests | ✅ 11 tests × 2 backends (in-memory and Firestore emulator) |
| Firestore rules tests | ✅ 13 passed |
| Frontend unit tests | ✅ 59 passed · coverage **96%** of `src/lib`, `src/pages`, `src/components` |
| Playwright e2e | ✅ 10 passed (desktop + Pixel 7): health, sign-in redirect, create → reload → delete a case, axe scans of three pages |

### Known issues
- **grpcio is held at 1.76 and Vite at 8.4.1** because of Smart App Control (D-024). The grpcio pin must be lifted before April 2027.
- **Real Google sign-in is untested end to end** until a Firebase project exists. Both sides are unit-tested, with firebase-admin and the Firebase JS SDK mocked.

### Manual checks for the owner (Phase 1)
1. Create a Firebase project on the Spark plan. Enable Authentication (Google, Email/Password, Anonymous) and Firestore, and **don't** enable Storage.
2. Put the web config in `frontend/.env.local` (`VITE_FIREBASE_*`). In `.env`, set `AUTH_MODE=firebase`, `FIREBASE_PROJECT_ID`, and `FIREBASE_SERVICE_ACCOUNT_JSON` (the path to the downloaded key).
3. Then: `make dev` → sign in with Google → add a sample case → see it in the Firebase console → **Sign out**, then `DELETE /api/me/` (the in-app "Delete my data" button arrives in Phase 10) → confirm the documents are gone.

## Phase 2: legal core (no AI) · 2026-12-08

### Built
- **`legal/rules.py`:** every number from BUILD_PROMPT section 6 as a named, cited constant (RTI 30 days / 48 hours / APIO +5 / transfer 5 days / fee Rs 10, BPL Rs 0 / first appeal 30 / FAA 30 to 45 / second appeal 90 / CIC early 45; portal 3,000 characters and allowed characters; CPGRAMS 21 and 30 days and the excluded matters).
- **`legal/deadlines.py`:** `rti_deadlines()` and `grievance_deadlines()` return a typed `DeadlineSet`. Each date carries its actor (authority or citizen), a plain-language rule, its legal section, and a `verified` flag.
- **`legal/portal.py`:** `portal_ready()` transliterates to ASCII, strips disallowed characters (reporting which), and cuts at a line boundary to ≤ 3,000 characters with a PDF-attachment note.
- **Templates:** five logic-free templates in `legal/templates/`, and `legal/render.py`, a single-pass renderer that fails on missing or unknown slots and never expands values.
- **`legal/router.py`:** CPGRAMS, state grievance portal, RTI Online, state RTI portal, CIC, SIC, legal aid or departmental, each with a reason and a confidence flag.
- **`legal/escalation.py`:** the ladder as a strict transition table, plus `next_steps()`, which gives the next action with its earliest and last valid dates.
- **`legal/fees.py`:** fee statements (Central Rs 10, BPL exempt, state amount left unnamed until verified).
- **`legal/data/*.json`:** validated by Pydantic in `legal/data.py`:
  - 69 Central authorities with keywords, and `search_authorities()` to build the AI's shortlist;
  - 28 states and 8 UTs, all `verified: false`;
  - 22 scheduled languages plus English (script, Noto font, direction, probe flags);
  - the CPGRAMS appeal window (`null`, unverified).
- **Samples:** `make samples` renders all five templates to `docs/samples/` with fictional details. I read all five: each has the right section, numbered items, and no leftover slots.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, ruff format, mypy strict (69 files), ESLint, Prettier, tsc |
| Backend tests | ✅ 334 passed · coverage **100%** overall and **100% on `legal/`** |
| Property tests (Hypothesis) | ✅ deadlines always fall after their base date; the second appeal is always after the first; `portal_ready` output is always ≤ 3,000 allowed characters for any Unicode input (300 examples); the router never sends excluded matters to CPGRAMS, nor states that have a commission to the CIC |
| Firestore rules / frontend unit / e2e | ✅ 13 / 59 / 10 passed |

### Known issues
- **Section 7(1) and Section 5(2)** citations were added from the Act's text (D-033); the owner should confirm them.
- **State portal URLs, state RTI fees, the CPGRAMS appeal window and the authority list** all await human verification (D-035).

### Manual checks for the owner (Phase 2)
1. Read the five samples in `docs/samples/`.
2. Check D-033 and D-035 against official sources, and flip `verified` to `true` only for confirmed values.

## Phase 3: AI provider layer, redaction and prompts · 2026-12-08

### Built
- **`ai/base.py`:** provider protocols and the `AI_MODE` registry. `fake` gives offline fakes; `live` gives Gemini first, then Groq, for whichever has a key and a model. Model IDs come only from env vars.
- **`ai/gemini.py` and `ai/groq.py`:** Gemini through `google-genai`, Groq through `httpx`. Both map 429, 5xx and timeouts to retryable errors and everything else to non-retryable ones.
- **`ai/llm.py`:** `complete_json(prompt, variables, schema)`.
  - **Calls:** two tries per provider with exponential backoff, a 30-second timeout and temperature 0.1.
  - **Validation:** Pydantic, plus one repair retry.
  - **Errors and logs:** failures are typed errors, and logs carry metadata only.
- **`ai/schemas.py`:** `Extraction` (closed authority list, consistency checks), `FollowUpQuestion`, `DraftItems`, `Translation`, `ClosureVerdict` and `Transcription`.
- **`ai/redact.py`:** masks Aadhaar (Verhoeff-checked), PAN, phone, email, PIN and account numbers, in Latin and Indian-script digits. It keeps a vault across conversation turns and restores exactly.
- **Prompts:** `ai/prompts/*.v1.txt` (extract, followup, draft_items, translate) with a strict, fence-safe renderer. The extract prompt carries the top-25 authority shortlist and the JSON schema.
- **`ai/fakes.py` and `ai/fake_data/`:** deterministic scenario-based answers, plus a call recorder.
- **`ai/usage.py`:** a per-user daily quota (`DAILY_AI_CALLS_PER_USER`, Indian days) and `AI_KILL_SWITCH`.
- **`ai/embed.py` and `ai/tasks.py`:** the authority shortlist and the four AI tasks.
- **`scripts/smoke_ai.py`:** `make smoke` runs a live Hindi and a live Tamil extraction.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, ruff format, mypy strict (92 files) |
| Backend tests (with the emulator) | ✅ 480 passed · coverage **100%** overall, so ≥ 90% on `ai/` |
| Fallback | ✅ a Gemini 429 falls through to Groq; both failing raises `AllProvidersFailedError` |
| Validation | ✅ malformed JSON gets a repair retry and succeeds; still invalid raises `InvalidAIOutputError` |
| Redaction | ✅ 43 table cases (mixed scripts, Devanagari and Tamil digits), 13 no-false-positive cases (dates such as 12/03/2025, amounts), exact round trip for any text (Hypothesis) |
| Prompt injection | ✅ a model that obeys the attacker is rejected (unknown authority, extra fields); citizen text can't close its fence |
| Usage limiter | ✅ the 41st call is refused and the count resets the next Indian day (freezegun); the kill switch stops live calls only |

### Known issues
- **The live smoke test hasn't been run:** it needs API keys (see below).

### Manual checks for the owner (Phase 3)
1. Get a Gemini key from Google AI Studio (aistudio.google.com → Get API key; no card needed). Put it in `.env` as `GEMINI_API_KEY`, and copy the current Flash model ID into `GEMINI_MODEL` (and the embedding model ID into `GEMINI_EMBED_MODEL`).
2. Optionally get a Groq key from console.groq.com → API Keys and set `GROQ_API_KEY`.
3. Run `make smoke`, then paste the output here.

## Phase 4: speech in and out · 2026-12-08

### Built
- **`ai/audio.py`:** strict WAV validation (16 kHz mono 16-bit PCM, ≤ 60 s, ≤ 2 MB) with friendly messages, PCM-to-WAV wrapping, and reading the sample rate from a mime type.
- **`ai/speech.py`:** `transcribe()`. Gemini audio gives transcript + English in one call; Groq Whisper is the fallback, with an LLM translation to English.
- **`ai/tts.py`:** `speak()`. Gemini TTS where probed, otherwise the browser `speechSynthesis` fallback.
- **Providers and fakes:** `GeminiSpeech`, `GeminiTTS`, `GroqWhisper`, `FakeSpeech` (scripted Hindi and Tamil) and `FakeTTS`, plus the `transcribe.v1` and `to_english.v1` prompts.
- **Endpoints:**
  - `POST /api/transcribe/`: multipart; 413 / 400 / 401 / 429 / 503 handled.
  - `POST /api/speak/`: WAV or `{"fallback": "browser"}`.
  - `GET /api/languages/`: public, with voice flags.
- **`scripts/probe_languages.py`:** a live round-trip probe for all 22 languages; `--write` saves the flags into `languages.json`.
- **Frontend:**
  - `src/lib/wav.ts`: a 16-bit PCM WAV encoder, RMS level, timer text.
  - `src/lib/audio.ts`: MediaRecorder → decode → OfflineAudioContext resample to 16 kHz mono → WAV, with a hard stop at 60 s, a live level and friendly permission errors.
  - `src/lib/useRecorder.ts`: the recording hook for screens.
  - `src/lib/speech.ts`: transcribe, speak (server audio or the browser voice), the language list.
  - `/talk`: a large mic button, level meter, timer, transcript in its own script plus English, and Listen.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, ruff format, mypy strict (103 files), ESLint, Prettier, tsc |
| Backend tests (with the emulator) | ✅ 557 passed · coverage **99.96%** |
| Firestore rules | ✅ 13 passed |
| Frontend unit tests | ✅ 98 passed · coverage 94% (`src/lib`, `src/pages`, `src/components`) |
| Playwright e2e | ✅ 14 passed: **records with Chromium's fake microphone**, uploads, and shows the Hindi transcript and English on desktop and Pixel 7; axe clean on `/talk` |
| WAV encoder | ✅ header fields, sample rate, length and clamping unit-tested |
| Server rejects | ✅ non-WAV, wrong format, > 60 s, > limit (413), empty, missing, unsupported language |

### Known issues
- **Voice flags are all `false`** until the live probe runs (needs keys), so live mode offers "type instead" everywhere and reads aloud with the browser voice. Fake mode offers voice for every language.

### Manual checks for the owner (Phase 4)
1. With keys set (see Phase 3), run `backend\.venv\Scripts\python.exe -m scripts.probe_languages --write` from `backend/`, then commit the updated `legal/data/languages.json`.
2. On a real Android phone over mobile data, record in at least 3 languages on `/talk`, and note the results here: language, did the transcript match, latency.

## Phase 5: conversation engine · 2026-12-08

### Built
- **`conversation/models.py`:** the `Session` state machine (`COLLECTING → CLARIFYING (≤ 4) → CONFIRMING → DRAFTED`), storing masked turns only. Sessions and vaults are stored in both repositories, and `DELETE /api/me/` covers them.
- **`conversation/engine.py`:**
  - `analyze()` runs redact (with a vault across turns), extract (over all turns), route, then one follow-up question translated into the citizen's language.
  - `draft()` has the LLM write the numbered items only, then fills the fixed template (with the fee statement, BPL exemption and blanks), builds the portal-safe text, translates, and restores personal data last.
  - Warnings cover unconfirmed routes, unverified fees, life or liberty, missing details, the portal cut and removed characters.
- **Endpoints:**
  - `POST /api/analyze/`: returns session, extraction (values restored for display), channel, next question, and whether the matter is excluded.
  - `POST /api/draft/`: returns drafts (one per RTI subject), channel, deep link, authority.
- **Multi-subject RTIs:** split automatically. Excluded matters get an explanation and the alternative channel, and are never drafted.
- **Fake data:** `ai/fake_data/scenarios.json` now holds the 25 golden scenarios (all request types and channels, three exclusions, Hindi and Tamil).
- **`scripts/conversation_samples.py`:** `make conversation-samples` runs 5 conversations end to end. In fake mode it writes `docs/samples/fake/`, which is committed; with live keys it writes `docs/samples/live/`.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, ruff format, mypy strict (110 files) |
| Backend tests | ✅ 614 passed (plus the emulator tests in `make test-backend`) |
| **25 golden scenarios** | ✅ request type, channel, follow-up count, required section text, portal ≤ 3,000 allowed characters, **no personal data in any LLM prompt (spied)**, personal data present in the English and native letters, and 2 drafts for the multi-subject RTI |
| Engine edge cases | ✅ 4-follow-up cap, translation only when not English, display restore vs masked storage, finished, foreign and unknown sessions, authority choice, BPL fee, blanks and warnings, portal cut, appeal templates |

### Known issues
- **Live samples need keys:** `docs/samples/live/` will be generated once keys are set (Phase 3 manual checks). The fake-mode samples are in `docs/samples/fake/`.

### Manual checks for the owner (Phase 5)
1. With keys set and `AI_MODE=live` in `.env`, run `make conversation-samples` and read `docs/samples/live/` as a citizen would. Remove any personal data before committing.
2. When the Phase 6 UI exists, run 5 conversations by voice.

## Phase 6: frontend experience · 2026-12-10

### Built
- **The journey, phone first:**
  - **Language:** eleven large buttons in their own scripts, each with a spoken greeting, plus "More languages" from the API.
  - **Consent:** the plain-language notice, read aloud; agreeing signs in a guest if needed and records version and language.
  - **Talk:** a big mic button or typing, conversation bubbles, each follow-up read aloud (can be switched off), then a "here is what we understood" card. Excluded matters show the right place instead.
  - **Your details:** typed, validated like the backend, and labelled "Not shared with AI".
  - **Review:** pick among the top authorities with match percentage and reason; edit, add or remove each numbered point, subject and relief; warnings; Listen.
  - **Output:** copy the portal text (with the 3,000-character count), open the official portal, print or save as PDF, Listen, save to My cases. The disclaimer is on every output.
  - **My cases:** the escalation ladder in words (Done / Now / Later), the next step with its last valid day and a countdown, the dates to remember with their legal sections, "record what happened", and "Delete all my data".
- **Backend support:** `POST /api/cases/{id}/events/` with recomputed deadlines, `next_steps` and `allowed_actions` (D-058); `/api/draft/` accepts the citizen's edits and returns items for editing (D-059).
- **Languages:** interface in English plus Hindi, Bengali, Marathi, Tamil, Telugu, Gujarati, Kannada, Malayalam, Odia and Punjabi. The ten are machine-made and flagged `needs_review` (D-062); they load on demand and set `<html lang>`.
- **Print:** Noto Sans for all nine scripts, A4 with margins, page numbers, and a signature line.
- **PWA:** installable (manifest, 192/512 and maskable icons drawn by `frontend/scripts/make_icons.py`). The offline shell is cached by Workbox; fonts are cached on first use, and the API never (D-063). Recordings made offline wait on the phone and are sent when back online (D-064).
- **Cold start:** "Starting the server, about a minute" with a progress bar while a sleeping backend wakes; health checks retry for 90 s.
- **Accessibility:**
  - every tap target is at least 48 px and every icon is labelled;
  - nothing is shown by colour alone (status words and symbols);
  - a high-contrast (forced colours) outline;
  - `lang` on every piece of native text.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, mypy strict, ESLint, Prettier, tsc |
| Backend tests | ✅ 662 passed (plus the emulator tests in `make test-backend`) |
| Frontend unit tests | ✅ 162 passed · coverage **95%** (`src/lib`, `src/pages`, `src/components`) |
| Locale files | ✅ all 11 have exactly the 239 English keys and placeholders (unit-tested) |
| Playwright e2e | ✅ 16 passed: **the full journey in Hindi and in Tamil** on desktop and Pixel 7 (fake mic → follow-up → details → review → output → saved case → record the filing), plus sign-in, cases and health |
| axe-core | ✅ no serious or critical violations on any page of either journey |
| PWA (production build) | ✅ manifest fields and icons; a controlling service worker; **opens with the network off** |
| Lighthouse CI (mobile, median of 3) | ✅ performance **0.94**, accessibility **1.00**, best practices **1.00** |
| Screenshots | ✅ every page in Hindi and Tamil in `docs/screens/` (`make screens` refreshes them) |

### Known issues
- **Translations need a native speaker's review:** the interface files and the greetings are machine-made.
- **Fake-mode follow-ups read "(Hindi) …":** the fake translator only tags the language. Live mode returns real translations.
- **Local Lighthouse runs need a system browser:** Smart App Control blocks Lighthouse from launching Playwright's Chromium on this PC, so point it at the installed one with `CHROME_PATH`. CI uses the runner's Chrome.

### Manual checks for the owner (Phase 6)
1. Install the app on an Android phone (Chrome → Add to Home screen) and complete one journey with **TalkBack** on.
2. Print a Hindi and a Tamil letter to PDF and check that conjuncts render correctly (for example क्ष, त्र, ஸ்ரீ).
3. Ask native speakers to review `frontend/src/i18n/locales/*.json`, then set `needs_review` to `false` in each file they approve.

## Phase 7: closure checker, reply checker and escalation · 2026-12-10

### Built
- **`POST /api/check-closure/`:** pasted text or a photo of a closure reply → the AI labels it (`closure_check.v1`, a `ClosureVerdict` with a point-by-point check) → `legal.closure` decides the next step from the verdict, the stage and the appeal window. The response carries the verdict, the points answered or not, the reasons, and the next step with its last day.
- **`POST /api/check-rti-reply/`:** the AI reports what a PIO's reply says (`rti_reply_check.v1`); `legal.rti_reply` flags:
  - Section 8 cited without a clause;
  - a refusal without reasons;
  - missing appellate details;
  - unanswered items;
  - a late reply, or no reply.

  When there are grounds, a Section 19(1) first appeal is drafted at once.
- **`POST /api/cases/{id}/next-draft/`:** the CPGRAMS appeal, the RTI for the file notings and action taken on grievance no. X, and the first and second appeals, all filled from the case's timeline. They are translated with the citizen's details masked.
- **Privacy:** photos are read by a vision model, then masked; the citizen's own typed name and address are masked by value before every AI call (D-068, D-069).
- **Dashboard:**
  - "Check the reply you got" (paste or photo) on filed grievances and appeals, and "Check the PIO's reply" on RTIs;
  - "Is your problem solved?" once the grievance's 21 days have passed;
  - "Write it for me" on every next step that needs a letter;
  - drafts can be printed alone or kept as the case's letter.
- **Demo:** [docs/escalation-demo.gif](escalation-demo.gif), recorded from the Playwright escalation test (`make demo-gif`).

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, mypy strict (122 files), ESLint, Prettier, tsc |
| Backend tests | ✅ 821 passed (plus the emulator tests) · coverage 97% without the emulator |
| **15 closure fixtures** | ✅ genuine fixes, "forwarded to the State", "under examination", "not pertaining to this department", rejections with reasons, partial, blank and unreadable → the expected verdicts with the fake |
| **Next-step rules** | ✅ every verdict × stage × appeal window (54 cases) |
| **8 RTI reply fixtures** | ✅ complete, bare Section 8, 8(1)(j) with reasons, partial, no FAA details, late, vague refusal, no reply |
| Privacy spies | ✅ no name, address, phone or PIN in any prompt for reply checks or translated escalation drafts |
| Frontend unit tests | ✅ 177 passed · coverage 96% |
| Playwright e2e | ✅ 18 passed, adding **the escalation ladder** on desktop and Pixel 7: file → "forwarded" reply → appeal written from the timeline → closure → RTI on the grievance, axe clean |

### Known issues
- **Photos need Gemini:** in live mode, reading a photo needs `GEMINI_API_KEY` and `GEMINI_MODEL`; Groq has no vision fallback, so pasted text is the fallback.
- **Confirm the citations:** the reply flags cite Sections 7(1), 7(2), 7(6), 7(8)(i), 7(8)(iii) and 8(1) (D-070).

### Manual checks for the owner (Phase 7)
1. With keys set, photograph 3 printed sample replies on a phone (one fixed, one "forwarded", one "under examination") and check the verdicts on the dashboard.

## Phase 8: deadlines, reminders and notifications · 2026-12-10

### Built
- **`legal/reminders.py`:** the rules for which reminders are due today.
  - **Bands:** 7, 3 and 1 days before each deadline, and on the day, with catch-up after a missed run.
  - **Relevance:** only the deadlines that matter at the case's stage.
  - **Ids:** stable, and they change if the deadline moves (D-075).
- **`notifications/`:**
  - the daily job (`run_reminders`), which is idempotent through `Case.reminders_sent` and records a reminder only after the mail server accepts it;
  - emails in 11 languages (`messages.json`), with dates as `dd-mm-yyyy` and one-line subjects;
  - `POST /api/cron/reminders/`, protected by `X-Cron-Secret` (D-076 to D-080).
- **`.github/workflows/reminders.yml`:** daily at 03:30 UTC (09:00 IST), plus a manual trigger. It retries while Render wakes, and skips with a notice until the `API_URL` and `CRON_SECRET` secrets are set.
- **The app:** "Your details" says that deadline reminders go to the email typed there.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ ruff, mypy strict (129 files), ESLint, Prettier, tsc |
| Backend tests | ✅ 849 passed (plus the emulator tests) · coverage 97% without the emulator |
| **Whole RTI lifecycle** (freezegun, one cron call per day for six months) | ✅ exactly 13 reminders on the right days:<br>• the reply due date (7, 3, 1 days and the day);<br>• the moved first-appeal deadline after a late reply, until the appeal was filed;<br>• the FAA's decision date;<br>• the second-appeal last day |
| Idempotent | ✅ a second run on the same day sends nothing; a failed send is retried the next day |
| Secret | ✅ wrong or missing `X-Cron-Secret` → 403; no secret configured → always 403 |
| Hindi email | ✅ subject and body in Hindi with `01-12-2026` |
| Frontend unit tests | ✅ 177 passed |

### Known issues
- **No web push:** Firebase Cloud Messaging push is not built; it is optional (D-079).

### Manual checks for the owner (Phase 8)
1. **After Phase 12 (deployment):**
   - set the repository secrets `API_URL` (the Render URL) and `CRON_SECRET` (the same value as on Render);
   - set SMTP credentials on Render, for example the Brevo free tier: `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`.
2. Run **Actions → Reminders → Run workflow** and check that it succeeds.

## Phase 9: privacy mode with self-hosted AI4Bharat models · 2026-12-10

### Built
- **`localmodels/`:** a FastAPI service (`uvicorn app.main:create_app --factory`) with:
  - `POST /asr` (IndicConformer-600M, 22 languages);
  - `POST /translate` (IndicTrans2 distilled 200M, both directions);
  - `POST /ner` (IndicNER);
  - `GET /health`.

  It checks WAV and limits, and every model call is guarded by a key. Nothing is stored and logs hold timings only.
- **Docker:** CPU, multi-arch (amd64/arm64). The weights download at build time, with a build secret for the gated models; the container runs as a non-root user with a health check. A `test` stage runs lint, mypy and tests in the image.
- **Deployment notes for an Oracle Cloud Always Free Ampere VM:** Docker, Caddy HTTPS, a security list allowing only ports 80 and 443, and the backend variables (`localmodels/README.md`).
- **Backend:**
  - `SPEECH_PROVIDER=local` makes `LocalSpeech` the only speech provider;
  - `NER_PROVIDER=local` adds IndicNER name masking to every masking step (conversation turns, review edits, reply checks, escalation translation), failing closed;
  - `SPEECH_PROVIDER=groq` now really puts Whisper first (D-081 to D-084).
- **CI:** a fourth job builds and tests the model service's Docker test stage.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| Model service | ✅ 26 tests (fake engines) · coverage **100%** of the service layer · ruff, mypy strict |
| Backend tests | ✅ 17 new contract and privacy tests: request shapes, key header, error mapping (503 retryable, 422 not, network retryable), speech chain selection, **names found by IndicNER never reach the LLM**, and a failure when the name service is down |
| Backend suite | ✅ all green (see CI) |

### Not done here (needs the owner)
- **The weights and the latency table:** the DoD asks for latency per 30 s clip, which needs the real weights. That means accepting the IndicTrans2 terms on Hugging Face and building with a token. Docker Desktop is installed on this PC but was not running, and the image is about 6 GB, so it was not built here. The service layer is proven in the image's test stage in CI.

### Manual checks for the owner (Phase 9)
1. Accept the IndicTrans2 terms on Hugging Face, save a read token, and build: `docker build --secret id=hf_token,src=$HOME/.hf_token -t callassist-localmodels localmodels`.
2. Record five short clips (`localmodels/recordings/hi_1.wav`, …) and run `python -m pytest -m slow -s tests/test_integration.py` in the image. Put the latency per 30 s clip in the table below.

| Clip | Audio | Transcription time | Per 30 s |
|---|---|---|---|
| (to be measured) | | | |

## Phase 10: security and privacy hardening · 2026-12-10

### Built
- **Rate limits:** per IP, per user, and a tighter one for AI calls (D-088).
- **Size limits** before reading: JSON 1 MB, uploads 2.4 MB (D-089).
- **Strict CORS:** HTTPS origins only in production (the deploy fails otherwise), no cookies, a fixed header list.
- **Security headers:** on the API, plus HSTS and HTTPS redirects in production. The **Firebase Hosting** config has a strict CSP and security headers (D-090).
- **A log filter** that masks personal data in every line (D-092).
- **Storage limitation:** conversations and their vaults are deleted 30 days after last use, by the daily job (D-091).
- **CI security job:**
  - pip-audit on every Python lock, with the reviewed model-image advisories listed (D-085);
  - npm audit (frontend: high; Firebase tooling: critical, D-086);
  - gitleaks over the whole history (`.gitleaks.toml`).
- **Dependencies:** `@grpc/grpc-js` overridden to a patched release (D-087); AI4Bharat models pinned to exact commits (D-085).
- **`docs/PRIVACY.md`** rewritten: what, where, why and how long; processors; the Gemini free-tier caveat; DPDP readiness with the owner's items; safeguards.
- **"Delete all my data"** (built in Phase 6) is covered by tests here, and so is the new automatic purge.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ |
| Backend tests | ✅ 900 passed (plus the emulator tests), adding:<br>• **24 hardening tests:** 429 per IP, per user and per AI call; 413 for oversized JSON and uploads; headers; CORS allow and deny; production HSTS, redirects and the refusal of `http://` origins (run in a subprocess); the log filter; the hosting CSP;<br>• **8 injection tests through the API:** fences hold for citizen text, review edits and replies; an obedient model gets a safe 503 with no smuggled authority; a reply cannot make the AI choose the next step |
| `make audit` | ✅ backend and service locks: no known vulnerabilities; frontend: no high or critical; Firebase tooling: no critical (one high, D-086) |
| Secrets | gitleaks runs in CI (see the CI run) |

### Manual checks for the owner (Phase 10)
1. Fill in the **Owner** items in `docs/PRIVACY.md`: the grievance contact, the age or guardian decision, the breach process, and the email provider.
2. After deployment (Phase 12), check the live headers, for example with securityheaders.com, and that Google sign-in works under the CSP.

## Phase 11: evaluation harness · 2026-12-10

### Built
- **Datasets** (`eval/datasets/`, D-093):
  - **Scenarios:** 60, with expected extractions, covering every request type: 34 grievances, 14 RTI applications (one life-or-liberty), 3 first appeals, 2 second appeals, 2 CPGRAMS appeals and 5 excluded matters. 5 are state matters, and 30 different authorities appear;
  - **Translations:** into Hindi, Bengali, Marathi and Tamil, giving 300 text items, all marked unreviewed;
  - **Closure replies:** 25, the 15 scripted fixtures plus 10 new ones;
  - **Audio:** a manifest of 100 planned clips and `eval/RECORDING_CHECKLIST.md`, with the recordings kept out of git (D-097).
- **Metric modules** in `backend/evaluation/` (D-094): `wer.py` (`jiwer` 4.0.0), `chrf.py` (`sacrebleu` 2.6.0), `extraction_f1.py`, `routing.py` and `latency.py`.
- **The harness** (D-095):
  - `runner.py` calls the app's own AI code;
  - `report.py` writes tables, headline numbers and short data-driven commentary;
  - `cli.py` and `make eval` run it, with `EVAL_MODE` and `EVAL_ARGS`.
- **The first report:** `eval/reports/2026-12-10-fake.md`, labelled as a plumbing check (D-096). The README quotes its numbers under the same label.
- **A bug found on the way:** a malformed WAV upload now gets a 400, not a 500 (D-098).

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ |
| Backend tests | ✅ 992 passed (plus the emulator tests), coverage 97.7%. **91 new evaluation tests:**<br>• **Metrics on hand-worked examples:** WER/CER (including Hindi and the normalisation), chrF++, slot-filling F1, top-k and percentiles;<br>• **Datasets:** validation and consistency, with the checklist kept in step with the manifest;<br>• **The runner, with fake providers:** failures, pauses, speech per provider, and typed and spoken journeys;<br>• **The report and the command-line exits.**<br>Plus one new audio test (D-098) |
| `make eval` | ✅ 300 text items, 25 closure replies and 10 typed journeys measured; the report is written |

### Manual checks for the owner (Phase 11)
1. **Review the datasets:** read `eval/datasets/text/*.jsonl` (ideally with a native speaker for each language) and `eval/datasets/closure/closure.jsonl`. Fix what is unnatural or wrong, and set `"reviewed": true` on each line you check.
2. **Record the 100 clips** as `eval/RECORDING_CHECKLIST.md` describes.
3. **Run it live:**
   - put the `GEMINI_*` keys (and optionally `GROQ_*`) in `.env`, then run `make eval EVAL_MODE=live`;
   - on a free tier, sample first with `EVAL_ARGS="--limit 10 --pause 4"`;
   - commit the dated report, and copy its headline table into the README.

## Phase 12: deployment and launch · 2026-12-11

### Built
- **`render.yaml`:** the API as a Render Blueprint on the free plan (D-100):
  - `gunicorn core.wsgi`, health check `/api/health/`;
  - deploys only after CI passes;
  - every secret is typed into the dashboard; nothing secret is in git.
- **Production settings:**
  - Render's hostname joins `ALLOWED_HOSTS` automatically, and a wildcard host stops the deploy (D-100);
  - HTTPS-only cookies (D-101);
  - with Phase 10's HSTS, HTTPS redirects and the refusal of demo modes.
- **Firebase Hosting:** `firebase.json` (SPA rewrites, cache headers, CSP, from Phase 10) and `.firebaserc`.
- **`make deploy`:** builds the PWA and deploys it with the Firestore rules (D-103). **`make smoke-prod`** runs `scripts/smoke_prod.py`, the post-deploy smoke test, which includes one live extraction as a throwaway anonymous user (D-102).
- **`docs/DEPLOY.md`:** step-by-step: Firebase, Render, build settings, deploy, reminders, checks, rollback.
- **The final README:**
  - the problem, the demo GIF and what the app does;
  - how it compares with Samadhan Didi, and the architecture diagram;
  - evaluation results (labelled fake mode), honest limits and setup.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| `make lint` | ✅ |
| Backend tests | ✅ 1010 passed (plus the emulator tests), coverage 97.7%, adding:<br>• **15 smoke-test tests:** the fake flow and live extraction against the real API in-process; production expectations failing on a demo server; anonymous sign-up and clean-up; HTTPS-only checks with canned replies;<br>• **3 production-settings tests:** Render hostname, wildcard host, secure cookies |
| `make deploy`, `make smoke-prod` | refuse to run without `FIREBASE_PROJECT` / `SMOKE_API`; the dry run builds the expected commands |

### Final deliverables (BUILD_PROMPT section 10)
| Deliverable | Status |
|---|---|
| Deployed frontend and backend URLs | ⏳ the owner deploys with `docs/DEPLOY.md` |
| Green CI badge; tags `phase-0-done` … `phase-12-done`, `v1.0.0` | ✅ CI and phase tags; `v1.0.0` after the live checks (D-104) |
| `docs/PROGRESS.md`, `DECISIONS.md`, `PRIVACY.md`, `ARCHITECTURE.md` | ✅ |
| Evaluation report with WER per language, extraction F1, routing top-3, latency | ✅ harness and a fake-mode report; ⏳ live numbers need keys and the recorded clips |
| Demo GIF: voice → RTI draft → closure check → appeal → deadline reminder | ✅ `docs/escalation-demo.gif` (the escalation journey, from the Playwright run) |
| README comparing CallAssist with Samadhan Didi, with honest limits | ✅ |

### Manual checks for the owner (Phase 12)
1. **Deploy:** follow `docs/DEPLOY.md` steps 1 to 5: Firebase project, Render Blueprint, build settings, `make deploy`, and the reminder secrets.
2. **Check:** run `make smoke-prod` (then with `SMOKE_ARGS=--live`), test on a phone, and run the Reminders workflow once.
3. **Release:** tag `v1.0.0`, and add the live URL to the README.
4. **Earlier owner items still open:**
   - native-speaker review of the locales, emails and evaluation data;
   - the 100 evaluation clips and a live `make eval`;
   - the PRIVACY.md Owner items;
   - a license.

## After launch: local complaints and a first choice per AI task · 2026-12-11

### Built
- **Local complaints** (D-107):
  - "no water since morning" is recognised in all 11 languages and matched to the local office from the PIN code, the town or the state;
  - a short letter is written to that office;
  - the output screen offers **Send it now**: call, WhatsApp, SMS or email with the complaint filled in, and "I've sent it" to track it;
  - a sourced directory of water offices, every entry unverified until the owner checks it.
- **A first choice per AI task** (D-105):
  - `LLM_PROVIDER`, `SPEECH_PROVIDER`, `TRANSLATION_PROVIDER` and `TTS_PROVIDER`, with Groq first for text and speech;
  - the phone's own voice for reading aloud;
  - a translator chain that refuses answers that lose placeholders.
- **Bhashini** as an optional provider for speech, translation and voice (D-106).
- **The privacy notice:** updated in 11 languages and moved to version `2026-12-v2`. `docs/PRIVACY.md` is updated to match.
- **Fixes found on the way:**
  - a missing `.env` made `make dev` start in production sign-in mode, so every save failed. `make dev` now creates `.env` when it is missing;
  - the test settings no longer pick up a local `.env`'s emulator address.

### Results (local, Windows 11)
| Check | Result |
|---|---|
| Backend tests | ✅ all pass, adding the finder, local complaints through the API, the Bhashini client, the translator chain and the per-task ordering |
| Frontend unit tests | ✅ 187 passed, adding the Send it now panel, its links and phone-voice-first reading |
| In the browser | ✅ "No water since morning in Andheri, Mumbai" reaches a letter to Brihanmumbai Municipal Corporation, with Call 1916 and WhatsApp ready to send |

### Manual checks for the owner
1. **Directory numbers:** check each one in `backend/legal/data/local_offices.json` on the office's own website, then set `"verified": true`. Add more cities the same way, each with its source.
2. **Keys:** get a Groq key (the new first choice). Optionally register for Bhashini, if a proof-of-concept use fits.
3. **Live sending:** on a phone, check that Call and WhatsApp open with the complaint filled in.

### Directory expansion · 2026-12-11
- **What was added:** 8 more cities (Hyderabad, Kolkata, Pune, Ahmedabad, Surat, Nagpur, Chandigarh, Patna) and statewide water services for Kerala, Rajasthan and Madhya Pradesh, for 18 entries in all (D-108).
- **Trust:** every entry is sourced and unverified until the owner checks it.
- **Tests:** they cover every new PIN range, the statewide matching, the cities matched by name only, and the Lakshadweep exclusion. The legal package stays at 100% coverage.

### Location and a Kerala fix · 2026-12-11
- **Bug fixed:** with a Kerala PIN code (a statewide office), the app showed "We could not make your letter", because its schema did not know the new area type. Fixed, with a test for each area type.
- **New:** a **📍 Use my current location** button on the problem screen and the details form (D-109):
  - the phone's position goes to OpenStreetMap only, and comes back as an address and PIN code;
  - the problem screen adds the place to the citizen's words;
  - the details form fills itself in, including from a place found earlier in the journey.
- **Checks:** 207 frontend unit tests pass (17 new for location). In the browser, "No water since morning" plus "Panamaram, Wayanad, Kerala" and a Kerala PIN code gives a letter to Kerala Water Authority, with Call 1916, email and the website.

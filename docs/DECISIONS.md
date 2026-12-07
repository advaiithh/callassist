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

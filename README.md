# CallAssist AI

[![CI](https://github.com/advaiithh/callassist/actions/workflows/ci.yml/badge.svg)](https://github.com/advaiithh/callassist/actions/workflows/ci.yml)

**A voice-first assistant for Indian citizens.** Speak a problem in your own language and get a correctly structured public grievance or RTI application, addressed to the right authority, with every statutory deadline tracked. When the reply doesn't solve the problem, CallAssist drafts the next step up the ladder.

> **Status: Phase 5 of 12 done.** A voice conversation now ends in validated drafts. It masks personal data, extracts facts, routes to the right channel and asks up to four follow-ups. It then fills fixed legal templates, makes portal-safe text and translates, with personal details merged only on the server. Sign-in, case storage, the legal engine and voice are in place. Features land phase by phase; see [docs/PLAN.md](docs/PLAN.md) and [docs/PROGRESS.md](docs/PROGRESS.md).

## Why

Filing is only the first step. The government's Samadhan Didi chatbot (launched 30 May 2026) lets citizens file CPGRAMS grievances by voice in 22 languages. But CPGRAMS excludes RTI matters, and nothing changes after filing. CallAssist covers the whole journey:

1. **Draft** a CPGRAMS/state grievance, an RTI application (Section 6(1)), a first appeal (Section 19(1)) or a CIC/SIC second appeal (Section 19(3)), by voice.
2. **Check** whether a closure reply really resolved the grievance, flagging transfers and generic replies.
3. **Escalate**: grievance → CPGRAMS appeal → an RTI for the action taken on that grievance → first appeal → second appeal.
4. **Track** every statutory deadline, with reminders.

## Principles

- **Rs 0 to run.** Free tiers only: Gemini, Groq, Firebase Spark, Render and GitHub Actions.
- **Law lives in tested code, not in prompts.** The AI only extracts facts and words items.
- **Personal details never reach an AI provider.** No audio or images are ever stored.
- **The citizen files on the official portal.** The app never automates government portals.
- **Everything runs offline with `AI_MODE=fake`.** No keys are needed for tests, CI or a demo.

## Quick start

**Prerequisites:** Python 3.12, Node.js 24, Git, GNU make, and Java 21 (only for the Firestore emulator used by `make test-backend` and `make test-rules`).

On Windows, install make with:

```powershell
winget install ezwinports.make
```

Then:

```bash
git clone https://github.com/advaiithh/callassist.git
cd callassist
make setup     # backend venv, npm packages, Playwright Chromium, git hooks, .env from .env.example
make dev       # Django on http://127.0.0.1:8000 and Vite on http://localhost:5173
```

Open http://localhost:5173. You should see **"Backend: ok"**.

| Command | What it does |
|---|---|
| `make test` | Backend tests with coverage, frontend unit tests, Playwright end-to-end tests |
| `make lint` | ruff, ruff format, mypy (strict), ESLint, Prettier, `tsc` |
| `make format` | Auto-fix formatting in both apps |
| `make check` | `lint`, then `test` (what CI runs) |
| `make smoke` | Health-check a running API (`SMOKE_URL=https://…` to point elsewhere) |
| `make lock` | Re-pin backend dependencies with pip-tools |
| `make help` | List every target |

> **Windows note:** if Smart App Control is on, it blocks the `.exe` launchers inside Python virtual environments. The Makefile therefore runs every tool as `python -m <tool>`; do the same when running tools by hand. Details are in [D-004](docs/DECISIONS.md#d-004--windows-smart-app-control).

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Django 5.2 LTS, Django REST Framework, gunicorn on Render |
| Frontend | React 18, Vite, TypeScript (strict), Tailwind CSS, TanStack Query, i18next; a PWA on Firebase Hosting |
| Data | Cloud Firestore; no SQL database and no file storage |
| AI | Gemini API (speech, LLM, vision, TTS, embeddings), Groq as fallback, optional self-hosted AI4Bharat models |
| Quality | pytest, Vitest, Playwright + axe-core, ruff, mypy, ESLint, Prettier, pre-commit, GitHub Actions |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the system diagram and request flow.

## Repository layout

```
backend/        Django API: core (settings, health), and one package per domain:
                accounts, cases, conversation, legal, ai, notifications
frontend/       React PWA: src/{pages,lib,i18n,styles}, tests/{unit,e2e}
localmodels/    optional self-hosted speech/translation service (Phase 9)
eval/           evaluation datasets, metric scripts and reports (Phase 11)
docs/           plan, decisions, progress, architecture, privacy
```

## Honest limits

- **No filing APIs.** CPGRAMS and RTI Online have no public filing API, so the citizen pastes the prepared text and submits it personally, signing and paying any fee themselves.
- **No live status feed.** The citizen enters the registration number and status updates; the deadline engine does the rest.
- **A drafting aid, not legal advice.** Always check the authority and the dates before filing.

## Documentation

- [BUILD_PROMPT.md](BUILD_PROMPT.md): the full specification
- [docs/PLAN.md](docs/PLAN.md): phases in plain words
- [docs/DECISIONS.md](docs/DECISIONS.md): defaults and deviations, with reasons
- [docs/PROGRESS.md](docs/PROGRESS.md): what each phase delivered, test counts and coverage
- [docs/PRIVACY.md](docs/PRIVACY.md): privacy principles

# CallAssist AI

[![CI](https://github.com/advaiithh/callassist/actions/workflows/ci.yml/badge.svg)](https://github.com/advaiithh/callassist/actions/workflows/ci.yml)

**A voice-first assistant for Indian citizens.** Speak a problem in your own language and get a correctly structured public grievance or RTI application, addressed to the right authority, with every statutory deadline tracked. When the reply doesn't solve the problem, CallAssist drafts the next step up the ladder.

> **Status: all 12 phases are built, and version 1.0 is ready to deploy.** Going live needs the owner's Firebase, Render and API-key accounts. [docs/DEPLOY.md](docs/DEPLOY.md) walks through every step, and the live URL will be added here. The whole app also runs offline, with no keys, in `AI_MODE=fake`.

![A forwarded grievance becomes an appeal, then an RTI](docs/escalation-demo.gif)

## The problem

Indian citizens have strong legal tools: CPGRAMS grievances, the Right to Information Act and its appeals. Using them well is hard:
- **The letter:** it must reach the right authority, in the right format.
- **The deadlines:** 30 days for an RTI reply, 30 days to file a first appeal, 90 days to file a second.
- **The reply:** officials often close a grievance with a transfer or a stock phrase, and the citizen has to recognise that as a brush-off.
- **The language:** most of this happens in English, on desktop portals.

## What CallAssist does

1. **Draft by voice in 11 languages:**
   - a CPGRAMS or state grievance;
   - an RTI application (Section 6(1));
   - a first appeal (Section 19(1));
   - a CIC or SIC second appeal (Section 19(3)).

   It asks a few follow-up questions at most, then reads the letter back.
2. **Check the reply.** Paste or photograph the government's answer, and CallAssist says plainly whether it is a real fix, a transfer, a refusal or a standard brush-off. For an RTI reply, it flags late answers, refusals without a valid section, and partial answers.
3. **Escalate.** The next step comes from tested rules, not the AI: grievance → CPGRAMS appeal → an RTI for the file notings → first appeal → second appeal. CallAssist writes each letter from the case's own dates.
4. **Send local complaints in one tap.** Say "no water since morning" and CallAssist finds the office that runs the water supply where you live. It uses your PIN code or town, or your phone's location if you tap **Use my current location**. It writes the complaint and opens the office's helpline, WhatsApp, SMS or email with everything filled in. You press send. Each contact names its source and is marked unverified until checked; today the directory covers 13 cities (Delhi, Mumbai, Bengaluru, Chennai, Hyderabad, Kolkata, Pune, Ahmedabad, Surat, Nagpur, Chandigarh, Lucknow and Patna), the statewide water services of Kerala, Rajasthan and Madhya Pradesh, and village water in Bihar and Uttar Pradesh.
5. **Track deadlines.** A daily job emails reminders in the citizen's language 7, 3 and 1 days before each deadline and on the day, never twice.

**It is built to be trusted:**
- **Privacy:** personal details are masked before any AI sees them, recordings and photos are never stored, and conversations expire after 30 days ([docs/PRIVACY.md](docs/PRIVACY.md)).
- **Privacy mode:** an optional mode runs AI4Bharat's speech, translation and name-finding models on your own server ([localmodels/](localmodels/README.md)).
- **On the phone:** the app installs as a PWA and is built for screen readers, with axe checks on every page.

## How it compares with Samadhan Didi

The government's Samadhan Didi chatbot (launched 30 May 2026) lets citizens file CPGRAMS grievances by voice. It is a real step forward. CallAssist is built for everything around and after that filing.

| | Samadhan Didi | CallAssist AI |
|---|---|---|
| CPGRAMS grievances by voice | ✅ files them directly, in 22 languages | ✅ drafts them in 11 languages; the citizen submits on the portal (no public filing API) |
| RTI applications and appeals | ❌ CPGRAMS excludes RTI matters | ✅ Sections 6(1), 19(1) and 19(3), with fees, deadlines and the right commission |
| After filing | ❌ nothing changes | ✅ reply check, the next letter, and deadline reminders |
| How decisions are made | not published | rules in tested Python; the AI only extracts facts and words items; the [evaluation](#evaluation) is published |

## Architecture

```mermaid
flowchart LR
    phone(["Citizen's phone<br/>React PWA · Firebase Hosting"]) -- "voice or text + ID token" --> api["Django REST API<br/>Render"]
    api -- "masked text only" --> ai["A first choice per task<br/>text and speech: Groq, then Gemini<br/>translation: LLM, IndicTrans2 or Bhashini"]
    api --> legal["Legal engine<br/>routing · deadlines · templates<br/>(tested Python)"]
    api <--> db[("Cloud Firestore")]
    cron["GitHub Actions<br/>daily reminders"] --> api
    phone -- "the citizen submits" --> portal["Official portals"]
```

- **The API:** a thin, stateless Django REST API.
- **The AI:** each task has its own first choice, with the other providers as backups:

  | Task | First choice (free) | Backups |
  |---|---|---|
  | Understanding and wording (LLM) | Groq (`gpt-oss`): the largest free daily quota | Gemini Flash |
  | Speech to text | Groq Whisper | Gemini; Bhashini if switched on; only the self-hosted IndicConformer in privacy mode |
  | Translation | the LLM | self-hosted IndicTrans2 or Bhashini, if chosen, with a check that every placeholder survives |
  | Reading aloud | the phone's own voice (free, offline) | Gemini TTS, or Bhashini |
  | Reading photos | Gemini | pasting the text |

  Every provider sits behind an interface, so it can be swapped or faked.
- **The law:** the legal logic (deadlines, routing, fees, templates, escalation) is plain Python, kept at 100% test coverage.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the full diagrams and the request flow.

## Evaluation

`make eval` runs the app's own AI code on:
- 300 text items: 60 scenarios in English, Hindi, Bengali, Marathi and Tamil;
- 25 government replies;
- up to 100 recorded clips.

It writes a dated report to [eval/reports/](eval/reports/). The metrics are WER/CER, chrF++, field-level extraction F1, authority top-1/top-3, route accuracy, closure-verdict accuracy and latency p50/p95. [D-094](docs/DECISIONS.md#d-094--how-the-metrics-are-defined) defines them.

**The first report is fake mode: a plumbing check.** These numbers come from the scripted test providers. They show only that the harness works end to end, and say nothing about Gemini or Groq. Live numbers replace them after the first `make eval EVAL_MODE=live`.

| Metric (fake mode, 2026-12-10) | Value |
|---|---|
| Extraction micro-F1 | 0.37 |
| Authority top-1 / top-3 | 11.2% / 11.2% |
| Route accuracy | 58.0% |
| Closure-verdict accuracy | 68.0% |
| Speech WER | not measured yet (the clips are still to be recorded) |
| End of speech to first draft, p95 | not measured yet (target: under 10 s) |

Full report: [eval/reports/2026-12-10-fake.md](eval/reports/2026-12-10-fake.md).

## Honest limits

- **No filing APIs: the citizen submits on the official portal.** CPGRAMS and RTI Online have no public filing API. The citizen pastes the prepared text, submits it personally, and signs and pays any fee themselves.
- **A drafting aid, not legal advice.** Always check the authority and the dates before filing.
- **No live status feed.** The citizen enters the registration number and status updates; the deadline engine does the rest.
- **Free tiers have edges:**
  - the API sleeps when idle and takes about a minute to wake;
  - on the Gemini free tier, Google may use what is sent to improve its products. That is why personal details are masked first ([docs/PRIVACY.md](docs/PRIVACY.md)).
- **Data still to be reviewed:**
  - native speakers should review the translations of the interface and of the evaluation data;
  - the live accuracy numbers wait for real keys.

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

Open http://localhost:5173. The demo needs no accounts and no keys.

| Command | What it does |
|---|---|
| `make test` | Backend tests with coverage, frontend unit tests, Playwright end-to-end tests |
| `make lint` | ruff, ruff format, mypy (strict), ESLint, Prettier, `tsc` |
| `make format` | Auto-fix formatting in both apps |
| `make check` | `lint`, then `test` (what CI runs) |
| `make lighthouse` | Build, then Lighthouse CI (mobile): accessibility ≥ 0.95, performance ≥ 0.80 |
| `make screens` | Refresh the page screenshots in `docs/screens/` from the Playwright journeys |
| `make smoke` | Live AI smoke test (needs keys); `make smoke-health` checks a running API |
| `make eval` | Evaluation report in `eval/reports/`: fake mode is a plumbing check, `EVAL_MODE=live` measures the real models |
| `make deploy` | Build the web app and deploy it, with the Firestore rules, to Firebase ([docs/DEPLOY.md](docs/DEPLOY.md)) |
| `make smoke-prod` | Smoke-test the deployment: health, headers, CORS, sign-in, the app, one live extraction |
| `make lock` | Re-pin backend dependencies with pip-tools |
| `make help` | List every target |

> **Windows note:** if Smart App Control is on, it blocks the `.exe` launchers inside Python virtual environments. The Makefile therefore runs every tool as `python -m <tool>`; do the same when running tools by hand. Details are in [D-004](docs/DECISIONS.md#d-004--windows-smart-app-control).

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Django 5.2 LTS, Django REST Framework, gunicorn on Render |
| Frontend | React 18, Vite, TypeScript (strict), Tailwind CSS, TanStack Query, i18next; a PWA on Firebase Hosting |
| Data | Cloud Firestore; no SQL database and no file storage |
| AI | A first choice per task: Groq (text, speech), Gemini (backup, photos, voice), the phone's own voice, optional Bhashini and self-hosted AI4Bharat models |
| Quality | pytest, Vitest, Playwright + axe-core, ruff, mypy, ESLint, Prettier, pre-commit, GitHub Actions (with pip-audit, npm audit and gitleaks) |

## Repository layout

```
backend/        Django API: core (settings, health), and one package per domain:
                accounts, cases, conversation, legal, ai, notifications, evaluation
frontend/       React PWA: src/{pages,lib,i18n,styles}, tests/{unit,e2e}
firebase/       Firestore rules and their tests
localmodels/    optional self-hosted speech, translation and name-finding service
eval/           evaluation datasets, recording checklist and reports
docs/           plan, decisions, progress, architecture, privacy, deployment
render.yaml     the API's Render Blueprint; firebase.json holds the Hosting config
```

## Documentation

- [BUILD_PROMPT.md](BUILD_PROMPT.md): the full specification
- [docs/PLAN.md](docs/PLAN.md): phases in plain words
- [docs/DECISIONS.md](docs/DECISIONS.md): defaults and deviations, with reasons
- [docs/PROGRESS.md](docs/PROGRESS.md): what each phase delivered, test counts and coverage
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): system diagrams and request flows
- [docs/PRIVACY.md](docs/PRIVACY.md): what is processed, where, why and for how long
- [docs/DEPLOY.md](docs/DEPLOY.md): going live on free tiers
- [eval/README.md](eval/README.md): the evaluation harness

## License

No license has been chosen yet. Until the owner adds one, the code is all rights reserved, even though the repository is public.

# Architecture

CallAssist AI is a thin, stateless Django REST API between a React PWA and a set of free-tier services. The legal logic is plain Python. AI providers sit behind interfaces, with a first choice per task (Groq for text and speech, the phone's own voice for reading aloud) and the others as backups. Each can be swapped or faked (`AI_MODE=fake`) without touching the rest. Local civic complaints are routed by plain rules to the office's own helpline, WhatsApp, SMS or email (`legal/local.py`).

## Target system

```mermaid
flowchart TB
    citizen(["Citizen on a phone"])

    subgraph hosting["Firebase Hosting (Spark plan)"]
        pwa["React PWA<br/>language · consent · talk · details · review · output · cases<br/>16 kHz WAV recorded in the browser"]
    end

    subgraph render["Render free web service"]
        direction TB
        api["Django REST API<br/>Firebase ID token on every request"]
        subgraph pipeline["Request pipeline"]
            direction LR
            s1["1 · Speech to text<br/>transcript + English"]
            s2["2 · Redact personal data<br/>regex (+ IndicNER)"]
            s3["3 · Classify and extract<br/>strict JSON schema"]
            s4["4 · Legal engine<br/>route · templates · portal check"]
            s5["5 · Translate + TTS<br/>read the draft back"]
            s6["6 · Track and escalate<br/>deadlines · closure check · appeals"]
            s1 --> s2 --> s3 --> s4 --> s5 --> s6
        end
        api --> pipeline
    end

    gemini["Gemini API free tier<br/>audio · LLM · vision · TTS · embeddings"]
    groq["Groq free tier<br/>Whisper · gpt-oss (fallback)"]
    local["Self-hosted AI4Bharat (optional)<br/>IndicConformer · IndicTrans2 · IndicNER"]
    firestore[("Cloud Firestore<br/>users/{uid}/cases · personal · consents")]
    actions["GitHub Actions<br/>CI · daily 09:00 IST reminder cron"]
    portals["Official portals<br/>pgportal.gov.in · rtionline.gov.in · state portals"]

    citizen --> pwa
    pwa -- "WAV / text + ID token" --> api
    api -- "draft text + speech" --> pwa
    s1 & s3 & s5 --> gemini
    s1 & s3 -. "429 / 5xx / timeout" .-> groq
    s1 & s2 -. "SPEECH_PROVIDER=local" .-> local
    api <--> firestore
    actions -- "POST /api/cron/reminders/" --> api
    citizen -- "pastes text, signs and pays personally" --> portals
```

## Boundaries that never move

| Boundary | Rule | Enforced by |
|---|---|---|
| Law vs AI | Deadlines, routing, templates and the escalation ladder are deterministic Python in `legal/`. The LLM only extracts facts and words numbered items. | 100% coverage on `legal/`; Pydantic validation of every AI output |
| Personal data | Name, address, phone and email are typed into a separate form, stored in `users/{uid}/personal`, and merged into drafts on the server. Nothing in `ai/` can read them. | Import-boundary test (Phase 1); spy test on the fake LLM (Phase 5) |
| Media | Audio and photos are processed in memory and dropped. Cloud Storage is never used. | Code review; upload limits (Phase 10) |
| Filing | The app never submits to a government portal. It prepares text and PDFs and deep-links to the portal. | No scraping or automation code anywhere |
| Secrets | Keys live in Render and GitHub secrets, never in the frontend bundle or the repo. | `.gitignore`, pre-commit `detect-private-key`, gitleaks (Phase 10) |

## Request flow: voice to draft

```mermaid
sequenceDiagram
    autonumber
    actor C as Citizen
    participant P as PWA
    participant A as Django API
    participant AI as Gemini / Groq
    participant L as legal/ engine
    participant F as Firestore

    C->>P: speaks (up to 60 s per turn)
    P->>A: POST /api/transcribe/ (16 kHz WAV)
    A->>AI: audio → transcript + English
    AI-->>A: JSON (validated)
    A-->>P: transcript
    P->>A: POST /api/analyze/
    A->>A: redact personal data
    A->>AI: extract (closed authority list)
    AI-->>A: Extraction (validated, one repair retry)
    A->>L: route(extraction)
    A-->>P: next follow-up question (spoken) or "ready"
    C->>P: confirms, types personal details
    P->>A: POST /api/draft/
    A->>AI: numbered items only
    A->>L: render template · portal_ready() · deadlines
    A->>A: restore personal data
    A->>F: save case (deadlines computed, never typed)
    A-->>P: English portal text · native letter · deep link
    C->>C: files on the official portal
```

## After filing: replies and escalation (Phase 7)

```mermaid
sequenceDiagram
    autonumber
    actor C as Citizen
    participant P as PWA
    participant A as Django API
    participant AI as Gemini / Groq
    participant L as legal/ engine

    C->>P: pastes or photographs the reply
    P->>A: POST /api/check-closure/ (text or image ≤ 2 MB)
    A->>AI: photo → verbatim text (vision; never stored)
    A->>A: mask patterns + the citizen's own name and address
    A->>AI: label the reply against the case's points
    AI-->>A: ClosureVerdict (validated)
    A->>L: verdict × stage × appeal window → next step
    A-->>P: verdict · points answered · next step and last day
    C->>P: "Write it for me"
    P->>A: POST /api/cases/{id}/next-draft/
    A->>L: template filled from the case's dates
    A->>AI: translate (masked)
    A-->>P: the appeal or RTI, ready to file
```

## Where each phase lives

The docstring in each package's `__init__.py` names its phase; [PROGRESS.md](PROGRESS.md) records what each phase delivered.

| Package | Phase |
|---|---|
| `backend/core` | 0 (settings, health, error handlers) |
| `backend/accounts`, `backend/cases` | 1 (and case events in 6) |
| `backend/legal` | 2 (and `closure.py`, `rti_reply.py` in 7) |
| `backend/ai` | 3–4 (and `checks.py`, vision in 7) |
| `backend/conversation` | 5 (and `escalate.py` in 7) |
| `frontend/src` (full flow, dashboard, PWA) | 6–7 |
| `backend/notifications` | 8 |
| `localmodels/` | 9 |
| `backend/evaluation`, `eval/` | 11 |
| `render.yaml`, `firebase.json`, `.firebaserc`, `backend/scripts/smoke_prod.py`, `docs/DEPLOY.md` | 12 |
| `backend/legal/local.py`, `backend/ai/bhashini.py`, `frontend/src/components/SendNow.tsx` | after launch: local complaints and per-task AI |

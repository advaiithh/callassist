# Privacy

> **What this is:** how CallAssist AI handles personal data, as built (Phase 10, updated for per-task AI providers and one-tap sending).
> - It describes the system so an operator can write their public notice and check readiness for the Digital Personal Data Protection Act, 2023 and the DPDP Rules, 2025.
> - **It is not legal advice.** Have it reviewed before launch, and fill in the items marked **Owner**.

## In one minute

- **Masked before any AI sees it.** Your name, address, phone, email and ID numbers are masked before any text reaches an AI model. They are put back only on our server, at the very end, into your letter.
- **Kept separately.** Your typed details are stored apart from your cases and never sent to an AI.
- **No recordings or photos stored.** They are processed in memory and discarded. In privacy mode, recordings never leave a server the operator controls.
- **Conversations expire.** They are deleted automatically 30 days after their last use.
- **"Delete all my data" works.** It removes everything stored about you, at once.

## What is processed, where, why, and for how long

| Data | Where it goes | Why | Kept |
|---|---|---|---|
| **Your voice recording** | Groq Whisper first, then Google Gemini (or Bhashini, if the operator switches it on; or only the operator's own server in privacy mode) | Turn speech into text | **Never stored**: in memory for the request only. Recorded offline? It waits on your phone and is deleted from it once sent |
| **What you say or type about the problem** | Masked first, then Groq first and Google Gemini as the fallback (the order is the operator's `LLM_PROVIDER`); translation can also use self-hosted IndicTrans2 or Bhashini (`TRANSLATION_PROVIDER`) | Understand the problem, ask follow-ups, word the letter's points, translate | Masked turns: in Firestore (`users/{uid}/sessions`), deleted **30 days after last use** |
| **The real values behind the masks** (a phone number you spoke, a reference number) | **Never to an AI**; Firestore only (`users/{uid}/vaults`) | Put them back into your letter | Deleted with the conversation (30 days) |
| **Your typed details** (name, address, PIN, phone, email, BPL) | **Never to an AI**; Firestore only (`users/{uid}/personal`) | Your letter; reminder emails (only the email you typed) | Until you delete them |
| **Your cases** (letters, dates, points, deadlines, events) | Firestore (`users/{uid}/cases`) | Track deadlines, check replies, write the next letter | Until you delete them |
| **A government reply you paste or photograph** | Photo: Google Gemini (only to copy its text); the text is masked, then Gemini or Groq | Check whether it really solves the problem | **Never stored**; only the verdict is noted on the case |
| **Consent records** (notice version, language, time) | Firestore (`users/{uid}/consents`) | Proof of consent | Until you delete your data |
| **AI usage counts** (calls per day) | Firestore (`users/{uid}/usage`) | Free-tier fair-use limit | Until you delete your data |
| **Your phone's location** (only if you tap **Use my current location**) | **Your phone sends it straight to OpenStreetMap** (Nominatim), rounded to about 11 metres, to look up the address. CallAssist's server never receives the coordinates | Fill in your address and PIN code, so the right local office is found | **Not stored by CallAssist**. The address it fills in is kept like any typed detail. OpenStreetMap's own policy applies |
| **A complaint you send by WhatsApp, SMS, email or a call** (local offices) | **Your phone sends it**, through the service you pick, to the office's listed number or address. The server only looks up the office from your PIN code or town, without any AI | Reach the office that runs the service | Per that service's own terms; CallAssist never sends it for you |
| **Reminder emails** (case title, deadline, date) | The operator's email provider, to the address you typed | Deadline reminders | Per the provider's retention |
| **On your phone** | The browser only: the journey in `sessionStorage`, offline recordings in IndexedDB | Survive a reload; send recordings when back online | Until the tab closes, you sign out, or the recording is sent |
| **Server logs** | The hosting provider (Render) | Run and debug the service | Metadata only (counts, timings, outcomes); a filter masks any personal data; per the host's retention |

**Not processed at all:** your contacts, location, or any data from other apps. Your Aadhaar is never needed. If it appears in what you say, it is masked like other ID numbers.

## How personal data is kept from AI models

1. **Patterns:** before every AI call, Aadhaar (with its checksum), PAN, phone numbers, emails, account numbers and PIN codes are replaced with placeholders such as `[PHONE_0]` (`ai/redact.py`).
2. **Your own typed name and address:** these are masked wherever they appear, including inside a government reply that quotes them (D-069).
3. **Other people's names (privacy mode):** the self-hosted IndicNER model finds them so they can be masked too. If that service is down, the request fails rather than sending names unmasked (D-081).
4. **Letters:** they are written and translated with `[APPLICANT_NAME]` and similar tokens. Your details replace the tokens only after the last AI call (D-052).
5. **Tests:** automated tests spy on every prompt and fail if a name, address, phone, PIN or Aadhaar number reaches a model.

**What masking cannot cover:**
- **Recordings:** a recording sent to Groq or Gemini contains your voice and whatever you say. The app asks you not to say ID numbers aloud. Privacy mode keeps recordings on the operator's server.
- **Photos:** a photo of a reply is read by Gemini before masking. The app asks you to cover your name, address and phone number, or to paste the text instead.

## Who processes the data

| Processor | Role |
|---|---|
| **Groq** | First choice for speech to text (Whisper) and for text models: the largest free daily quota |
| **Google** (Gemini API) | Fallback for speech and text; reading photos; the server voice. The **free tier** caveat applies (below) |
| **Bhashini** (Government of India; optional) | Speech, translation and voice for Indian languages, only when the operator switches it on. Its free APIs are for proofs of concept (D-106) |
| **The citizen's phone** | Reads text aloud with its own built-in voice when it has one for the language: nothing leaves the phone |
| **OpenStreetMap Foundation** (Nominatim) | Turns the phone's position into an address, only when the citizen taps the location button. The button itself says where the position goes |
| **Google** (Firebase Authentication, Cloud Firestore, Firebase Hosting) | Sign-in, storage, serving the app |
| **Render** | Hosting the API |
| **Email provider** (for example Brevo or Gmail SMTP; **Owner** to name) | Sending reminder emails |
| **The operator's own server** (optional) | Privacy mode: speech, translation and name-finding with AI4Bharat models |

### The Gemini free-tier caveat

On the Gemini API **free tier**, Google may use what is sent to improve its products. People may review it.
- **What CallAssist does:**
  - it masks personal data first;
  - it says so in the consent notice, read aloud in your language;
  - it offers privacy mode for speech;
  - an operator can move to a paid tier, where Google's terms for paid services apply instead.
- **Owner:** check Google's current terms for the tier you use, and keep the notice in step.

## Your rights, and how they work here

Readiness for the DPDP Act, 2023 and the DPDP Rules, 2025:

| Requirement | How CallAssist meets it |
|---|---|
| **Notice** before processing, in plain language | The consent screen in your language, read aloud: what is processed, by whom (Groq or Google Gemini, and Bhashini when switched on) and why, and that WhatsApp, SMS or email sending goes through that service from the phone. It is versioned (`CURRENT_NOTICE_VERSION`) and asked again when it changes |
| **Consent**, recorded | Stored with version, language and time; nothing is processed before it |
| **Withdrawing consent** | "Delete all my data" stops processing and erases everything; signing out of a guest session discards it |
| **Access and correction** | "My cases" shows everything stored about each case; "Your details" can be edited at any time |
| **Erasure** | "Delete all my data" (`DELETE /api/me/`) removes cases, personal details, consents, usage counts, conversations and their vaults, then signs you out |
| **Storage limitation** | Conversations and vaults are deleted 30 days after last use by the daily job; recordings and photos are never stored |
| **Security safeguards** | See below |
| **Grievance redressal** | **Owner:** name a contact (email and postal address) in the public notice and in the app footer |
| **Children** | The Act needs verifiable parental consent for anyone under 18. **Owner:** add an age confirmation or a guardian flow before launch, or state that the service is for adults |
| **Breach notification** | **Owner:** set up a process to inform the Data Protection Board and affected people as the Rules require |

## Security safeguards (Phase 10)

- **In transit:** HTTPS everywhere, with HSTS on the API and on Firebase Hosting. HTTP is redirected to HTTPS in production.
- **The app:** a strict Content Security Policy on the web app. It allows no inline scripts and no third-party scripts except Google sign-in, and blocks framing. The API never renders documents (`default-src 'none'`).
- **Access:**
  - every API call needs a Firebase sign-in token;
  - another user's case is a plain 404;
  - Firestore rules forbid all client writes and allow each user to read only their own data.
- **Abuse limits:**
  - rate limits per IP, per user and for AI calls, plus a daily AI quota;
  - size limits: JSON up to 1 MB, recordings and photos up to 2 MB, checked by content rather than file name;
  - strict CORS: listed HTTPS origins only, and no cookies.
- **Data never cached or logged:** API responses are marked `no-store`. Logs hold metadata only, and a filter masks personal data in every line.
- **The supply chain:** CI audits every dependency (pip-audit, npm audit) and scans the whole history for secrets (gitleaks). Model downloads are pinned to exact commits.
- **Kill switch:** `AI_KILL_SWITCH=1` stops every live AI call at once.

## Changing this notice

Bump `CURRENT_NOTICE_VERSION` in `backend/accounts/consent.py` whenever the in-app notice changes. Every user is then asked again, in their language.

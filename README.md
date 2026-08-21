# Tayyor

**Mock-exam readiness for Uzbekistan's Milliy sertifikat and DTM entrance exams.**

Sitting the National Certificate exam costs **556,200 soʻm (~$43)** per attempt and runs in a
handful of cycles per year. Today a student pays that money, burns a cycle, and only then finds
out whether they were ready. Tayyor answers the question first: take an exam-accurate timed mock,
get a predicted score against the pass mark, and a straight verdict — **tayyor / chegarada /
tayyor emas** (ready / borderline / not ready).

The market research behind this choice — including the three shortlisted ideas and the categories
ruled out — is in [`docs/RESEARCH.md`](docs/RESEARCH.md).

---

## What's here

```
backend/     FastAPI + SQLAlchemy + SQLite/Postgres   — API, grading, payments, admin console
mobile/      Flutter (Android-first)                  — student client, offline-tolerant
docs/        Phase 1 market research
```

## Quick start

```bash
# Backend
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

The database is created and seeded on first boot (3 subjects, 11 topics, 61 questions,
2 exam blueprints, 3 packs). Then:

- **API docs** — http://localhost:8000/docs
- **Operator console** — http://localhost:8000/admin (header `X-Admin-Token: dev-admin-token`)
- **Health** — http://localhost:8000/health

```bash
# Tests — 96 of them, no network or external services required
cd backend && ../.venv/bin/python -m pytest -q
```

```bash
# Mobile
cd mobile && flutter pub get
flutter run --dart-define=TAYYOR_API=http://10.0.2.2:8000   # Android emulator → host
```

Set `TAYYOR_OTP_DEBUG_ECHO=true` in development and the OTP is echoed in the `request-otp`
response and shown in the login screen, so the whole loop is exercisable without an SMS gateway
contract. It is off by default and the app refuses to start with it enabled outside development.

## The core loop

```
phone + OTP  →  pick a blueprint  →  whole paper downloaded  →  [ OFFLINE OK ]
                                                                     ↓
history  ←  verdict + weakest topics  ←  graded  ←  one idempotent batch submit
```

## Architecture decisions

**Papers are downloaded whole, then taken offline.** 4G covers 92% of the country but is
unreliable outside the cities, and an exam is exactly the wrong moment to depend on a connection.
`POST /attempts` returns every question and option in one response; the client writes it to disk
before rendering anything. The countdown runs off the server-issued absolute deadline, so it
survives the app being backgrounded or killed.

**The answer key never leaves the server before submission.** Since the whole paper travels to the
device, the payload deliberately omits which option is correct — otherwise offline support would
be a cheating feature. A test asserts the string `correct` does not appear in the start-attempt
response.

**Submission is one idempotent batch.** The submission key is minted **once, when the paper is
downloaded** — not at upload time. Re-sending returns the original result instead of re-grading,
which is what makes retrying over a flaky connection safe. If the upload can't go out, answers stay
flagged on disk and the client retries by itself when connectivity returns; the student is told
their work is saved, not shown an error.

**Grading happens exactly once.** `grade_attempt` runs at submit time and persists the outcome;
every later read uses `summarize_attempt`. This matters because the prediction blends *prior*
attempts — re-deriving an old result later would fold in papers taken after it and silently
rewrite history.

**Ready requires a margin, not just clearing the line.** The verdict comes from a weighted blend of
the last three attempts (60/25/15, most recent first), compared against the pass mark with an 8%
confidence band. Scoring *exactly* the pass mark returns **borderline**, not ready — telling a
student they're ready when they scraped through is the one failure mode that actually costs them
556,200 soʻm. There's a test named for this.

**Exam structure is data, not code.** Blueprints are rows: blocks, questions per block, points per
question. The DTM mandatory paper is 3 subjects × 10 questions × 1.1 points = 33, matching the
published format. Adapting to a format change is a content edit.

Each blueprint carries a `spec_note` recording what is confirmed against an official source and
what is our own placeholder — surfaced in the admin console rather than buried. **The DTM 3×10×1.1
structure is confirmed; both pass marks and the Milliy Sertifikat question count are our own
calibration and must be re-derived from published cutoffs before the verdict is trusted in
production.**

**Payme and Click are implemented properly, not stubbed.** Payme is a JSON-RPC state machine
(`CheckPerformTransaction` → `CreateTransaction` → `PerformTransaction`, plus cancel/check/
statement) with Payme's own error codes, Basic auth, the 12-hour transaction timeout, and amounts
in tiyin. Click is the two-phase Prepare/Complete flow with MD5 signature verification. Credits are
granted **only** on `PerformTransaction` / Complete, exactly once under provider retries, and a
post-perform cancel reverses them without driving the balance negative. A `mock` provider covers
local development.

**Both Uzbek scripts work.** Searchable strings carry a script-independent fold key, so `Oʻzbek`,
`O'zbek`, `Ozbek` and `Ўзбек` all match. Content is Uzbek-first with Russian via `Accept-Language`;
`Ona tili` items are Uzbek-only by design, since a Russian-track candidate sits `Rus tili` instead.

**Phone is the identity.** There is no email field anywhere. OTP codes are HMAC-hashed with a
5-minute TTL, a 5-attempt cap, a resend cooldown, and single-use consumption.

**Structured for data residency.** The March 2026 amendments relaxed blanket localization but kept
certain categories local-only. The only personal data here is a phone number and score history, and
the datastore is a single opaque `DATABASE_URL` against plain Postgres — no managed-cloud
lock-in, so relocating to an Uzbek host is a config change.

### Why this stack

Flutter + FastAPI + Postgres, as briefed. Android-dominant market (89% of internet users are
mobile-only), one codebase, and a backend a solo maintainer can actually operate.

One finding argued against it and is worth recording: **Telegram reaches 70–85% of Uzbekistan
(~25M users)** versus Instagram's 4.8M, so a Telegram Mini App would mean zero install friction and
free distribution through channels. It was not chosen because Mini Apps have weak offline support
and less timer control — the two things this product depends on most. The API is client-agnostic,
so a Mini App remains the highest-value second client.

## Monetization

Pay-per-mock-pack, not subscription. Subscription underperforms here for a sharper reason than
low ARPU: demand is **seasonal**, so students churn the moment their exam passes. Packs are priced
against the real exam fee — the 5-mock pack is 19,000 soʻm, **3.4% of one attempt** — and the app
states that ratio at the point of sale. Bulk packs sold to o'quv markazlari are the natural
B2B2C second channel.

## Test coverage

**96 backend tests + 20 Flutter tests, all passing.**

```bash
cd backend && ../.venv/bin/python -m pytest -q   # 96 passed
cd mobile  && flutter analyze && flutter test    # No issues found! / All tests passed!
```

Backend covers: OTP issue/verify/replay/expiry, credit grants and the ledger, blueprint
conformance to the published DTM format, block coverage in generated papers, the answer key never
shipping to the client, correct/incorrect/blank grading, breakdown reconciliation, idempotent
resubmission, late submission, cross-user isolation, option-belongs-to-question validation, the
paywall, repeat papers avoiding recently-seen questions, both payment providers end-to-end
including retries and refunds, bilingual output, cross-script search, and the admin console.

Flutter covers the offline contract specifically: a paper surviving a cold start intact, answers
persisting across a restart, the submission key staying stable for a paper (and rotating for a new
one), the pending-upload flag, and every network failure mode — dropped socket, **stalled
connection**, 402, 409 — mapping to the two cases the UI handles. Plus UTF-8 decoding, because
every string in this app is Uzbek Latin or Cyrillic.

## Security

A security review of this branch found three issues, all fixed with regression tests in
`backend/tests/test_security.py`:

1. **Click callback signature bypass (high).** `_expected_sign` builds an MD5 over
   `click_secret_key`, which defaults to empty. Unlike Payme's `check_auth`, the Click handler had
   no configuration guard — so with the secret unset, every signature input is attacker-supplied
   and a forged callback could grant paid credits for free. `handle()` now fails closed.
2. **Insecure defaults with no startup guard (high).** The OTP echo now defaults to **off** rather
   than on, and the app **refuses to boot** if it finds the shipped `jwt_secret`/`admin_token`, or
   the OTP echo enabled, outside development. `is_development` is an allow-list
   (`local`/`test`/`dev`/`development`), so `ENVIRONMENT=prod` fails closed instead of silently
   passing a `!= "production"` check.
3. **Callbacks not bound to their provider (medium).** Both handlers resolved orders by id alone,
   so a Click callback could settle a Payme (or dev `mock`) order. Both now verify
   `order.provider`, returning the same not-found error so nothing leaks.

## Explicitly deferred to v2

- **Growing the question bank.** 61 seeded questions is enough to serve both blueprints and no
  more. This is the real moat and the real work — bulk import, an authoring UI, AI-assisted item
  generation, and teacher contribution. Deliberately not faked with filler.
- **Re-calibrating pass marks** against published DTM cutoffs and the official Milliy Sertifikat
  subject specification.
- **Item Response Theory** for genuine difficulty calibration and adaptive papers. Today difficulty
  is an author-assigned 1–5 used only to spread a paper across the range.
- **SMS gateway** (Eskiz or Play Mobile) to replace the echoed OTP.
- **Production merchant contracts** for Payme and Click. The integrations are written against both
  published APIs but have only been exercised against our own test suite, never a sandbox.
- **Telegram Mini App** as a second client — the distribution play.
- **o'quv markazi B2B dashboard** — bulk pack allocation and cohort progress for learning centres.
- **Real admin accounts.** The console is currently a single shared static token.
- **Alembic migrations.** Schema is created with `create_all`; the Alembic dependency is in place
  for when the schema needs to migrate rather than be created.
- **iOS.** Android-first is the correct order for this market.
- **Widget-level UI tests.** The Flutter suite covers the offline contract and the API client;
  the screens themselves are analyzer-clean but not yet driven by widget tests.
- Video lessons, live tutoring, social/leaderboards — the things every other edtech leads with, and
  none of which answer "am I ready?"

## Configuration

All settings are `TAYYOR_`-prefixed environment variables (see `backend/app/config.py`).

| Variable | Default | Notes |
|---|---|---|
| `TAYYOR_DATABASE_URL` | `sqlite:///./tayyor.db` | Use `postgresql+psycopg://…` in deployment |
| `TAYYOR_ENVIRONMENT` | `local` | Allow-list: `local`/`test`/`dev`/`development`. Anything else is a deployment and enforces the startup guard |
| `TAYYOR_JWT_SECRET` | dev value | **Must** be set in deployment |
| `TAYYOR_ADMIN_TOKEN` | `dev-admin-token` | **Must** be set in deployment |
| `TAYYOR_OTP_DEBUG_ECHO` | `false` | Echoes live OTPs in the API response. Development only |
| `TAYYOR_PAYME_MERCHANT_ID` / `TAYYOR_PAYME_KEY` | empty | Checkout 503s until set |
| `TAYYOR_CLICK_SERVICE_ID` / `TAYYOR_CLICK_MERCHANT_ID` / `TAYYOR_CLICK_SECRET_KEY` | empty | Same |

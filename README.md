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
  app/thresholds.py                                  — every official DTM/UzBMB figure, cited
  migrations/                                        — Alembic; `alembic check` guards drift
  content/                                           — bulk-import batches for the question bank
mobile/      Flutter (Android-first)                  — student client, offline-tolerant
docs/RESEARCH.md                                      — Phase 1 market research
docs/DEPLOYMENT.md                                    — how to actually ship this
.github/workflows/ci.yml                              — pytest + flutter analyze/test on every push
```

## Quick start

```bash
# Backend
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

The database is created and seeded on first boot (3 subjects, 11 topics, 61 questions,
3 exam blueprints, 3 packs). Then:

- **API docs** — http://localhost:8000/docs
- **Operator console** — http://localhost:8000/admin (header `X-Admin-Token: dev-admin-token`)
- **Health** — http://localhost:8000/health

```bash
# Tests — 156 of them, no network or external services required
cd backend && ../.venv/bin/python -m pytest -q
```

```bash
# Or the Postgres-backed stack the deployment actually uses
docker compose up --build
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
question. Adapting to a format change is a content edit, not a deploy.

**Every threshold traces to a published source.** They live in `app/thresholds.py` with the URL
they came from, and `tests/test_thresholds.py` pins each one so a change has to be justified in
review:

| | Official figure | Source |
|---|---|---|
| DTM full paper | 90 questions, **189 points**, 180 min — 3 mandatory × 10 × 1.1 (33) + specialty 1 × 30 × 3.1 (93) + specialty 2 × 30 × 2.1 (63) | infoedu.uz, uzexam.uz |
| DTM admission | grant **68.0** (36%), contract **56.7** (30%), unchanged for 2026/27 | oliygoh.uz |
| Milliy Sertifikat | scored out of **100**; A+ 70+, A 65–69.9, B+ 60–64.9, B 55–59.9, C+ 50–54.9, C 46–49.9; **below 46.0 no certificate is issued**; an A or better awards maximum DTM points for the subject | oliygoh.uz, uzbmb.uz |

Two consequences worth stating plainly. The Milliy Sertifikat pass mark is **46.0 out of 100** —
the point below which the 556,200 soʻm buys nothing at all, which is precisely the outcome this
product exists to prevent — and the result now reports the **certificate level** (A+ … C), because
that, not the raw score, is what decides whether a candidate gets maximum DTM points. And the
mandatory-block paper has **no official pass mark at all**: DTM publishes thresholds for the whole
189-point exam only, so its 11.87 is explicitly the block's pro-rata share of the 68.0 grant
threshold, labelled as derived in the blueprint's `spec_note` and shown in the operator console.

The full 189-point DTM blueprint is seeded but **inactive**, because the bank cannot yet fill two
30-question specialty blocks. That is deliberate: the operator console and `python -m app.cli bank`
both report it as blocked, so the content gap is visible work rather than a silent omission.

**Payme and Click are implemented properly, not stubbed.** Payme is a JSON-RPC state machine
(`CheckPerformTransaction` → `CreateTransaction` → `PerformTransaction`, plus cancel/check/
statement) with Payme's own error codes, Basic auth, the 12-hour transaction timeout, and amounts
in tiyin. Click is the two-phase Prepare/Complete flow with MD5 signature verification. Credits are
granted **only** on `PerformTransaction` / Complete, exactly once under provider retries, and a
post-perform cancel reverses them without driving the balance negative. A `mock` provider covers
local development.

Both were re-checked line by line against the providers' published specs, which turned up two real
deviations, now fixed: a malformed JSON body was answered with `-32300` (Payme reserves that for
"method is not POST"; a parse failure is `-32700`), and `CheckPerformTransaction` returned `-31008`
for a non-payable order, which the spec's per-method table does not permit — it takes `-31001` or
the `-31050..-31099` account range, with `data` naming the offending field. Click's MD5
concatenation and error codes matched Click's own reference implementation.

**Both Uzbek scripts work.** Searchable strings carry a script-independent fold key, so `Oʻzbek`,
`O'zbek`, `Ozbek` and `Ўзбек` all match. Content is Uzbek-first with Russian via `Accept-Language`;
`Ona tili` items are Uzbek-only by design, since a Russian-track candidate sits `Rus tili` instead.

**Phone is the identity.** There is no email field anywhere. OTP codes are HMAC-hashed with a
5-minute TTL, a 5-attempt cap, a resend cooldown, and single-use consumption.

Those are all per-phone, which does nothing about one caller cycling through many numbers — the
shape of abuse that turns `/auth/request-otp` into an SMS-pumping bill the moment a real gateway is
connected. `app/ratelimit.py` adds a per-IP ceiling on both OTP endpoints. `X-Forwarded-For` is
honoured **only** when the deployment declares it sits behind a proxy, since trusting it otherwise
lets any caller forge a fresh identity per request. Limits are set generously because Uzbek mobile
networks are heavily CGNAT'd — one IP legitimately fronts many real students. It is in-process, so
with N workers the effective limit is N × the configured one; moving it onto Redis is a matter of
reimplementing `hit()`.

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

**156 backend tests + 32 Flutter tests, all passing.** CI runs both on every push and pull request
(`.github/workflows/ci.yml`); `flutter analyze` runs with `--fatal-infos --fatal-warnings`.

```bash
cd backend && ../.venv/bin/python -m pytest -q                    # 156 passed
cd mobile  && flutter analyze --fatal-infos && flutter test       # clean / 32 passed
```

Backend covers: OTP issue/verify/replay/expiry and per-IP throttling, credit grants and the ledger,
every official threshold pinned to its source, blueprint conformance to the published DTM format,
block coverage in generated papers, the answer key never shipping to the client,
correct/incorrect/blank grading, certificate-level banding, breakdown reconciliation, idempotent
resubmission, late submission, cross-user isolation, option-belongs-to-question validation, the
paywall, repeat papers avoiding recently-seen questions, both payment providers end-to-end
including retries and refunds, bulk import validation and atomicity, Alembic drift and
reversibility, bilingual output, cross-script search, and the admin console.

Flutter covers the offline contract — a paper surviving a cold start, answers persisting across a
restart, the submission key staying stable per paper, the pending-upload flag — plus every network
failure mode (dropped socket, stalled connection, 402, 409) mapping to the two cases the UI
handles, UTF-8 decoding of Uzbek and Cyrillic text, and widget-level checks that a borderline
result is never dressed up as a pass.

## Operator tooling

```bash
python -m app.cli bank                                     # coverage per subject and blueprint
python -m app.cli import-questions batch.json              # validate only (dry run)
python -m app.cli import-questions batch.json --commit     # write
```

Growing the question bank is the project's real workload, so it has a real door rather than a
spec. Validation is separate from writing and **dry-run is the default**: an ungradeable item — two
correct answers, none, an unknown topic, a duplicate stem — is rejected before anything is
committed, and a batch containing any error writes nothing at all. Re-running a file is a no-op,
which makes AI-drafted batches safe to iterate on: generate, run the dry run, have a teacher fix
what it flags, commit. Duplicate detection uses the same script-independent fold key as search, so
`Oʻzbek` and `O'zbek` collapse to one question. Format and an example: `backend/content/`.

## Explicitly deferred to v2

- **Provider sandbox validation.** *The one item on this list that should block a launch.* Both
  integrations have now been verified against the providers' published specs (two Payme deviations
  found and fixed) and are covered end-to-end by tests, but they have **never touched a Payme or
  Click sandbox**, because obtaining merchant credentials requires a registered Uzbek legal entity
  with an INN/STIR, a bank account and a signed contract — not something obtainable from here. Run
  the full Prepare → Complete → retry → cancel flow on each rail and reconcile against `/orders`
  and `credit_ledger` before taking a soʻm from a student.
- **Growing the question bank.** 61 seeded questions serve the two active blueprints and no more;
  the full 189-point DTM paper needs two 30-question specialty subjects and stays inactive until
  then. The importer above is the mechanism; the content is the work.
- **Re-calibrating the derived pass mark.** The official figures are now in place and cited. The one
  remaining derived number is the mandatory block's 11.87 pro-rata share — replace it if UzBMB ever
  publishes a block-level threshold.
- **Item Response Theory** for genuine difficulty calibration and adaptive papers. Today difficulty
  is an author-assigned 1–5 used only to spread a paper across the range.
- **SMS gateway** (Eskiz or Play Mobile) to replace the echoed OTP. The per-IP limiter exists
  precisely so this can be connected without opening a cost centre.
- **Redis-backed rate limiting**, needed before running more than one worker.
- **Telegram Mini App** as a second client — the distribution play.
- **o'quv markazi B2B dashboard** — bulk pack allocation and cohort progress for learning centres.
- **Real admin accounts.** The console is currently a single shared static token.
- **iOS.** Android-first is the correct order for this market.
- **Integration tests against Postgres.** The suite runs on SQLite; `docker compose` gives the
  Postgres path but CI does not yet exercise it.
- Video lessons, live tutoring, social/leaderboards — the things every other edtech leads with, and
  none of which answer "am I ready?"

## Licensing

There is deliberately **no LICENSE file**, which under copyright law means all rights reserved —
the right default for a commercial startup. Add one only if you intend to open-source this; note
that `docs/RESEARCH.md` cites third-party sources whose figures are facts, not licensed content.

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
| `TAYYOR_CLICK_SERVICE_ID` / `TAYYOR_CLICK_MERCHANT_ID` / `TAYYOR_CLICK_SECRET_KEY` | empty | Same. The callback also fails closed without the secret |
| `TAYYOR_OTP_REQUESTS_PER_IP` / `TAYYOR_OTP_REQUESTS_WINDOW_SECONDS` | `20` / `3600` | Per-IP OTP ceiling |
| `TAYYOR_TRUST_FORWARDED_FOR` | `false` | Enable only behind a proxy you control that sets `X-Forwarded-For` |

Full deployment instructions — secrets, migrations, callback URLs, data residency — are in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

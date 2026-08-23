# Deploying Tayyor

Written for the case this project is actually built for: one person deploying
a single backend that Uzbek students hit from Android phones.

---

## 1. What has to be true before you start

The app **refuses to boot** if any of these are still development values while
`TAYYOR_ENVIRONMENT` is anything other than `local`/`test`/`dev`/`development`
(see `app/config.py`, `unsafe_settings()`):

| Variable | Why it blocks startup |
|---|---|
| `TAYYOR_JWT_SECRET` | The default is published in this repo. Anyone holding it can forge a token for **any** user. |
| `TAYYOR_ADMIN_TOKEN` | Same — it would open the operator console. |
| `TAYYOR_OTP_DEBUG_ECHO` | Returns live OTP codes in the API response, handing over any account by phone number alone. |

Generate the two secrets with something like:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The environment name is checked against an **allow-list**, not against the
literal string `production` — so `ENVIRONMENT=prod`, `staging`, or a typo all
count as a real deployment and enforce the guard. That is deliberate: failing
closed on a typo is the whole point.

## 2. Environment

```bash
TAYYOR_ENVIRONMENT=production
TAYYOR_DATABASE_URL=postgresql+psycopg://user:password@host:5432/tayyor
TAYYOR_JWT_SECRET=<48+ random bytes>
TAYYOR_ADMIN_TOKEN=<48+ random bytes>
TAYYOR_OTP_DEBUG_ECHO=false

# Payment rails — checkout returns 503 for a provider until it is configured,
# and the Click callback fails closed without its secret.
TAYYOR_PAYME_MERCHANT_ID=...
TAYYOR_PAYME_KEY=...
TAYYOR_CLICK_SERVICE_ID=...
TAYYOR_CLICK_MERCHANT_ID=...
TAYYOR_CLICK_SECRET_KEY=...

# Set to true ONLY if a reverse proxy you control sets X-Forwarded-For.
# Trusting it otherwise lets any caller forge a fresh identity per request and
# walk straight through the OTP rate limiter.
TAYYOR_TRUST_FORWARDED_FOR=true
```

Secrets should come from the host's secret store (systemd `EnvironmentFile`
with `0600`, Docker/Compose secrets, or your cloud's parameter store) — not
from a `.env` committed anywhere. `backend/.env.example` documents the shape,
never the values.

## 3. Run it

```bash
docker compose up --build          # local Postgres-backed stack
```

Or build the image directly:

```bash
docker build -t tayyor-api ./backend
docker run --rm -p 8000:8000 --env-file /etc/tayyor/env tayyor-api
```

The container runs as a non-root user, exposes `/health` for the healthcheck,
and starts with `alembic upgrade head` — a no-op when the schema is already
current, so restarts are safe.

## 4. Database and migrations

Local development uses SQLite; **deploy on Postgres**. The URL is a single
opaque setting, which is what keeps a move onto Uzbek-hosted infrastructure a
config change rather than a rewrite (see the data-residency note in the
README).

```bash
alembic upgrade head          # apply
alembic downgrade -1          # roll back one revision
alembic revision --autogenerate -m "what changed"
alembic check                 # fails if models and migrations have diverged
```

`Base.metadata.create_all()` still runs on startup, which is fine for a fresh
database and a no-op afterwards, but **migrations are the source of truth** for
anything with real data in it. `tests/test_migrations.py` fails the build if
the two ever disagree.

Back up before every migration:

```bash
pg_dump --format=custom --file=tayyor-$(date +%F).dump "$TAYYOR_DATABASE_URL"
```

## 5. Payment callbacks

Both providers push to endpoints that must be reachable over **HTTPS** from
the public internet:

| Provider | Endpoint | Auth |
|---|---|---|
| Payme | `POST /payments/payme` | Basic, login `Paycom`, password = `TAYYOR_PAYME_KEY` |
| Click | `POST /payments/click` | MD5 `sign_string` over `TAYYOR_CLICK_SECRET_KEY` |

Register these URLs in each provider's merchant cabinet. Both fail closed when
their secret is unset, so a half-configured deployment refuses payments rather
than granting free credits.

**These integrations have never been exercised against a provider sandbox** —
see the README's deferred list. Settle a real low-value transaction on each
rail and reconcile it against `/orders` and the `credit_ledger` table before
opening payments to students.

## 6. Data residency

The only personal data stored is a phone number and score history. The March
2026 amendments to the Personal Data law relaxed blanket localisation but kept
certain categories local-only. Nothing here needs a managed cloud service, so
if residency becomes a requirement, host Postgres in Uzbekistan and change
`TAYYOR_DATABASE_URL`.

## 7. Operating notes

- **Rate limiting is in-process.** With N workers the effective OTP limit is
  N × the configured one. Run a single worker, or move `app/ratelimit.py` onto
  a shared Redis counter, before scaling out. This matters most once a real SMS
  gateway is connected and each request costs money.
- **The operator console** is at `/admin` behind the `X-Admin-Token` header. It
  reports question-bank coverage and flags any blueprint the bank is too thin
  to serve — check it after every content import.
- **CORS** is open in development and closed in a deployment. Add your own
  origins in `app/main.py` if a web client is ever added.

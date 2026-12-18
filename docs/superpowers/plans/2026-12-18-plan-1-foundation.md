# Plan 1 — Foundation (backend) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A running local backend where an admin invites a person, that person signs up (email or Google), verifies, logs in securely, stores encrypted API keys, and sees their own activity, notifications and live events — the base every later plan builds on.

**Architecture:** One Python package `app` (FastAPI API + Dramatiq worker + scheduler entrypoints) under `apps/api`, backed by Postgres, Redis, MinIO and Mailpit started by Docker Compose. Every user-owned table carries `user_id` and is read only through user-scoped repositories. Outside services are reached only through `app/adapters/*`.

**Tech Stack:** Python 3.12 (via uv), FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2 (async, asyncpg), Alembic, argon2-cffi, cryptography (AES-GCM), pyotp, Authlib (Google OAuth), Dramatiq[redis], redis-py (asyncio), aiosmtplib, LiteLLM, httpx, pytest + pytest-asyncio.

**Spec:** [docs/superpowers/specs/2026-12-18-foundation-and-referrals-design.md](../specs/2026-12-18-foundation-and-referrals-design.md) (parent: [docs/SRS.md](../../SRS.md))

## Release 1 plan sequence

This is plan 1 of 6. Each later plan is written when the previous one is done, against the real code.

| Plan | Delivers |
|---|---|
| **1. Foundation (this)** | Repo, infra, auth + invites, admin, key vault, activity log, notifications, live events, workers |
| 2. LinkedIn connection & safety | `LinkedInAdapter` (Voyager → Browser fallback), remote noVNC login, cookie paste, proxy binding, limiter, warm-up, circuit breaker, health checks, kill switches |
| 3. Jobs & resumes | Resume upload/parse, job preferences, JobSpy collection (India defaults), de-dup, fastembed matching |
| 4. People & emails | StaffSpy discovery, contacts, email waterfall (LinkedIn → GitHub → pattern+Reacher → SignalHire → Tomba/Apollo/Hunter), SignalHire webhook |
| 5. Outreach & inbox | Mailbox (SMTP/IMAP), campaigns, sequence engine, drafts & approvals, sending through limiter, inbox sync, reply classification, suppression |
| 6. Web app | Mockups via `frontend-design` (owner approves) → Next.js app for every screen in design §5.8 |

## Prerequisites (once per machine)

- Docker Desktop installed and running (`docker compose version` prints a version). **Not installed on the dev machine at plan time.**
- `uv` ≥ 0.11 (present). Python 3.12 via `uv python install 3.12`.
- Git (present).

## Global Constraints

- Python package name is `app`, located at `apps/api/src/app/`. Python `>=3.12,<3.13`.
- All API routes are under `/api`. JSON in and out. Errors as `{"error": {"code": "<snake_case>", "message": "<plain sentence>"}}`.
- Every user-owned table has `user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE`.
- Primary keys are UUIDv4. Timestamps are `timestamptz`, UTC.
- Secrets (passwords, tokens, API keys) never appear in logs, error messages or API responses. Stored tokens (sessions, invites, verification, reset) are stored as SHA-256 hashes only.
- Passwords: Argon2id; minimum 10 characters.
- Sign-up requires a valid invite (design §4.3, §5.4). Roles are exactly `user` and `admin`.
- Session cookie `sid`: `HttpOnly`, `Secure` (except when `APP_ENV=dev`), `SameSite=Lax`, 30-day lifetime, sliding.
- CSRF: double-submit — cookie `csrf_token` (not HttpOnly) must equal header `X-CSRF-Token` on every non-GET request except `/api/auth/login`, `/api/auth/signup`, `/api/auth/password-reset/*`, `/api/auth/google/*`, `/api/auth/verify-email`.
- Password reset links expire in 30 minutes, single use. Email-verification links expire in 24 hours. Invite links: single use, optional expiry.
- Secret encryption: AES-256-GCM envelope encryption; master key from env `MASTER_KEY` (32 bytes, base64). App refuses to start if it is missing or not 32 bytes.
- Default time zone for new users: `Asia/Kolkata`; default working hours `09:30`–`19:00`.
- Platform emails go through SMTP configured by env (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`); dev uses Mailpit (`localhost:1025`, UI `localhost:8025`).
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never commit `.claude/` or `.env`.

## Review Focus

1. **The same invite link used twice at the same moment** → exactly one sign-up succeeds; the other gets `invite_invalid`. (Task 5)
2. **Email typed with different case or spaces** (`" Asha@Gmail.com "` vs `asha@gmail.com`) → treated as the same account for sign-up, login, reset and invites. (Task 4)
3. **A user is suspended or deleted while logged in** → their very next request gets 401; their live-event stream closes. (Task 10, Task 12)
4. **`MASTER_KEY` changed or wrong** → decrypting fails with a clear `vault_key_mismatch` error, never returns garbage, and the app does not start with a malformed key. (Task 3)
5. **A background job runs for a user who was deleted meanwhile** → the job ends quietly without error or writes. (Task 14)

---

## File structure

```
apps/api/
  pyproject.toml
  alembic.ini
  migrations/                     Alembic env + versions
  src/app/
    main.py                       FastAPI app factory, router wiring, error handlers
    core/config.py                Settings (pydantic-settings)
    core/clock.py                 now() — the only time source (testable)
    core/db.py                    async engine, session dependency, Base
    core/errors.py                AppError + handlers
    core/security.py              password hashing, token generation/hashing
    core/crypto.py                envelope encryption
    core/redis.py                 redis client dependency
    core/ratelimit.py             Redis fixed-window limiter
    core/scoped.py                UserScopedRepo base
    core/mailer.py                platform email sending
    users/models.py, users/repo.py
    auth/router.py, auth/service.py, auth/sessions.py, auth/deps.py, auth/csrf.py, auth/totp.py, auth/google.py
    invites/models.py, invites/service.py
    admin/router.py, admin/service.py, admin/settings.py, admin/cli.py
    vault/models.py, vault/service.py, vault/router.py, vault/testers.py
    adapters/llm.py
    activity/models.py, activity/service.py, activity/router.py
    notifications/models.py, notifications/service.py, notifications/router.py
    events/bus.py, events/router.py
    account/router.py, account/service.py      consent, export, delete
    worker/broker.py, worker/tasks.py, worker/scheduler.py
  tests/
    conftest.py                   test DB, client, factories, fake mailer, fake redis cleanup
    ...one test file per module, mirroring src/app
infra/
  docker-compose.yml
  .env.example
```

---

### Task 1: Repo skeleton, infra and health check

**Files:**
- Create: `infra/docker-compose.yml`, `infra/.env.example`, `apps/api/pyproject.toml`, `apps/api/src/app/__init__.py`, `apps/api/src/app/main.py`, `apps/api/src/app/core/config.py`, `apps/api/tests/conftest.py`, `apps/api/tests/test_health.py`, `README.md`

**Interfaces:**
- Produces: `app.main.create_app() -> FastAPI`; `app.core.config.Settings` with fields `app_env: Literal["dev","test","prod"]`, `database_url: str`, `redis_url: str`, `master_key: str`, `smtp_host/port/user/password/from_`, `public_base_url: str`, `google_client_id: str | None`, `google_client_secret: str | None`; `get_settings() -> Settings` (cached).

- [ ] **Step 1: Write `infra/docker-compose.yml`** with services `postgres` (image `pgvector/pgvector:pg16`, db `app`, port 5432, plus init creating `app_test`), `redis` (`redis:7`, 6379), `minio` (9000/9001), `mailpit` (`axllent/mailpit`, 1025/8025). Named volumes under `data/` are git-ignored.
- [ ] **Step 2: Write `infra/.env.example`** with every `Settings` field and a comment on how to generate `MASTER_KEY` (`python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`).
- [ ] **Step 3: Create `apps/api/pyproject.toml`** (uv project, `requires-python = ">=3.12,<3.13"`, src layout, dependencies listed in Tech Stack pinned with `==` to the versions `uv add` resolves today; dev group: pytest, pytest-asyncio, httpx, ruff, time-machine). Run `uv sync`.
- [ ] **Step 4: Write the failing test**

```python
# tests/test_health.py
async def test_health_reports_ok(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok", "redis": "ok"}
```

`conftest.py` provides `client` = `httpx.AsyncClient(transport=ASGITransport(create_app()), base_url="http://test")` with `APP_ENV=test` and `DATABASE_URL` pointing at `app_test`, and `freeze_time` (a `time_machine` traveller fixture; tests call `freeze_time.shift(timedelta(...))`). Code under test reads time only through `app.core.clock.now() -> datetime` (UTC), created in this task, so DB defaults never decide expiry logic.

- [ ] **Step 5: Run** `docker compose -f infra/docker-compose.yml up -d` then `uv run pytest tests/test_health.py -v` → FAIL (no route).
- [ ] **Step 6: Implement** `create_app()` and `GET /api/health` that runs `SELECT 1` and Redis `PING`.
- [ ] **Step 7: Run** the test → PASS. Add a README section "Run locally" with the two commands above plus `uv run uvicorn app.main:create_app --factory --reload`.
- [ ] **Step 8: Commit** `feat(api): project skeleton, local infra, health check`.

---

### Task 2: Database base, migrations, errors and user-scoped repositories

**Files:**
- Create: `core/db.py`, `core/errors.py`, `core/scoped.py`, `alembic.ini`, `migrations/env.py`, `tests/core/test_scoped.py`, `tests/core/test_errors.py`

**Interfaces:**
- Produces:
  - `app.core.db.Base` (DeclarativeBase with UUID pk mixin `IdMixin` and `TimestampMixin` giving `created_at`, `updated_at`); `get_session() -> AsyncIterator[AsyncSession]` FastAPI dependency.
  - `app.core.errors.AppError(code: str, message: str, status: int = 400)`; handler renders the global error shape.
  - `app.core.scoped.UserScopedRepo[T]` — constructor `(session: AsyncSession, user_id: UUID)`; methods `get(id) -> T | None`, `list(**filters) -> list[T]`, `add(obj: T) -> T` (sets `obj.user_id`), `delete(id) -> bool`. Every query adds `WHERE user_id = :user_id`.
- Test fixtures: conftest runs `alembic upgrade head` once per session on `app_test` and wraps each test in a transaction rolled back at the end.

- [ ] **Step 1: Write failing tests**

```python
async def test_scoped_repo_never_returns_other_users_rows(db, make_user, Thing):
    a, b = await make_user(), await make_user()
    t = await UserScopedRepo[Thing](db, a.id).add(Thing(name="x"))
    assert await UserScopedRepo[Thing](db, b.id).get(t.id) is None
    assert await UserScopedRepo[Thing](db, b.id).list() == []
    assert await UserScopedRepo[Thing](db, b.id).delete(t.id) is False

async def test_app_error_renders_standard_shape(client_with_failing_route):
    r = await client_with_failing_route.get("/boom")
    assert r.status_code == 409
    assert r.json() == {"error": {"code": "conflict_thing", "message": "Thing already exists."}}
```
(`Thing` is a test-only model defined in the test module.)

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the three modules and Alembic env (async, autogenerate from `Base.metadata`). Unhandled exceptions render `{"error":{"code":"internal_error","message":"Something went wrong. Try again."}}` with status 500 and are logged without request bodies.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(api): db base, migrations, error shape, user-scoped repos`.

---

### Task 3: Envelope encryption

**Files:**
- Create: `core/crypto.py`, `tests/core/test_crypto.py`
- Modify: `core/config.py` (validate `MASTER_KEY`)

**Interfaces:**
- Produces: `EncryptedBlob` (frozen dataclass: `ciphertext: bytes`, `nonce: bytes`, `wrapped_dek: bytes`, `dek_nonce: bytes`, `key_version: int`); `encrypt_secret(plaintext: str, master_key: bytes, key_version: int = 1) -> EncryptedBlob`; `decrypt_secret(blob: EncryptedBlob, master_key: bytes) -> str` raises `AppError("vault_key_mismatch", "Stored secrets can't be read with the current master key.", 500)` on auth-tag failure; `rewrap(blob, old_key, new_key, new_version) -> EncryptedBlob`.

- [ ] **Step 1: Write failing tests**

```python
def test_round_trip(): assert decrypt_secret(encrypt_secret("sk-abc", K1), K1) == "sk-abc"
def test_each_encryption_uses_fresh_nonce_and_dek():
    a, b = encrypt_secret("same", K1), encrypt_secret("same", K1)
    assert a.ciphertext != b.ciphertext and a.wrapped_dek != b.wrapped_dek
def test_wrong_master_key_raises_vault_key_mismatch():
    with pytest.raises(AppError) as e: decrypt_secret(encrypt_secret("x", K1), K2)
    assert e.value.code == "vault_key_mismatch"
def test_rewrap_keeps_plaintext(): assert decrypt_secret(rewrap(encrypt_secret("x", K1), K1, K2, 2), K2) == "x"
def test_settings_reject_short_master_key(monkeypatch):
    monkeypatch.setenv("MASTER_KEY", base64.b64encode(b"short").decode())
    with pytest.raises(ValidationError): Settings()
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with `cryptography.hazmat.primitives.ciphers.aead.AESGCM`, 12-byte nonces, 32-byte DEKs.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(api): AES-GCM envelope encryption for secrets`.

---

### Task 4: Users, password hashing and tokens

**Files:**
- Create: `core/security.py`, `users/models.py`, `users/repo.py`, migration `0001_users`, `tests/users/test_users.py`, `tests/core/test_security.py`

**Interfaces:**
- Produces:
  - `User` model: `id`, `email` (citext-like: stored normalised, unique), `password_hash: str | None` (null for Google-only), `name`, `role: Literal["user","admin"]` default `user`, `status: Literal["active","suspended"]`, `email_verified_at`, `consent_accepted_at`, `timezone` default `Asia/Kolkata`, `work_start` `09:30`, `work_end` `19:00`, `totp_secret: EncryptedBlob | None` (stored as JSONB), `failed_logins: int`, `locked_until`.
  - `normalize_email(raw: str) -> str` (strip + lowercase).
  - `hash_password(p: str) -> str`, `verify_password(p: str, h: str) -> bool` (Argon2id); `validate_password(p: str) -> None` raises `AppError("weak_password","Use at least 10 characters.")`.
  - `new_token() -> str` (32 random bytes, urlsafe), `hash_token(t: str) -> str` (SHA-256 hex).
  - `UserRepo(session)`: `by_email(email) -> User | None` (normalises), `by_id(id)`, `create(email, password_hash, name, role="user") -> User` (raises `AppError("email_taken","An account with this email already exists.",409)`).

- [ ] **Step 1: Write failing tests**

```python
def test_normalize_email(): assert normalize_email("  Asha@Gmail.COM ") == "asha@gmail.com"
async def test_by_email_ignores_case_and_spaces(db):
    await UserRepo(db).create("asha@gmail.com", hash_password("x"*10), "Asha")
    assert (await UserRepo(db).by_email(" ASHA@gmail.com ")) is not None
async def test_duplicate_email_any_case_rejected(db):
    await UserRepo(db).create("a@b.com", None, "A")
    with pytest.raises(AppError) as e: await UserRepo(db).create("A@B.com", None, "A2")
    assert e.value.code == "email_taken"
def test_password_round_trip_and_policy():
    assert verify_password("correct horse", hash_password("correct horse"))
    with pytest.raises(AppError): validate_password("short")
def test_hash_token_is_stable_and_not_identity():
    t = new_token(); assert hash_token(t) == hash_token(t) != t
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** + migration. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(api): users, password hashing, token helpers`.

---

### Task 5: Invites, sign-up, platform mailer and email verification

**Files:**
- Create: `invites/models.py`, `invites/service.py`, `core/mailer.py`, `auth/service.py`, `auth/router.py`, migration `0002_invites_tokens`, `tests/auth/test_signup.py`, `tests/invites/test_invites.py`

**Interfaces:**
- Consumes: Task 4 (`UserRepo`, `hash_password`, `validate_password`, `new_token`, `hash_token`, `normalize_email`).
- Produces:
  - `Invite` model: `id`, `token_hash`, `created_by` (admin user id), `email: str | None` (if set, only that email may use it), `note`, `expires_at: datetime | None`, `used_by`, `used_at`, `revoked_at`.
  - `InviteService(session)`: `create(created_by: UUID, email: str | None, note: str | None, expires_at: datetime | None) -> tuple[Invite, str]` (returns raw token once); `consume(raw_token: str, email: str, user_id: UUID) -> None` — atomic `UPDATE invites SET used_by=…, used_at=now() WHERE token_hash=… AND used_at IS NULL AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > now()) AND (email IS NULL OR email = :email) RETURNING id`; no row → `AppError("invite_invalid","This invite link is invalid, used or expired.",400)`; `revoke(id)`.
  - `EmailToken` model (shared by verification and reset): `id`, `user_id`, `purpose: Literal["verify","reset"]`, `token_hash`, `expires_at`, `used_at`.
  - `Mailer` protocol: `async send(to: str, subject: str, text: str) -> None`; `SmtpMailer` (aiosmtplib) and `FakeMailer` (test fixture collecting `sent: list`).
  - Routes: `POST /api/auth/signup {invite_token, email, password, name}` → 201 `{"user": {...}}` and sends a verification email containing `{public_base_url}/verify-email?token=…`; `POST /api/auth/verify-email {token}` → 200.
  - Sign-up creates the user and consumes the invite **in one transaction**.

- [ ] **Step 1: Write failing tests**

```python
async def test_signup_with_valid_invite_creates_user_and_sends_verification(client, admin_invite, mailer):
    r = await client.post("/api/auth/signup", json={"invite_token": admin_invite, "email": "Ravi@x.in", "password": "longenough1", "name": "Ravi"})
    assert r.status_code == 201 and r.json()["user"]["email"] == "ravi@x.in"
    assert mailer.sent[-1].to == "ravi@x.in" and "/verify-email?token=" in mailer.sent[-1].text
async def test_signup_without_invite_rejected(client): ...  # invite_token="nope" → 400 invite_invalid
async def test_invite_bound_to_email_rejects_other_email(client, make_invite): ...  # 400 invite_invalid, no user created
async def test_expired_or_revoked_invite_rejected(client, make_invite): ...
async def test_same_invite_used_concurrently_only_one_succeeds(client, admin_invite):
    rs = await asyncio.gather(*[client.post("/api/auth/signup", json={"invite_token": admin_invite, "email": f"u{i}@x.in", "password": "longenough1", "name": "U"}) for i in range(2)])
    assert sorted(r.status_code for r in rs) == [201, 400]
async def test_verify_email_sets_verified_and_token_single_use(client, signed_up_user, mailer): ...  # second use → 400 token_invalid
async def test_verification_token_expires_after_24h(client, signed_up_user, freeze_time): ...
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(api): invite-only sign-up with email verification`.

---

### Task 6: Login, sessions, CSRF, rate limiting and lockout

**Files:**
- Create: `auth/sessions.py`, `auth/deps.py`, `auth/csrf.py`, `core/redis.py`, `core/ratelimit.py`, migration `0003_sessions`, `tests/auth/test_login.py`, `tests/auth/test_csrf.py`
- Modify: `auth/router.py`

**Interfaces:**
- Produces:
  - `Session` model: `id`, `user_id`, `token_hash`, `created_at`, `last_seen_at`, `expires_at`, `user_agent`, `ip`.
  - `SessionService(session)`: `create(user_id, user_agent, ip) -> str` (raw token), `resolve(raw) -> User | None` (slides `expires_at` to now+30d at most once per hour; returns None if expired, user suspended or deleted), `revoke(raw)`, `revoke_all(user_id, except_raw: str | None = None)`.
  - `current_user` dependency → `User` or `AppError("not_authenticated","Sign in to continue.",401)`; `require_admin` → 403 `forbidden`.
  - `RateLimiter(redis).hit(key: str, limit: int, window_s: int) -> bool`.
  - Routes: `POST /api/auth/login {email, password, totp_code?}` → sets `sid` + `csrf_token` cookies, 200 `{"user":…}`; `POST /api/auth/logout`; `POST /api/auth/logout-all`; `GET /api/auth/me`.
  - Rules: unverified email can log in (needed to finish onboarding) but `me` reports `email_verified: false`. 5 failed passwords for one account within 15 min → `locked_until = now+15min`, response `AppError("account_locked","Too many attempts. Try again in 15 minutes.",429)`. 10 login attempts per IP per minute → 429 `rate_limited`. Wrong email and wrong password return the same `invalid_credentials` error.

- [ ] **Step 1: Write failing tests**

```python
async def test_login_sets_httponly_session_and_csrf_cookie(client, user_pw):
    r = await client.post("/api/auth/login", json={"email": user_pw.email, "password": user_pw.password})
    assert r.status_code == 200
    assert "httponly" in r.headers.get_list("set-cookie")[0].lower()
    assert "csrf_token" in client.cookies
async def test_wrong_email_and_wrong_password_look_identical(client, user_pw): ...
async def test_five_failures_lock_account_for_15_minutes(client, user_pw, freeze_time): ...
async def test_ip_rate_limit_after_10_attempts(client): ...
async def test_post_without_csrf_header_rejected(authed_client):
    authed_client.headers.pop("X-CSRF-Token", None)
    assert (await authed_client.post("/api/auth/logout")).json()["error"]["code"] == "csrf_failed"
async def test_logout_all_revokes_other_sessions(client_factory, user_pw): ...
async def test_suspended_user_session_rejected_on_next_request(authed_client, db, user):
    user.status = "suspended"; await db.flush()
    assert (await authed_client.get("/api/auth/me")).status_code == 401
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(api): login, cookie sessions, CSRF, rate limiting and lockout`.

---

### Task 7: Password reset

**Files:**
- Modify: `auth/service.py`, `auth/router.py`
- Create: `tests/auth/test_reset.py`

**Interfaces:**
- Consumes: `EmailToken` (Task 5), `SessionService.revoke_all` (Task 6).
- Produces: `POST /api/auth/password-reset/request {email}` → always 202 (no account enumeration), sends link `{public_base_url}/reset-password?token=…` if the account exists; `POST /api/auth/password-reset/confirm {token, password}` → 200, sets password, marks token used, revokes all sessions, clears lockout.

- [ ] **Step 1: Write failing tests**: `test_request_returns_202_for_unknown_email_and_sends_nothing`; `test_confirm_changes_password_and_revokes_sessions`; `test_token_single_use`; `test_token_expires_after_30_minutes`; `test_weak_new_password_rejected`.
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS.
- [ ] **Step 5: Commit** `feat(api): password reset by email`.

---

### Task 8: Two-factor authentication (TOTP)

**Files:**
- Create: `auth/totp.py`, `tests/auth/test_totp.py`
- Modify: `auth/router.py`, `auth/service.py` (login)

**Interfaces:**
- Consumes: `encrypt_secret`/`decrypt_secret` (Task 3), `current_user` (Task 6).
- Produces: `POST /api/auth/2fa/setup` → `{"secret": base32, "otpauth_url": str}` (stored pending, encrypted); `POST /api/auth/2fa/enable {code}`; `POST /api/auth/2fa/disable {password, code}`. Login with 2FA enabled and no/invalid `totp_code` → 401 `totp_required` / `totp_invalid`. `pyotp.TOTP.verify(code, valid_window=1)`.

- [ ] **Step 1: Write failing tests**: `test_enable_requires_valid_code`; `test_login_requires_code_once_enabled`; `test_disable_requires_password_and_code`; `test_totp_secret_stored_encrypted` (raw DB column does not contain the base32 secret).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): optional TOTP two-factor authentication`.

---

### Task 9: Sign in with Google

**Files:**
- Create: `auth/google.py`, migration `0004_oauth_accounts`, `tests/auth/test_google.py`
- Modify: `auth/router.py`

**Interfaces:**
- Produces:
  - `OAuthAccount` model: `id`, `user_id`, `provider="google"`, `subject` (Google `sub`, unique per provider), `email`.
  - `GET /api/auth/google/start?invite_token=…` → redirect to Google (scopes `openid email profile` only; `state` stored in a signed short-lived cookie holding the invite token if given).
  - `GET /api/auth/google/callback` → existing `OAuthAccount` → log in; else existing user with same verified Google email → link and log in; else new user **only if** state carries a valid invite (consumed atomically, email marked verified); otherwise redirect to `/signin?error=invite_required`.
  - `GoogleClient` protocol with `exchange(code) -> GoogleIdentity(sub, email, email_verified, name)`; tests use a fake.
- Disabled (404 `google_disabled`) when `GOOGLE_CLIENT_ID` is unset.

- [ ] **Step 1: Write failing tests**: `test_new_google_user_without_invite_redirected_with_invite_required`; `test_new_google_user_with_invite_created_verified_and_invite_consumed`; `test_existing_email_user_gets_linked`; `test_unverified_google_email_not_linked_to_existing_account`; `test_disabled_when_not_configured`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): sign in with Google (invite required for new accounts)`.

---

### Task 10: Admin — bootstrap, users, invites, platform settings

**Files:**
- Create: `admin/cli.py`, `admin/service.py`, `admin/router.py`, `admin/settings.py`, migration `0005_platform_settings`, `tests/admin/test_admin.py`, `tests/admin/test_cli.py`

**Interfaces:**
- Consumes: `require_admin` (Task 6), `InviteService` (Task 5), `SessionService.revoke_all` (Task 6).
- Produces:
  - CLI: `uv run python -m app.admin.cli create-admin --email E --name N` → prompts for password (or `--password-stdin`), creates verified admin; refuses if that email exists.
  - `PlatformSettings` single-row table with typed accessor `get_platform_settings(session) -> PlatformSettingsDTO`: `require_proxy_for_linkedin: bool = False`, `browser_concurrency: int = 3`, `enabled_job_boards: list[str] = ["linkedin","naukri","indeed","google"]`, `hard_max: dict[str,int]` = `{"connection_requests": 25, "messages": 50, "comments": 30, "likes": 80, "posts": 2, "profile_views": 100}`.
  - Routes (all `require_admin`): `GET /api/admin/users?query=&status=`; `POST /api/admin/users/{id}/suspend` (also revokes sessions + publishes `account.suspended` event — Task 12 wires the publish); `POST /api/admin/users/{id}/reactivate`; `DELETE /api/admin/users/{id}`; `GET/POST /api/admin/invites` (POST returns the link `{public_base_url}/signup?invite=…` once); `POST /api/admin/invites/{id}/revoke`; `GET/PATCH /api/admin/settings`.
  - `GET /api/admin/activity?user_id=&kind=&before=&limit=50` — action log across all users (served from Task 12's `ActionLog`; this route is added in Task 12, listed here for the admin surface).
  - `POST /api/admin/users/{id}/view-as` → returns a session cookie for that user flagged `read_only=True` (column `Session.read_only`, default false, added in this task's migration); any non-GET request on a read-only session → 403 `read_only_session`. Each use is logged to the target user's `ActionLog` as `admin.view_as`.
  - An admin cannot suspend or delete themself (`AppError("cannot_modify_self", …, 400)`).

- [ ] **Step 1: Write failing tests**: `test_non_admin_gets_403_on_every_admin_route` (parametrised over the route list); `test_create_invite_returns_link_once_and_lists_without_token`; `test_suspend_revokes_sessions_immediately`; `test_admin_cannot_suspend_self`; `test_settings_patch_validates_hard_max_keys`; `test_cli_create_admin_creates_verified_admin`; `test_view_as_session_is_read_only` (GET works, POST → 403 `read_only_session`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): admin users, invites, platform settings, create-admin CLI`.

---

### Task 11: Key vault with credential tests

**Files:**
- Create: `vault/models.py`, `vault/service.py`, `vault/router.py`, `vault/testers.py`, `adapters/llm.py`, migration `0006_credentials`, `tests/vault/test_vault.py`, `tests/adapters/test_llm.py`

**Interfaces:**
- Consumes: `encrypt_secret`/`decrypt_secret` (Task 3), `UserScopedRepo` (Task 2), `current_user` (Task 6).
- Produces:
  - `Provider` enum: `openai, anthropic, google_ai, openrouter, groq, openai_compatible, signalhire, tomba, apollo, hunter, mailbox, proxy, github`.
  - `Credential` model: `id`, `user_id`, `provider`, `label`, `secret: EncryptedBlob` (JSONB), `config: dict` (non-secret fields such as `base_url`, `model`, `smtp_host`), `last4: str`, `status: Literal["untested","ok","failed"]`, `last_tested_at`, `last_error: str | None`.
  - `VaultService(session, user_id, master_key)`: `add(provider, label, secret: str, config: dict) -> Credential`, `update(id, secret: str | None, config: dict | None)`, `remove(id)`, `list() -> list[CredentialDTO]` (never includes secret), `reveal_for_worker(id) -> str` (internal only, not routed).
  - `CredentialTester` protocol `async test(secret: str, config: dict) -> TestResult(ok: bool, message: str, credits_left: int | None)`; registry `TESTERS: dict[Provider, CredentialTester]`. Plan 1 implements testers for the LLM providers (via `LLMAdapter`) and `github` (GET `https://api.github.com/user`); other providers get a tester in the plan that introduces them and until then return `TestResult(False, "Testing for this provider arrives in a later update.", None)`.
  - `LLMAdapter`: `async complete(credential: CredentialDTO, secret: str, messages: list[dict], max_tokens: int, model: str | None = None) -> str` using `litellm.acompletion`; maps provider errors to `AppError("llm_auth_failed" | "llm_rate_limited" | "llm_unavailable", …)`.
  - Routes: `GET/POST /api/vault/credentials`, `PATCH/DELETE /api/vault/credentials/{id}`, `POST /api/vault/credentials/{id}/test`.

- [ ] **Step 1: Write failing tests**

```python
async def test_api_never_returns_secret(authed_client):
    r = await authed_client.post("/api/vault/credentials", json={"provider": "openai", "label": "Main", "secret": "sk-test-1234abcd", "config": {"model": "gpt-4o-mini"}})
    body = r.json()["credential"]
    assert "secret" not in body and body["last4"] == "abcd" and "sk-test" not in r.text
async def test_secret_stored_encrypted(db, vault_with_cred): ...  # raw row JSON lacks plaintext
async def test_other_user_cannot_see_or_test_credential(client_factory): ...  # 404
async def test_test_endpoint_records_status(authed_client, fake_llm_ok, fake_llm_fail): ...  # ok / failed + last_error
def test_llm_adapter_maps_auth_error(monkeypatch): ...  # litellm.AuthenticationError → llm_auth_failed
```

- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): encrypted key vault with credential testing`.

---

### Task 12: Activity log, notifications and live events

**Files:**
- Create: `activity/*`, `notifications/*`, `events/bus.py`, `events/router.py`, migration `0007_activity_notifications`, `tests/activity/test_activity.py`, `tests/notifications/test_notifications.py`, `tests/events/test_events.py`
- Modify: `admin/service.py` (publish `account.suspended`), `auth/router.py` (log sign-in events)

**Interfaces:**
- Produces:
  - `ActionLog` model: `id`, `user_id`, `kind: str` (e.g. `auth.login`, `vault.credential_added`), `target: str | None`, `result: Literal["ok","failed","skipped"]`, `detail: dict`, `created_at`. `log_action(session, user_id, kind, target=None, result="ok", detail=None) -> None`. `detail` must not contain secrets (callers pass only ids/labels).
  - `Notification` model: `id`, `user_id`, `kind`, `title`, `body`, `link: str | None`, `read_at`. `notify(session, user_id, kind, title, body, link=None) -> Notification` (also publishes event `notification.created`).
  - `EventBus(redis)`: `async publish(user_id: UUID, type: str, data: dict) -> None` → Redis channel `events:{user_id}`; `async subscribe(user_id) -> AsyncIterator[Event]`.
  - Routes: `GET /api/activity?kind=&before=&limit=50` (cursor by `created_at`); `GET /api/notifications?unread=true`; `POST /api/notifications/{id}/read`; `POST /api/notifications/read-all`; `GET /api/events` — SSE stream (`text/event-stream`) of the current user's events with a 25-second heartbeat comment; the stream re-checks the session every heartbeat and closes when it is no longer valid.

- [ ] **Step 1: Write failing tests**: `test_login_writes_activity_entry`; `test_activity_is_user_scoped_and_paginated`; `test_notify_creates_row_and_publishes_event`; `test_sse_delivers_only_own_events` (two users, publish to one, other stream receives nothing within 1 s); `test_sse_stream_closes_after_suspension` (suspend → stream ends within one heartbeat; heartbeat interval overridable in tests); `test_admin_activity_lists_all_users_and_non_admin_gets_403`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): activity log, notifications and per-user live events`.

---

### Task 13: Consent, profile settings, data export and account deletion

**Files:**
- Create: `account/router.py`, `account/service.py`, `tests/account/test_account.py`

**Interfaces:**
- Consumes: everything user-owned so far; `SessionService.revoke_all`.
- Produces:
  - `POST /api/account/consent` → sets `consent_accepted_at` (the risk text version `"2026-12-18"` is stored in `ActionLog.detail`).
  - `require_consent` dependency → 403 `consent_required` — applied in later plans to LinkedIn/outreach routes (exported now for them).
  - `PATCH /api/account/profile {name?, timezone?, work_start?, work_end?}` — timezone must be a valid IANA zone; `work_start < work_end`.
  - `GET /api/account/export` → JSON attachment with every user-owned table's rows (credentials exported as provider/label/config only, never secrets).
  - `DELETE /api/account {password | totp_code}` → deletes the user (cascade removes all owned rows), revokes sessions, publishes `account.deleted`; returns 204.

- [ ] **Step 1: Write failing tests**: `test_consent_recorded`; `test_require_consent_blocks_until_accepted`; `test_profile_rejects_invalid_timezone_and_inverted_hours`; `test_export_contains_own_data_and_no_secrets`; `test_delete_removes_all_owned_rows` (count rows per user-owned table = 0); `test_delete_requires_reauth`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): consent, profile settings, data export, account deletion`.

---

### Task 14: Background workers and scheduler

**Files:**
- Create: `worker/broker.py`, `worker/tasks.py`, `worker/scheduler.py`, `tests/worker/test_tasks.py`
- Modify: `infra/docker-compose.yml` (no new services; document worker/scheduler commands in README)

**Interfaces:**
- Produces:
  - `broker.py`: configures Dramatiq `RedisBroker` (test: `StubBroker`); `user_task(fn)` decorator — wraps an actor whose first argument is `user_id: str`; before running it loads the user and **returns without doing anything** if the user is missing or suspended; opens its own DB session; logs failures to `ActionLog` with `result="failed"`.
  - `tasks.py`: `purge_expired_tokens()` (deletes expired sessions and email tokens) and `send_test_notification(user_id)` (used by tests and as an example for later plans).
  - `scheduler.py`: APScheduler `AsyncIOScheduler` process entrypoint `python -m app.worker.scheduler`, registering `purge_expired_tokens` hourly. Later plans register their jobs here.
  - Worker entrypoint: `uv run dramatiq app.worker.tasks`.

- [ ] **Step 1: Write failing tests**: `test_user_task_runs_for_active_user` (send_test_notification creates a Notification); `test_user_task_skips_deleted_user_quietly` (no exception, no rows); `test_user_task_skips_suspended_user`; `test_purge_expired_tokens_removes_only_expired`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Verify the whole suite:** `uv run pytest -q` → all pass; `uv run ruff check src tests` → clean.
- [ ] **Step 6: Manual smoke** (record results in the PR/commit message): `docker compose up -d`, `create-admin`, start API, `POST /api/admin/invites` as admin, sign up with the link, open Mailpit at `localhost:8025`, click verification link, log in, add an LLM credential, test it.
- [ ] **Step 7: Commit** `feat(api): background workers and scheduler`.

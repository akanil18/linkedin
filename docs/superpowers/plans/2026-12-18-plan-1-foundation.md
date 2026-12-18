# Plan 1 — Foundation (backend) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A running local backend where an admin invites a person, that person signs up with email, verifies, logs in securely, stores encrypted API keys, and sees their own activity, notifications and live events — the base every later plan builds on.

**Architecture:** One Python package `app` (FastAPI API + arq worker) under `apps/api`, backed by Postgres, Redis and Mailpit started by Docker Compose. Every user-owned table carries `user_id` and is read only through user-scoped repositories. Outside services are reached only through `app/adapters/*`.

**Tech Stack:** Python 3.12 (via uv), FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2 (async, asyncpg), Alembic, argon2-cffi, cryptography (Fernet), arq, redis-py (asyncio), aiosmtplib, LiteLLM, httpx, pytest + pytest-asyncio.

**Spec:** [docs/superpowers/specs/2026-12-18-foundation-and-referrals-design.md](../specs/2026-12-18-foundation-and-referrals-design.md) (parent: [docs/SRS.md](../../SRS.md))

## Release 1 plan sequence

This is plan 1 of 6. Each later plan is written when the previous one is done, against the real code.

| Plan | Delivers |
|---|---|
| **1. Foundation (this)** | Repo, infra, auth + invites, admin, key vault, activity log, notifications, live events, worker |
| 2. LinkedIn connection & safety | `LinkedInAdapter` (Voyager → Browser fallback), remote noVNC login, cookie paste, proxy binding, limiter, warm-up, circuit breaker, health checks, kill switches |
| 3. Jobs & resumes | Resume upload/parse, job preferences, JobSpy collection (India defaults), de-dup, fastembed matching |
| 4. People & emails | StaffSpy discovery, contacts, email waterfall (LinkedIn → GitHub → pattern+Reacher → SignalHire → Tomba/Apollo/Hunter), SignalHire webhook |
| 5. Outreach & inbox | Mailbox (SMTP/IMAP), campaigns, sequence engine, drafts & approvals, sending through limiter, inbox sync, reply classification, suppression |
| 6. Web app | Mockups via `frontend-design` (owner approves) → Next.js app for every screen in design §5.8 |

## Prerequisites (once per machine)

- Docker Desktop installed and running. On the dev machine its CLI is at `%LOCALAPPDATA%/Programs/DockerDesktop/resources/bin` (add to PATH in Git Bash). Local ports: Postgres 5433, Redis 6380 (set in `infra/.env`).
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
- No CSRF tokens: `SameSite=Lax` cookies + every state-changing request must be `application/json` (415 `json_required` otherwise).
- Password reset links expire in 30 minutes, single use. Email-verification links expire in 24 hours. Invite links: single use, optional expiry.
- Secret encryption: Fernet with one key from env `MASTER_KEY`. App refuses to start if it is missing or not a valid Fernet key.
- **Keep it simple (owner rule):** fewest files, layers, libraries and options that meet the task. No speculative abstractions. Plain functions over classes unless state is needed.
- Default time zone for new users: `Asia/Kolkata`; default working hours `09:30`–`19:00`.
- Platform emails go through SMTP configured by env (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`); dev uses Mailpit (`localhost:1025`, UI `localhost:8025`).
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never commit `.claude/` or `.env`.

## Review Focus

1. **The same invite link used twice at the same moment** → exactly one sign-up succeeds; the other gets `invite_invalid`. (Task 4)
2. **Email typed with different case or spaces** (`" Asha@Gmail.com "` vs `asha@gmail.com`) → treated as the same account for sign-up, login, reset and invites. (Task 3)
3. **A user is suspended or deleted while logged in** → their very next request gets 401; their live-event stream closes. (Task 5, Task 9)
4. **`MASTER_KEY` changed or wrong** → decrypting fails with a clear `vault_key_mismatch` error, and the app does not start with a malformed key. (Task 8)
5. **A background job runs for a user who was deleted meanwhile** → the job ends quietly without error or writes. (Task 11)

---

## File structure

```
apps/api/
  pyproject.toml, alembic.ini, migrations/
  src/app/
    main.py                       app factory, routers, error handlers, JSON-only guard
    core/config.py, core/clock.py, core/db.py, core/redis.py, core/errors.py,
    core/scoped.py, core/security.py, core/crypto.py, core/mailer.py, core/ratelimit.py
    users/models.py, users/repo.py
    invites/models.py, invites/service.py
    auth/router.py, auth/service.py, auth/sessions.py, auth/deps.py
    admin/router.py, admin/settings.py, admin/cli.py
    vault/models.py, vault/service.py, vault/router.py
    adapters/llm.py
    activity/…, notifications/…, events.py
    account/router.py
    worker.py
  tests/                          mirrors src/app
infra/docker-compose.yml, infra/.env.example, infra/postgres-init/
```

---

### Task 1: Repo skeleton, infra and health check — ✅ DONE (ad59993)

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

---

### Task 2: Database base, migrations, errors, user-scoped repositories (+ cleanup for the simplifications)

**Files:**
- Create: `core/db.py`, `core/redis.py`, `core/errors.py`, `core/scoped.py`, `alembic.ini`, `migrations/env.py`, `tests/core/test_scoped.py`, `tests/core/test_errors.py`
- Modify: `main.py` (use `core/db.py` + `core/redis.py` instead of creating the engine/redis inside `create_app()`), `infra/docker-compose.yml` + `infra/.env.example` (remove the `minio` service and its volume/vars), `pyproject.toml` (remove `pyotp`, `authlib`, `dramatiq`; add `arq`), `core/config.py` + `.env.example` (remove `google_client_id`/`google_client_secret`), `tests/conftest.py` (set the test `MASTER_KEY` default **before** the first `get_settings()` call — deferred minor from Task 1)

**Interfaces:**
- Produces:
  - `app.core.db.Base` (DeclarativeBase) plus mixins `IdMixin` (UUID pk) and `TimestampMixin` (`created_at`, `updated_at`); `engine`; `get_session() -> AsyncIterator[AsyncSession]` FastAPI dependency.
  - `app.core.redis.get_redis() -> redis.asyncio.Redis`.
  - `app.core.errors.AppError(code: str, message: str, status: int = 400)`; handler renders the global error shape; unhandled exceptions → 500 `internal_error` "Something went wrong. Try again." (logged without request bodies).
  - `app.core.scoped.UserScopedRepo[T]` — `(session, user_id)`; `get(id) -> T | None`, `list(**filters) -> list[T]`, `add(obj) -> T` (sets `obj.user_id`), `delete(id) -> bool`. Every query adds `WHERE user_id = :user_id`.
  - JSON-only guard (middleware in `main.py`): any POST/PUT/PATCH/DELETE with a body whose `Content-Type` is not `application/json` → 415 `json_required` "Send the request as JSON." (multipart allowed only on routes that opt in later, e.g. resume upload).
- Test fixtures: conftest runs `alembic upgrade head` once per session on `app_test` and wraps each test in a transaction rolled back at the end; `db` fixture yields that session.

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

async def test_form_post_rejected_with_415(client):
    r = await client.post("/api/health", data={"a": "b"})
    assert r.status_code == 415 and r.json()["error"]["code"] == "json_required"
```
(`Thing` is a test-only model; `make_user` may insert a bare row until Task 3 adds `User` — define a minimal `users` table in the first migration here and extend it in Task 3.)

- [ ] **Step 2: Run** `uv run pytest -q` → new tests FAIL.
- [ ] **Step 3: Implement** the modules, Alembic env (async, autogenerate from `Base.metadata`), the cleanup items in **Files → Modify**.
- [ ] **Step 4: Run** `uv run pytest -q` → all PASS; `docker compose -p platform -f infra/docker-compose.yml up -d --remove-orphans` removes MinIO.
- [ ] **Step 5: Commit** `feat(api): db base, migrations, error shape, scoped repos; drop MinIO`.

---

### Task 3: Users, password hashing and tokens

**Files:**
- Create: `core/security.py`, `users/models.py`, `users/repo.py`, migration `0002_users`, `tests/users/test_users.py`, `tests/core/test_security.py`

**Interfaces:**
- Produces:
  - `User` model: `id`, `email` (stored normalised, unique), `password_hash`, `name`, `role: "user"|"admin"` default `user`, `status: "active"|"suspended"`, `email_verified_at`, `consent_accepted_at`, `timezone` default `Asia/Kolkata`, `work_start` `09:30`, `work_end` `19:00`, `failed_logins: int`, `locked_until`.
  - `normalize_email(raw) -> str` (strip + lowercase).
  - `hash_password(p) -> str`, `verify_password(p, h) -> bool` (Argon2id); `validate_password(p) -> None` raises `AppError("weak_password","Use at least 10 characters.")`.
  - `new_token() -> str` (32 random bytes, urlsafe), `hash_token(t) -> str` (SHA-256 hex).
  - `UserRepo(session)`: `by_email(email)` (normalises), `by_id(id)`, `create(email, password_hash, name, role="user") -> User` (raises `AppError("email_taken","An account with this email already exists.",409)`).

- [ ] **Step 1: Write failing tests**

```python
def test_normalize_email(): assert normalize_email("  Asha@Gmail.COM ") == "asha@gmail.com"
async def test_by_email_ignores_case_and_spaces(db):
    await UserRepo(db).create("asha@gmail.com", hash_password("x"*10), "Asha")
    assert (await UserRepo(db).by_email(" ASHA@gmail.com ")) is not None
async def test_duplicate_email_any_case_rejected(db):
    await UserRepo(db).create("a@b.com", hash_password("x"*10), "A")
    with pytest.raises(AppError) as e: await UserRepo(db).create("A@B.com", hash_password("x"*10), "A2")
    assert e.value.code == "email_taken"
def test_password_round_trip_and_policy():
    assert verify_password("correct horse", hash_password("correct horse"))
    with pytest.raises(AppError): validate_password("short")
def test_hash_token_is_stable_and_not_identity():
    t = new_token(); assert hash_token(t) == hash_token(t) != t
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** + migration. **Step 4: Run** `uv run pytest -q` → PASS.
- [ ] **Step 5: Commit** `feat(api): users, password hashing, token helpers`.

---

### Task 4: Invites, sign-up, platform mailer and email verification

**Files:**
- Create: `invites/models.py`, `invites/service.py`, `core/mailer.py`, `auth/service.py`, `auth/router.py`, migration `0003_invites_tokens`, `tests/auth/test_signup.py`, `tests/invites/test_invites.py`

**Interfaces:**
- Consumes: Task 3.
- Produces:
  - `Invite` model: `id`, `token_hash`, `created_by`, `email: str | None` (if set, only that email may use it), `note`, `expires_at`, `used_by`, `used_at`, `revoked_at`.
  - `InviteService(session)`: `create(created_by, email=None, note=None, expires_at=None) -> tuple[Invite, str]` (raw token returned once); `consume(raw_token, email, user_id) -> None` — one atomic `UPDATE … WHERE token_hash=:h AND used_at IS NULL AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > :now) AND (email IS NULL OR email = :email) RETURNING id` with `:now = clock.now()`; no row → `AppError("invite_invalid","This invite link is invalid, used or expired.")`; `revoke(id)`.
  - `EmailToken` model (verification and reset): `id`, `user_id`, `purpose: "verify"|"reset"`, `token_hash`, `expires_at`, `used_at`.
  - `core/mailer.py`: `async send_email(to, subject, text) -> None` via aiosmtplib using Settings; tests replace it with a fixture `mailer` that records `mailer.sent` (list of `(to, subject, text)`).
  - Routes: `POST /api/auth/signup {invite_token, email, password, name}` → 201 `{"user": {...}}`, sends `{public_base_url}/verify-email?token=…`; `POST /api/auth/verify-email {token}` → 200. User creation and invite consumption happen in one transaction.

- [ ] **Step 1: Write failing tests**

```python
async def test_signup_with_valid_invite_creates_user_and_sends_verification(client, admin_invite, mailer):
    r = await client.post("/api/auth/signup", json={"invite_token": admin_invite, "email": "Ravi@x.in", "password": "longenough1", "name": "Ravi"})
    assert r.status_code == 201 and r.json()["user"]["email"] == "ravi@x.in"
    to, _, text = mailer.sent[-1]
    assert to == "ravi@x.in" and "/verify-email?token=" in text
async def test_signup_without_invite_rejected(client): ...           # "nope" → 400 invite_invalid
async def test_invite_bound_to_email_rejects_other_email(client, make_invite): ...  # 400, no user created
async def test_expired_or_revoked_invite_rejected(client, make_invite, freeze_time): ...
async def test_same_invite_used_concurrently_only_one_succeeds(client, admin_invite):
    rs = await asyncio.gather(*[client.post("/api/auth/signup", json={"invite_token": admin_invite, "email": f"u{i}@x.in", "password": "longenough1", "name": "U"}) for i in range(2)])
    assert sorted(r.status_code for r in rs) == [201, 400]
async def test_verify_email_sets_verified_and_token_single_use(client, signed_up_user, mailer): ...  # 2nd use → 400 token_invalid
async def test_verification_token_expires_after_24h(client, signed_up_user, freeze_time): ...
```

- [ ] **Step 2–4:** FAIL → implement → `uv run pytest -q` PASS.
- [ ] **Step 5: Commit** `feat(api): invite-only sign-up with email verification`.

---

### Task 5: Login, sessions, rate limiting and lockout

**Files:**
- Create: `auth/sessions.py`, `auth/deps.py`, `core/ratelimit.py`, migration `0004_sessions`, `tests/auth/test_login.py`
- Modify: `auth/router.py`

**Interfaces:**
- Produces:
  - `Session` model: `id`, `user_id`, `token_hash`, `last_seen_at`, `expires_at`, `user_agent`, `ip`.
  - `sessions.py`: `create_session(db, user_id, user_agent, ip) -> str` (raw token); `resolve_session(db, raw) -> User | None` (slides `expires_at` to now+30d at most once per hour; None if expired, user suspended or missing); `revoke_session(db, raw)`; `revoke_all_sessions(db, user_id, except_raw=None)`.
  - `deps.py`: `current_user` → `User` or 401 `not_authenticated` "Sign in to continue."; `require_admin` → 403 `forbidden`.
  - `ratelimit.py`: `async hit(redis, key, limit, window_s) -> bool` (fixed window, INCR + EXPIRE).
  - Routes: `POST /api/auth/login {email, password}` → sets `sid` cookie, 200 `{"user": …}`; `POST /api/auth/logout`; `POST /api/auth/logout-all`; `GET /api/auth/me` (includes `email_verified: bool`).
  - Rules: 5 wrong passwords for one account within 15 min → `locked_until = now+15min`, 429 `account_locked` "Too many attempts. Try again in 15 minutes."; 10 login attempts per IP per minute → 429 `rate_limited`; unknown email and wrong password both return 401 `invalid_credentials`.

- [ ] **Step 1: Write failing tests**: `test_login_sets_httponly_samesite_lax_cookie`; `test_wrong_email_and_wrong_password_look_identical`; `test_five_failures_lock_account_for_15_minutes` (uses `freeze_time`); `test_ip_rate_limit_after_10_attempts`; `test_logout_all_revokes_other_sessions`; `test_suspended_user_session_rejected_on_next_request` (set `status="suspended"` → `/api/auth/me` 401).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): login, cookie sessions, rate limiting and lockout`.

---

### Task 6: Password reset

**Files:**
- Modify: `auth/service.py`, `auth/router.py`
- Create: `tests/auth/test_reset.py`

**Interfaces:**
- Consumes: `EmailToken` (Task 4), `revoke_all_sessions` (Task 5).
- Produces: `POST /api/auth/password-reset/request {email}` → always 202; sends `{public_base_url}/reset-password?token=…` only if the account exists. `POST /api/auth/password-reset/confirm {token, password}` → 200; sets password, marks token used, revokes all sessions, clears lockout.

- [ ] **Step 1: Write failing tests**: `test_request_returns_202_for_unknown_email_and_sends_nothing`; `test_confirm_changes_password_and_revokes_sessions`; `test_token_single_use`; `test_token_expires_after_30_minutes`; `test_weak_new_password_rejected`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): password reset by email`.

---

### Task 7: Admin — first admin, users, invites, platform settings

**Files:**
- Create: `admin/cli.py`, `admin/router.py`, `admin/settings.py`, migration `0005_platform_settings`, `tests/admin/test_admin.py`

**Interfaces:**
- Consumes: `require_admin`, `revoke_all_sessions` (Task 5), `InviteService` (Task 4).
- Produces:
  - CLI: `uv run python -m app.admin.cli create-admin --email E --name N` (password from prompt or `--password-stdin`) → verified admin; refuses if email exists.
  - `PlatformSettings` single-row table; `get_platform_settings(db) -> PlatformSettings` with `require_proxy_for_linkedin: bool = False`, `browser_concurrency: int = 3`, `enabled_job_boards: list[str] = ["linkedin","naukri","indeed","google"]`, `hard_max: dict[str,int] = {"connection_requests": 25, "messages": 50, "comments": 30, "likes": 80, "posts": 2, "profile_views": 100}`.
  - Routes (all `require_admin`): `GET /api/admin/users?query=&status=`; `POST /api/admin/users/{id}/suspend` (revokes sessions; Task 9 adds the `account.suspended` event); `POST /api/admin/users/{id}/reactivate`; `DELETE /api/admin/users/{id}`; `GET/POST /api/admin/invites` (POST returns `{public_base_url}/signup?invite=…` once; list never shows tokens); `POST /api/admin/invites/{id}/revoke`; `GET/PATCH /api/admin/settings`. Admin cannot suspend/delete themself → 400 `cannot_modify_self`.

- [ ] **Step 1: Write failing tests**: `test_non_admin_gets_403_on_admin_routes` (parametrised); `test_create_invite_returns_link_once_and_list_hides_token`; `test_suspend_revokes_sessions_immediately`; `test_admin_cannot_suspend_self`; `test_settings_patch_rejects_unknown_hard_max_keys`; `test_cli_create_admin_creates_verified_admin`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): admin users, invites, platform settings, create-admin CLI`.

---

### Task 8: Key vault (Fernet encryption) with credential tests

**Files:**
- Create: `core/crypto.py`, `vault/models.py`, `vault/service.py`, `vault/router.py`, `adapters/llm.py`, migration `0006_credentials`, `tests/core/test_crypto.py`, `tests/vault/test_vault.py`
- Modify: `core/config.py` (validate `MASTER_KEY` is a valid Fernet key), `infra/.env.example` (generate with `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`), `tests/conftest.py` (test key = a fixed valid Fernet key)

**Interfaces:**
- Consumes: `UserScopedRepo` (Task 2), `current_user` (Task 5).
- Produces:
  - `crypto.py`: `encrypt(plaintext: str) -> str` and `decrypt(token: str) -> str` using `Fernet(settings.master_key)`; `InvalidToken` → `AppError("vault_key_mismatch","Stored secrets can't be read with the current master key.",500)`.
  - `Credential` model: `id`, `user_id`, `provider`, `label`, `secret_enc: str`, `config: dict` (non-secret: `base_url`, `model`, …), `last4`, `status: "untested"|"ok"|"failed"`, `last_tested_at`, `last_error`.
  - Providers (plain string set in `vault/models.py`): `openai, anthropic, google_ai, openrouter, groq, openai_compatible, signalhire, tomba, apollo, hunter, mailbox, proxy, github`.
  - `vault/service.py`: `add_credential(db, user_id, provider, label, secret, config) -> Credential`, `update_credential(...)`, `delete_credential(...)`, `list_credentials(db, user_id)`, `get_secret(db, user_id, credential_id) -> str` (internal, not routed), `test_credential(db, user_id, credential_id) -> Credential` — LLM providers call `adapters/llm.py`; `github` calls `GET https://api.github.com/user`; others set `status="untested"`, `last_error="Testing for this provider arrives in a later update."`.
  - `adapters/llm.py`: `async complete(provider, secret, config, messages, max_tokens) -> str` via `litellm.acompletion`; maps auth / rate-limit / other errors to `AppError("llm_auth_failed"|"llm_rate_limited"|"llm_unavailable", …)`.
  - Routes: `GET/POST /api/vault/credentials`, `PATCH/DELETE /api/vault/credentials/{id}`, `POST /api/vault/credentials/{id}/test`. Responses never include the secret.

- [ ] **Step 1: Write failing tests**

```python
def test_encrypt_round_trip(): assert decrypt(encrypt("sk-abc")) == "sk-abc"
def test_wrong_master_key_raises_vault_key_mismatch(monkeypatch): ...  # encrypt, swap key, decrypt → AppError code vault_key_mismatch
def test_settings_reject_invalid_master_key(monkeypatch): ...         # "not-a-key" → ValidationError
async def test_api_never_returns_secret(authed_client):
    r = await authed_client.post("/api/vault/credentials", json={"provider": "openai", "label": "Main", "secret": "sk-test-1234abcd", "config": {"model": "gpt-4o-mini"}})
    body = r.json()["credential"]
    assert "secret" not in body and "secret_enc" not in body and body["last4"] == "abcd" and "sk-test" not in r.text
async def test_secret_stored_encrypted(db, authed_user): ...           # row.secret_enc != plaintext
async def test_other_user_cannot_see_or_test_credential(client_factory): ...  # 404
async def test_test_endpoint_records_ok_and_failed(authed_client, monkeypatch): ...  # fake litellm success / AuthenticationError
```

- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): encrypted key vault with credential testing`.

---

### Task 9: Activity log, notifications and live events

**Files:**
- Create: `activity/models.py`, `activity/service.py`, `activity/router.py`, `notifications/models.py`, `notifications/service.py`, `notifications/router.py`, `events.py`, migration `0007_activity_notifications`, `tests/test_activity.py`, `tests/test_notifications.py`, `tests/test_events.py`
- Modify: `admin/router.py` (publish `account.suspended`; add `GET /api/admin/activity`), `auth/router.py` (log `auth.signup`, `auth.login`, `auth.password_reset`)

**Interfaces:**
- Produces:
  - `ActionLog` model: `id`, `user_id`, `kind`, `target`, `result: "ok"|"failed"|"skipped"`, `detail: dict`, `created_at`. `log_action(db, user_id, kind, target=None, result="ok", detail=None)`. Callers never put secrets in `detail`.
  - `Notification` model: `id`, `user_id`, `kind`, `title`, `body`, `link`, `read_at`. `notify(db, user_id, kind, title, body, link=None) -> Notification` (also publishes `notification.created`).
  - `events.py`: `async publish(user_id, type, data)` → Redis channel `events:{user_id}`; `GET /api/events` SSE stream of the current user's events, heartbeat every 25 s (overridable in tests); re-checks the session on each heartbeat and closes if it is no longer valid.
  - Routes: `GET /api/activity?kind=&before=&limit=50`; `GET /api/notifications?unread=true`; `POST /api/notifications/{id}/read`; `POST /api/notifications/read-all`; `GET /api/admin/activity?user_id=&kind=&before=&limit=50` (admin only).

- [ ] **Step 1: Write failing tests**: `test_login_writes_activity_entry`; `test_activity_is_user_scoped_and_paginated`; `test_notify_creates_row_and_publishes_event`; `test_sse_delivers_only_own_events`; `test_sse_stream_closes_after_suspension`; `test_admin_activity_lists_all_users_and_non_admin_gets_403`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): activity log, notifications and live events`.

---

### Task 10: Consent, profile settings, data export and account deletion

**Files:**
- Create: `account/router.py`, `tests/test_account.py`

**Interfaces:**
- Consumes: all user-owned models so far; `revoke_all_sessions`; `publish`.
- Produces:
  - `POST /api/account/consent` → sets `consent_accepted_at`; logs `account.consent` with `detail={"version": "2026-12-18"}`.
  - `require_consent` dependency (403 `consent_required`) — exported for Plan 2+ routes.
  - `PATCH /api/account/profile {name?, timezone?, work_start?, work_end?}` — valid IANA timezone; `work_start < work_end`.
  - `GET /api/account/export` → JSON download of every user-owned row (credentials as provider/label/config only).
  - `DELETE /api/account {password}` → deletes the user (cascade), revokes sessions, publishes `account.deleted`, 204.

- [ ] **Step 1: Write failing tests**: `test_consent_recorded`; `test_require_consent_blocks_until_accepted`; `test_profile_rejects_invalid_timezone_and_inverted_hours`; `test_export_contains_own_data_and_no_secrets`; `test_delete_removes_all_owned_rows`; `test_delete_requires_correct_password`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(api): consent, profile settings, data export, account deletion`.

---

### Task 11: Background worker (arq) — queued and scheduled jobs

**Files:**
- Create: `worker.py`, `tests/test_worker.py`
- Modify: `README.md` (worker command)

**Interfaces:**
- Produces:
  - `worker.py`: arq `WorkerSettings` with `redis_settings` from `REDIS_URL`, `functions=[send_test_notification]`, `cron_jobs=[cron(purge_expired_tokens, minute=0)]`. Later plans append their jobs here.
  - `async enqueue(job_name, *args) -> None` helper for the API.
  - `user_job(fn)` decorator: first arg `user_id: str`; opens a DB session, loads the user, **returns quietly** if the user is missing or suspended; on exception logs `ActionLog(result="failed")` and re-raises.
  - Jobs: `purge_expired_tokens(ctx)` (deletes expired sessions and email tokens); `send_test_notification(ctx, user_id)` (example `user_job`).
  - Run: `uv run arq app.worker.WorkerSettings`.

- [ ] **Step 1: Write failing tests** (call job functions directly with a fake `ctx`): `test_user_job_runs_for_active_user`; `test_user_job_skips_deleted_user_quietly`; `test_user_job_skips_suspended_user`; `test_purge_expired_tokens_removes_only_expired`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Verify the whole suite:** `uv run pytest -q` → all pass; `uv run ruff check src tests` → clean.
- [ ] **Step 6: Manual smoke** (note results in the commit message): services up, `create-admin`, start API and worker, create an invite as admin, sign up with the link, open Mailpit `localhost:8025`, verify, log in, add an LLM credential, test it.
- [ ] **Step 7: Commit** `feat(api): background worker with queued and scheduled jobs`.

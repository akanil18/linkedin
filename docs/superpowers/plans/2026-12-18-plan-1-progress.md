# SDD ledger — plan: docs/superpowers/plans/2026-12-18-plan-1-foundation.md

**Spec:** docs/superpowers/specs/2026-12-18-foundation-and-referrals-design.md
**Branch:** `plan-1-foundation` (from `main` @ ff14c6a)
**Mode:** subagent-driven — orchestrator (main session) dispatches one fresh implementer agent per task, then a fresh `code-reviewer` agent on that task's commits; fixes go back to the implementer before the next task starts. One whole-branch review at the end.

## Task board

| # | Task | Implementer | Reviewer | Status | Commits |
|---|---|---|---|---|---|
| 1 | Repo skeleton, infra, health check | implementer-1 (general-purpose) | reviewer-1 (code-reviewer) | **complete** | ad59993 |
| 2 | DB base, migrations, errors, scoped repos (+ simplification cleanup) | – | – | pending | – |
| 3 | Users, password hashing, tokens | – | – | pending | – |
| 4 | Invites, sign-up, mailer, verification | – | – | pending | – |
| 5 | Login, sessions, rate limit, lockout | – | – | pending | – |
| 6 | Password reset | – | – | pending | – |
| 7 | Admin: first admin, users, invites, settings | – | – | pending | – |
| 8 | Key vault (Fernet) + credential tests | – | – | pending | – |
| 9 | Activity, notifications, live events | – | – | pending | – |
| 10 | Consent, profile, export, deletion | – | – | pending | – |
| 11 | Worker (arq): queued + scheduled jobs | – | – | pending | – |

## Pre-flight (shared interfaces)

| Producer → Consumer | Interface | Finding |
|---|---|---|
| 1 → all | `Settings`, `create_app`, conftest `client` | ok |
| 1 → 5,6,7 | `freeze_time` fixture + `app.core.clock.now()` | ok — expiry logic must use `clock.now()`, never DB `now()`; Task 5's SQL `expires_at > now()` must bind `:now` from `clock.now()` instead. **Ruling (pre-flight):** Task 5 `consume` binds `:now` — keeps time-travel tests valid — cost if wrong: expiry tests flaky. |
| 2 → 4,11,13 | `Base`, `IdMixin`, `TimestampMixin`, `UserScopedRepo`, `AppError` | ok |
| 3 → 8,11 | `EncryptedBlob`, `encrypt_secret`, `decrypt_secret` | ok — Task 4 stores `totp_secret` as JSONB of `EncryptedBlob`; needs a (de)serialiser. **Ruling (pre-flight):** Task 3 also provides `EncryptedBlob.to_json() -> dict` / `from_json(d) -> EncryptedBlob` (base64 fields) — cost if wrong: none. |
| 4 → 5,6,7,9,10 | `UserRepo`, hashing, tokens | ok |
| 5 → 7 | `EmailToken` purpose `reset` | ok |
| 6 → 7,8,10,12,13 | `SessionService.revoke_all`, `current_user`, `require_admin` | ok |
| 10 → 12 | `account.suspended` publish wired in Task 12 | ok, as planned |
| 10 → 12 | `/api/admin/activity` route added in Task 12 | ok, as planned |
| 12 → 14 | `notify`, `log_action` | ok |

## Log

- 2026-12-18: branch created; ledger created. Blocked on Docker for tests (WSL2 + Ubuntu present; `winget` present).
- 2026-12-18: Docker Desktop 29.10.2 installed (per-user, bin at %LOCALAPPDATA%/Programs/DockerDesktop/resources/bin, 8 GB). Task 1 dispatched to implementer-1.
- 2026-12-18: Owner rule: "don't overcomplicate — keep the codebase easy and simple". Passed to implementer-1; included in every future brief. Proposed Plan 1 cuts (TOTP, Google sign-in, view-as, envelope→Fernet, Dramatiq+scheduler→arq, MinIO→disk, CSRF) awaiting owner answer.
- Task 1: implementer-1 DONE, commit ad59993, `uv run pytest -q` → 1 passed (failed first with 404).
  - Task 1: Ruling: host ports overridable; local infra/.env uses 5433/6380 (native postgres/redis occupy 5432/6379) — cost if wrong: none.
  - Task 1: Ruling: MinIO image pgsty/minio (minio/minio no longer pullable) — cost if wrong: swap image.
  - Task 1: Ruling: Docker named volumes instead of bind mounts under data/ (Windows permission issues) — cost if wrong: small.
  - Task 1: Ruling: single env file infra/.env, read by Settings via absolute path — cost if wrong: low.
  - Task 1: Ruling: Settings.from_ ← env SMTP_FROM alias; env_ignore_empty=True — cost if wrong: none.
  - Task 1: Ruling: app_test created by postgres-init SQL (runs only on first volume creation) — cost if wrong: none.
  - Task 1 notes for later tasks: pinned versions in apps/api/pyproject.toml; pytest asyncio_mode=auto; fixtures `client`, `freeze_time`; engine/redis currently inside create_app() → Task 2 moves to core/db.py, core/redis.py; compose project "platform".
- Task 1: dispatched to reviewer-1.
- Task 1: reviewer-1 APPROVE (no Critical/Important). Reviewer had no shell; orchestrator re-ran `uv run pytest -q` → 1 passed; all 4 services running.
  - Task 1: minor (deferred): conftest calls get_settings() before setting test MASTER_KEY default — fresh checkout with empty MASTER_KEY fails with a pydantic error (one-line reorder).
  - Task 1: minor (deferred): unused compose healthchecks (no depends_on).
  - Task 1: minor (deferred): test DB URL built with rsplit breaks if DATABASE_URL gets a query string.
- Task 1: complete (commits 40efa05..ad59993, tests: uv run pytest -q → exit 0 — 1 passed).
- Waiting on owner decision about Plan 1 simplification cuts before dispatching Task 2.
- 2026-12-18: Owner approved simplification cuts ("do it"). Plan rewritten 14 → 11 tasks: dropped TOTP, Google sign-in, admin view-as, CSRF tokens (→ SameSite + JSON-only), MinIO (→ local folder), envelope encryption (→ Fernet, merged into vault task), Dramatiq+APScheduler (→ arq). Design doc §8 records it. Pre-flight rulings about EncryptedBlob JSON no longer apply (Fernet token is a string); the clock ruling now applies to Task 4.

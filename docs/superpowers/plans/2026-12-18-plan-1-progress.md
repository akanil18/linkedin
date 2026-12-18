# SDD ledger — plan: docs/superpowers/plans/2026-12-18-plan-1-foundation.md

**Spec:** docs/superpowers/specs/2026-12-18-foundation-and-referrals-design.md
**Branch:** `plan-1-foundation` (from `main` @ ff14c6a)
**Mode:** subagent-driven — orchestrator (main session) dispatches one fresh implementer agent per task, then a fresh `code-reviewer` agent on that task's commits; fixes go back to the implementer before the next task starts. One whole-branch review at the end.

## Task board

| # | Task | Implementer | Reviewer | Status | Commits |
|---|---|---|---|---|---|
| 1 | Repo skeleton, infra, health check | – | – | blocked: Docker not installed | – |
| 2 | DB base, migrations, errors, scoped repos | – | – | pending | – |
| 3 | Envelope encryption | – | – | pending | – |
| 4 | Users, password hashing, tokens | – | – | pending | – |
| 5 | Invites, sign-up, mailer, verification | – | – | pending | – |
| 6 | Login, sessions, CSRF, rate limit, lockout | – | – | pending | – |
| 7 | Password reset | – | – | pending | – |
| 8 | TOTP 2FA | – | – | pending | – |
| 9 | Sign in with Google | – | – | pending | – |
| 10 | Admin: bootstrap, users, invites, settings | – | – | pending | – |
| 11 | Key vault + credential tests | – | – | pending | – |
| 12 | Activity, notifications, live events | – | – | pending | – |
| 13 | Consent, profile, export, deletion | – | – | pending | – |
| 14 | Workers and scheduler | – | – | pending | – |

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

# SDD ledger — plan: docs/superpowers/plans/2026-12-18-plan-1-foundation.md

**Spec:** docs/superpowers/specs/2026-12-18-foundation-and-referrals-design.md
**Branch:** `plan-1-foundation` (from `main` @ ff14c6a)
**Mode:** subagent-driven — orchestrator (main session) dispatches one fresh implementer agent per task, then a fresh `code-reviewer` agent on that task's commits; fixes go back to the implementer before the next task starts. One whole-branch review at the end.
**Status:** ✅ Plan 1 complete — 11/11 tasks, 101 tests passing, final review: ready to merge.

## Task board

| # | Task | Implementer | Reviewer | Status | Commits |
|---|---|---|---|---|---|
| 1 | Repo skeleton, infra, health check | implementer-1 (general-purpose) | reviewer-1 (code-reviewer) | **complete** | ad59993 |
| 2 | DB base, migrations, errors, scoped repos (+ simplification cleanup) | implementer-2 (general-purpose) | reviewer-2 (code-reviewer) | **complete** | 9b0e896 |
| 3 | Users, password hashing, tokens | implementer-3 (general-purpose) | reviewer-3 (code-reviewer) | **complete** | f65ef58, 9fea639 |
| 4 | Invites, sign-up, mailer, verification | implementer-4 (general-purpose) | reviewer-4 (code-reviewer) | **complete** | e0a0c29, 31ee5c5 |
| 5 | Login, sessions, rate limit, lockout | implementer-5 (general-purpose) | reviewer-5 (code-reviewer) | **complete** | aa12e21, 4cd5944 |
| 6 | Password reset | implementer-6 (general-purpose) | reviewer-6 (code-reviewer) | **complete** | 36c4766 |
| 7 | Admin: first admin, users, invites, settings | implementer-7 (general-purpose) | reviewer-7 (code-reviewer) | **complete** | 7ac2e36 |
| 8 | Key vault (Fernet) + credential tests | implementer-8 (general-purpose) | reviewer-8 (code-reviewer) | **complete** | a70cdc0, d6a3368 |
| 9 | Activity, notifications, live events (fast mode) | implementer-9 (general-purpose) | final review only | **complete** | 03f16e6 |
| 10 | Consent, profile, export, deletion | implementer-10 (general-purpose) | reviewer-10 (code-reviewer) | **complete** | a191fdc |
| 11 | Worker (arq): queued + scheduled jobs (fast mode) | implementer-11 (general-purpose) | final review only | **complete** | 871104f |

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
- Task 2: dispatched to implementer-2 (brief includes owner simplicity rule).
- Task 2: implementer-2 DONE, commit 9b0e896; orchestrator re-ran `uv run pytest -q` → 6 passed; ruff clean.
  - Task 2: Ruling: UserScopedRepo[Model] via __class_getitem__ subclass (not typing.Generic) — cost if wrong: weaker static typing.
  - Task 2: Ruling: arq==0.25.0 (0.26 caps redis<6; project pins redis 8.2.1) — cost if wrong: Task 11 may need redis downgrade.
  - Task 2: Ruling: `client` fixture shares the rolled-back `db` transaction via get_session override — cost if wrong: concurrency tests must use SessionLocal directly (Task 4).
  - Task 2: Ruling: test-only Thing model has no FK — cost if wrong: none.
  - Task 2: Ruling: FastAPI 404/405/422 still return {"detail":…} — **Orchestrator ruling:** Task 3 adds handlers for HTTPException + RequestValidationError so every error uses the global {"error":{code,message}} shape (422 → code "invalid_request") — cost if wrong: inconsistent error JSON for the web app.
  - Notes: fixtures migrate/db/client/make_user(bare row)/freeze_time; migrations hand-written 000N_<name>.py, next is 0002 (down_revision "0001"); conftest env setup must stay above app imports; JSON guard exempt-path list needed later for multipart resume upload; ruff RUF rules on (ClassVar).
- Task 2: dispatched to reviewer-2.
- Task 2: reviewer-2 APPROVE (scoping not bypassable; JSON guard ok incl. charset; no error-text leak).
  - Task 2: minor (deferred): JSON guard Content-Type check is case-sensitive.
  - Task 2: minor (deferred): no test for unhandled-exception → 500 path.
- Task 2: complete (commits 9d22c35..9b0e896, tests: uv run pytest -q → exit 0 — 6 passed).
- Task 3: dispatched to implementer-3 (+ orchestrator ruling: global error shape for HTTPException/422).
- Task 3: implementer-3 DONE, commit f65ef58 (incl. global error-shape handlers).
  - Task 3: Ruling: normalize_email lives in core/security.py — cost if wrong: one import move.
  - Task 3: Ruling: UserRepo.create uses a savepoint and maps IntegrityError → email_taken 409 — cost if wrong: none.
  - Task 3: Ruling: CHECK constraints for role/status, plain str columns — cost if wrong: none.
  - Task 3: Ruling: migrations/env.py imports model modules for autogenerate (later models need one import line each) — cost if wrong: none.
  - Task 3: Ruling: messages "Not found." / "Method not allowed." / "The request could not be handled." — wording only.
  - Notes: make_user(**fields) → real User (default password "password123"); callers must validate_password before hashing; password_hash and name NOT NULL; next migration 0003.
- Task 3: dispatched to reviewer-3.
- Task 3: reviewer-3 CHANGES REQUIRED — Important: verify_password lets argon2 InvalidHashError escape (malformed stored hash → login 500). Sent back to implementer-3 to fix test-first.
  - Task 3: minor (deferred): HTTPException handler drops exc.headers (pass through if later 401s use HTTPException).
  - Task 3: note: CHECK constraints live only in migration — fine, tests migrate via alembic.
- Task 3: fixed — malformed hash now returns False — test_password_round_trip_and_policy RED (InvalidHashError) → GREEN, commit 9fea639; orchestrator verified suite 14 passed.
- Task 3: complete (commits 7861d54..9fea639, tests: uv run pytest -q → exit 0 — 14 passed).
- Task 4: dispatched to implementer-4.
- Task 4: implementer-4 DONE, commit e0a0c29; race test proven able to fail (removing used_at check → [201,201]).
  - Task 4: Ruling: EmailToken model in users/models.py — cost: one import move.
  - Task 4: Ruling: create_email_token / use_email_token in auth/service.py (atomic, clock.now()); Task 6 reuses with purpose "reset" — cost: none.
  - Task 4: Ruling: sign-up is one transaction; SMTP failure → 503 email_failed, invite stays usable — cost: rare email sent for rolled-back sign-up.
  - Task 4: Ruling: test db session expire_on_commit=False (matches prod) — cost: none.
  - Task 4: Ruling: make_invite commits its savepoint — cost: none.
  - Task 4: Ruling: invites.created_by CASCADE, used_by SET NULL; email_tokens purpose CHECK — cost: small.
  - Known gap raised by implementer: no-invite sign-up with existing email → 409 email_taken (account enumeration). Sent to reviewer for verdict.
  - Notes: fixtures mailer (autouse), make_invite, admin_invite, signed_up_user (ravi@x.in / longenough1); user_out(user) → {id,email,name,role,email_verified}; freeze_time must come before row-creating fixtures; InviteService.revoke doesn't commit; mailer has no port-465 TLS.
- Task 4: dispatched to reviewer-4.
- Task 4: reviewer-4 CHANGES REQUIRED — Important: sign-up account enumeration (create user before invite check). Fix: shared usable-invite conditions + check() before create; atomic consume stays. Sent back to implementer-4. All other checks passed (hash-only tokens, no logging of tokens, normalised email binding, single-use 24h verify, full rollback).
- Task 4: fixed enumeration — test_bad_invite_with_existing_email_does_not_reveal_account RED → GREEN, commit 31ee5c5; orchestrator verified suite 28 passed (incl. race test).
- Task 4: complete (commits addec04..31ee5c5, tests: uv run pytest -q → exit 0 — 28 passed).
- Task 5: dispatched to implementer-5.
- Task 5: implementer-5 DONE, commit aa12e21.
  - Task 5: Ruling: login logic in service.login() — cost: none.
  - Task 5: Ruling: Db alias moved to auth/deps.py (use `from app.auth.deps import Db`) — cost: one import path.
  - Task 5: Ruling: failure count in Redis login_fail:{user_id}; lock in users.locked_until; users.failed_logins now unused — sent to reviewer to decide.
  - Task 5: Ruling: Redis keys login_ip:{ip} (10/60s), login_fail:{user_id} — cost: none.
  - Task 5: Ruling: suspended user with correct password → 403 account_suspended — cost: small.
  - Task 5: Ruling: logout-all keeps current session; revoke_all_sessions(db, user_id) without except_raw ends all (Task 6 uses that) — cost: one arg.
  - Task 5: Ruling: current_user re-sends sid cookie (Max-Age 30d) each request — cost: extra header.
  - Task 5: Ruling: tests use Redis DB 15, flushed per test by autouse clean_redis — cost: none.
  - Task 5: Ruling: sessions deleted on revoke (no revoked_at) — cost: none.
  - Notes: fixture login(**fields) logs the shared client in; deps Db, current_user, CurrentUser, require_admin, set_session_cookie; next migration 0005.
- Task 5: dispatched to reviewer-5.
- Task 5: reviewer-5 CHANGES REQUIRED — Important: lockout reveals registered emails (only real accounts lock). Sent back: lock + counter keyed by normalized email, Redis only; drop users.failed_logins and users.locked_until.
  - Task 5: Ruling (orchestrator re-grade): ratelimit incr/expire not atomic → possible permanent lockout; re-graded Minor → Important and included in the fix pass — cost if wrong: one extra Redis call.
  - Task 5: minor (deferred): ix_sessions_user_id in migration but no index=True on model (autogenerate drift).
  - Task 5: minor (deferred): suspended user with correct password gets 403 (confirms password) — acceptable for invite-only.
  - Task 5: note for deployment: behind a proxy run uvicorn with --proxy-headers --forwarded-allow-ips, else IP limit becomes global.
- Task 5: fixed — lockout keyed by email in Redis (test_unknown_email_also_locks_after_five_attempts RED→GREEN), dropped users.failed_logins/locked_until, ratelimit TTL repair (test_hit_repairs_key_without_ttl RED→GREEN), commit 4cd5944; orchestrator verified suite 40 passed, ruff clean.
  - Task 5: Ruling (implementer): used `expire(key, window, nx=True)` after incr instead of set-nx — also repairs keys already missing a TTL (needs Redis ≥7, running 7.4) — cost if wrong: none on Redis 7.
- Task 5: complete (commits d92edf1..4cd5944, tests: uv run pytest -q → exit 0 — 40 passed).
- Task 6: dispatched to implementer-6 ("clear lockout" now = delete Redis login_lock/login_fail keys for the email).
- Task 6: implementer-6 DONE, commit 36c4766; orchestrator verified suite.
  - Task 6: Ruling: per-IP limit on reset request reset_ip:{ip} 5/h → 429 rate_limited (untested) — cost: one Redis call.
  - Task 6: Ruling: token committed before send; SMTP failure → still 202 — cost: unused token expires in 30 min.
  - Task 6: Ruling: weak password checked before consuming token — cost: none.
  - Task 6: Ruling: unknown email returns immediately (timing not equalised) — cost: small timing hint.
  - Notes: Task 9 logs auth.password_reset in password_reset_confirm.
- Task 6: dispatched to reviewer-6.
- Owner asked about GitHub: remote origin = github.com/akanil18/linkedin (empty). Nothing pushed yet; asked owner to confirm pushing main + plan-1-foundation.
- Task 6: reviewer-6 APPROVE.
  - Task 6: minor (deferred): unknown vs known email timing difference on reset request (rate-limited; fixing needs a queue).
  - Task 6: minor (deferred): Redis delete failure after commit → 500 but password already changed.
  - Task 6: minor (deferred): earlier unused reset tokens stay valid until expiry.
  - Task 6: minor (deferred): no test for reset IP limit.
- Task 6: complete (commits 0f5bd61..36c4766, tests: uv run pytest -q → exit 0 — 47 passed).
- Task 7: dispatched to implementer-7.
- Task 7: implementer-7 DONE, commit 7ac2e36; orchestrator verified suite.
  - Task 7: Ruling: platform_settings single row id=1 inserted by migration — cost: none.
  - Task 7: Ruling: PATCH hard_max merges into stored limits — cost: one line.
  - Task 7: Ruling: settings validation via Pydantic types → generic 422 invalid_request — cost: generic message.
  - Task 7: Ruling: PATCH ignores nulls — cost: none.
  - Task 7: Ruling: CLI create_admin() tested directly; main() exits 1 on AppError — cost: none.
  - Task 7: Ruling: self-check before not-found, also on reactivate — cost: none.
  - Task 7: Ruling: delete revokes sessions then deletes (redundant with cascade) — cost: one query.
  - Task 7: Ruling: revoking unknown invite → 200 — cost: small.
  - Notes: get_platform_settings(db) in app.admin.settings; Admin alias in admin/router.py; Task 9 adds account.suspended publish + /api/admin/activity; next migration 0006.
- Task 7: dispatched to reviewer-7.
- Task 7: reviewer-7 APPROVE (router-level require_admin; no hash/token leaks; JSONB assigned fresh dict; CLI password never echoed).
  - Task 7: minor (deferred): deleting an admin cascades their invites (invite history lost; users keep accounts).
  - Task 7: minor (deferred): get_platform_settings returns None if seed row missing.
- Task 7: complete (commits 26975af..7ac2e36, tests: uv run pytest -q → exit 0 — 67 passed).
- Task 8: dispatched to implementer-8.
- 2026-12-18: Pushed main + plan-1-foundation to github.com/akanil18/linkedin (owner approved). Push the branch after each reviewed task from now on.
- Task 8: implementer-8 DONE, commit a70cdc0 (local infra/.env got a fresh Fernet key, not committed).
  - Task 8: Ruling: Settings hide_input_in_errors=True (bad MASTER_KEY never printed) — cost: none.
  - Task 8: Ruling: failed credential test → 200 with status=failed + fixed message — cost: UI reads body.
  - Task 8: Ruling: vault_key_mismatch propagates as 500 from test endpoint — cost: none.
  - Task 8: Ruling: broad except in adapters/llm.py → llm_unavailable — cost: broad catch.
  - Task 8: Ruling: unknown provider → 422 via Literal — cost: generic message.
  - Task 8: Ruling: PATCH secret resets test status — cost: none.
  - Task 8: Ruling: openai_compatible needs config.model — cost: none.
  - Task 8: Ruling: llm error statuses 502/429/502 — cost: renumber later.
  - Orchestrator finding passed to reviewer: anthropic default model outdated (should be claude-haiku-5-5); check gemini default.
  - Notes: vault.service.get_secret(db,user_id,credential_id); LLM_PROVIDERS/PROVIDERS in vault.models; adapters.llm.complete(provider, secret, config, messages, max_tokens); next migration 0007.
- Task 8: dispatched to reviewer-8.
- 2026-12-18: Owner switched to mixed mode: security-sensitive tasks keep implementer + per-task reviewer (Task 8 vault, Task 10 export/deletion); low-risk tasks run fast — implementer only, no per-task review, covered by the final whole-branch review (Task 9 activity/notifications/events, Task 11 worker). Order stays 9 → 10 → 11 (10 and 11 consume Task 9's publish/notify/log_action).
- Task 8: reviewer-8 CHANGES REQUIRED — Important: no timeout on litellm call; last4 reveals short secrets. Minor (included): outdated default models (anthropic → claude-haiku-5-5, google → gemini-2.5-flash). Sent back to implementer-8. Secrets confirmed never in responses/logs/errors; scoping ok.
  - Task 8: minor (deferred): GitHub tester's "Couldn't reach GitHub" message relies on llm wrapping.
- Task 9 (fast mode): dispatched to implementer-9 concurrently with Task 8's fix pass (disjoint files; each commits only its own paths).
- Task 8: fixed — LLM timeout=30 + safe last4 (test_test_endpoint_records_ok_and_failed timeout assert, test_short_secret_has_no_last4: RED→GREEN) + default models claude-haiku-5-5 / gemini-2.5-flash, commit d6a3368; orchestrator verified tests/vault + tests/core green.
- Task 8: complete (commits 91d7183..d6a3368, tests: uv run pytest -q → 80 passed per implementer; orchestrator: tests/vault tests/core green).
- Task 9 (fast): implementer-9 DONE, commit 03f16e6; orchestrator verified full suite + ruff.
  - Task 9: Ruling: log_action adds+flushes, caller commits — cost: forgotten commit loses entry.
  - Task 9: Ruling: notify commits then publishes — cost: commits caller's pending work too.
  - Task 9: Ruling: activity cursor = created_at only; limit 1–100 (101 → 422) — cost: same-timestamp rows may skip at page edge.
  - Task 9: Ruling: SSE uses request Db session, commits after each session check — cost: brief pool use per check.
  - Task 9: Ruling: suspension test asserts stream ends; event delivery checked via separate listener — cost: none.
  - Task 9: Ruling: SSE tests call events.stream() directly (httpx ASGI can't read endless streams); HTTP tested only for 401 — cost: valid-session route wiring untested (final review to note).
  - Notes: log_action/notify/publish signatures in implementer report; events.HEARTBEAT_S; next migration 0008.
- Task 9: complete (commits 4bd54ad..03f16e6, tests: uv run pytest -q → exit 0).
- Task 10: dispatched to implementer-10 (careful mode).
- Task 11 (fast): dispatched to implementer-11 concurrently with Task 10 (disjoint files; Task 11 also runs the manual smoke test).
- Task 11 (fast): implementer-11 DONE, commit 871104f; orchestrator verified tests/test_worker.py green (4 passed); suite excl. in-progress Task 10 = 93 passed.
  - Task 11: Ruling: user_job calls fn(ctx, db, user, *args); callers enqueue (ctx, user_id, ...) — cost: none.
  - Task 11: Ruling: failed job logged as kind="job" result="failed" in fresh session; failure path untested — cost: untested path (final review to note).
  - Task 11: Ruling: arq 0.25.0 works with redis-py 8.2.1 (verified with a live worker) — cost: none.
  - Smoke test PASSED end to end (migrate → create-admin → API+worker → invite → signup → Mailpit verify → login → credential add/test → enqueued job → notification). Dev DB left with admin@example.com / smokepass12345 + one smoke user (owner to change/remove).
- Task 11: complete (commits ..871104f, tests: tests/test_worker.py → 4 passed).
- Task 10: implementer-10 DONE, commit a191fdc.
  - Task 10: Ruling: user_out adds consent_accepted, timezone, work_start, work_end — cost: 4 extra non-secret fields.
  - Task 10: Ruling: strict HH:MM regex (422) + merged start<end (400 invalid_hours) — cost: none.
  - Task 10: Ruling: invalid timezone → 400 invalid_timezone (KeyError/ValueError/OSError; Windows PermissionError) — cost: none.
  - Task 10: Ruling: consent idempotent, re-accept doesn't re-log — cost: timestamp not refreshed.
  - Task 10: Ruling: export lists fields explicitly per section — cost: new tables must be added by hand.
  - Task 10: Ruling: delete → revoke → delete → commit → publish account.deleted → 204 + clear cookie — cost: none.
  - Env note: app_test notifications table lacked FK (stale draft of 0007 from Task 9); implementer re-migrated app_test (downgrade 0006 → upgrade head). Dev DB correct. Stale test DBs elsewhere may need the same.
  - Notes: require_consent in app.account.router.
- Task 10: dispatched to reviewer-10.
- Task 10: reviewer-10 APPROVE (no secrets/hashes in export; all user tables cascade; wrong password blocks delete).
  - Task 10: minor (deferred): profile name="" accepted.
  - Task 10: minor (deferred): publish after commit — Redis failure → 500 after successful delete.
  - Task 10: rule for later plans: never put secrets in credential `config` (it is exported); secrets go only in `secret`.
- Task 10: complete (commits ..a191fdc, tests: uv run pytest -q → exit 0 — 99 passed).
- All 11 tasks complete. Final whole-branch review dispatched (merge-base ff14c6a..HEAD).

## Final review
- Final reviewer (fresh general-purpose agent, whole branch ff14c6a..d29be34): **ready to merge** — no Critical/Important. All 5 Review Focus items verified (race test, normalisation everywhere, suspend/delete → 401 + stream close, MASTER_KEY validation, jobs skip deleted users). Live-checked /api/events with a real session (200, text/event-stream).
- Final: Ruling: re-graded Minor 1 (failed job for user deleted mid-job → IntegrityError masks original error) to Important — it touches Review Focus 5 and long browser jobs in Plan 2 widen the window — cost if wrong: none.
- Final: fixed failed-job logging for deleted user — test_failed_job_for_user_deleted_mid_job_keeps_original_error RED (IntegrityError) → GREEN; also added test_failed_job_logs_failed_action (previously untested path); suite 101/101, ruff clean.
- Final: minor (deferred): admin delete doesn't publish account.deleted (stream still closes ≤25 s).
- Final: minor (deferred): sid cookie refresh skipped on routes returning their own Response (/api/events, export, DELETE account) — harmless.
- Final: Ruling (declined-to-judge items accepted as-is): double-click same invite+email → 409 email_taken; bodyless POSTs rely on SameSite=Lax (spec §8); IP limit behind proxy is a deployment concern; suspended stream closes ≤25 s after the immediate event; migration add/drop churn kept; enqueue/require_consent are hooks for later plans.
- **Plan 1 complete.** Branch plan-1-foundation ready to merge into main (owner decides).

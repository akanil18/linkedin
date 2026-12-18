# Design: Platform foundation + Jobs & referrals (Release 1)

**Date:** 2026-12-18
**Status:** Updated after builder check, awaiting owner approval
**Parent spec:** [docs/SRS.md](../../SRS.md) (v0.1). Requirement IDs (FR-x.y, NFR-x) below refer to it.

---

## 1. Intent

A free, open-source, hosted web app. Any individual signs up, connects their LinkedIn account and their own LLM key, and gets an agent that:

1. finds jobs that fit them,
2. finds the founders, HR people and employees at those companies,
3. finds those people's emails,
4. drafts referral requests the user approves, and sends them over LinkedIn and email,
5. tracks who replied, in one inbox.

**Why:** paid tools (Expandi, Apollo, Waalaxy, SignalHire's own UI) cost job seekers money and split the work across many apps. This gives individuals one free place to go from "I want a job at a startup like this" to "someone replied and offered a referral". The project owner pays only for the server; everything else is the user's own keys or free.

**Who:** individual people. One account = one person. There are no teams, organisations or shared workspaces.

## 2. Goals, non-goals, anti-goals

**Goals (Release 1)**
- The shared foundation: accounts and login, key vault, LinkedIn connection, safety limits, approvals, activity log, notifications, admin.
- Jobs → people → emails → outreach (LinkedIn + email) → replies, end to end.
- A polished, fast, interactive web app at the level users expect from big product companies.
- Built mainly from proven open-source repos, connected in a way that survives those repos or LinkedIn changing.
- Runs entirely on free software. Paid services appear only as optional user-supplied keys.

**Non-goals (later releases, see SRS §9)**
- Research feed, post studio, likes/comments/replies (Release 2).
- WhatsApp, agent chat, MCP server (Release 2).
- Multiple LinkedIn accounts per user, auto-apply, tailored resumes (Release 3).
- Teams, organisations, billing, paid plans.

**Anti-goals (would make it a failure even if it "works")**
- Users' LinkedIn accounts getting restricted because the platform acted too fast or from a shared IP.
- Anything sent to a real person without the user's knowledge (default autonomy is Approve).
- The platform being usable as a spam cannon.
- One outside repo or site changing and taking the whole app down.
- A generic, template-looking dashboard.

## 3. Constraints

- Hosted on the owner's server with Docker Compose. All data stays there.
- Free software only for the platform itself. No paid SaaS dependencies (no paid auth, DB, queue, email or hosting services required).
- LLM access is **only** through the user's own key (BYOK). No platform-paid LLM quota.
- LinkedIn has no public API for these features; we automate the user's own session and must act like a careful human (SRS §3.13).
- Must keep working, with reduced features, when optional keys or services are missing.
- **Local first.** Release 1 must run fully on a developer laptop with `docker compose up`. Server sizing and scale are decided after it works locally.
- **India first.** Defaults target Indian users: job boards LinkedIn + Naukri + Indeed (India) + Google Jobs; time zone Asia/Kolkata; working hours 09:30–19:00 IST; privacy handling follows India's DPDP Act 2023 (consent, purpose, deletion on request), with GDPR-style export/delete already covered by FR-1.6.

## 4. Approaches

### 4.1 How we use the existing GitHub repos

| Option | Summary | Trade-off |
|---|---|---|
| A. Clone and edit every repo | Full control | Every edited clone drifts from upstream; merging fixes by hand across ~10 repos is what breaks over time. |
| **B. Mixed, by kind of repo (chosen)** | Libraries as pinned packages behind our adapters; repos we must change as thin forks in `vendor/`; ready services as unmodified containers | Slightly more structure up front; much easier to upgrade and to survive breakage. |
| C. Write everything ourselves | No dependency risk | Months more work; we'd rediscover quirks the repos already solved. |

**Chosen: B**, by the project owner, because it keeps the repos' work free to use, allows edits where needed, and protects against breakage.

### 4.2 Release order

| Option | Trade-off |
|---|---|
| **Foundation + Jobs & referrals first (chosen)** | Fastest real value (referrals). Touches LinkedIn most, so safety work comes early. |
| Foundation + Content first | Lower LinkedIn risk, easier to demo, slower value. |

**Chosen** by the project owner.

### 4.3 Decisions from the owner (2026-12-18)

| Question | Decision |
|---|---|
| Sending autonomy in Release 1 | **Approve-only.** Every message, connection request and email is a Draft the user approves (single or bulk). No Auto sending in Release 1. |
| Who can sign up | **Invite-only.** The admin has full access and creates invite codes/links; sign-up requires a valid invite. |
| First region | **India.** |
| Scale and server | **Not now.** Build so it works locally first; sizing comes later. |
| Proxy per LinkedIn account | **Optional for now** (builder's reading of "we're not at that scale yet"). Supported per account; without one a clear warning is shown. An admin setting `require_proxy_for_linkedin` (default off) can make it mandatory later. |

## 5. Decided design

### 5.1 Stack (all free / open source)

| Layer | Choice |
|---|---|
| Web app | Next.js (App Router, TypeScript), Tailwind CSS, Radix primitives (via shadcn/ui as a starting point, restyled), TanStack Query, Framer Motion for action feedback only |
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic |
| Background work | arq on Redis — one worker process runs both queued jobs and scheduled (cron) jobs |
| Database | PostgreSQL 16 + pgvector |
| Files | Local folder (Docker volume) for resumes |
| Browser automation | Playwright (Chromium), browser-use for complex flows |
| Remote LinkedIn login | Containerised Chromium streamed to the dashboard via noVNC |
| LLM | LiteLLM library, with the user's own keys |
| Embeddings (job matching) | fastembed (local, small ONNX model) — free, no user key needed |
| Email verification | Reacher (`check-if-email-exists`) container |
| Dev mail catcher | Mailpit |
| Packaging | `uv` (Python), `pnpm` (web), Docker Compose |
| Licence | AGPL-3.0 (builder's call, see §7) |
| Job boards (India defaults) | JobSpy: LinkedIn, Indeed (country=India), Google Jobs; Naukri via JobSpy's Naukri support where available, otherwise its own adapter |

### 5.2 Repository layout

```
/
├─ apps/
│  ├─ web/                 Next.js dashboard
│  └─ api/                 FastAPI app + arq worker (one Python package, two entrypoints)
│     └─ src/app/
│        ├─ core/          config, db, security, crypto, logging
│        ├─ auth/          sign-up, login, sessions, OAuth
│        ├─ vault/         encrypted credentials + "Test" checks
│        ├─ linkedin/      account connection, health, LinkedInAdapter
│        ├─ safety/        budgets, warm-up, working hours, circuit breaker
│        ├─ jobs/          preferences, collection, matching
│        ├─ people/        discovery
│        ├─ enrichment/    email waterfall + providers
│        ├─ resumes/
│        ├─ outreach/      campaigns, sequences, sending
│        ├─ inbox/         sync, reply classification
│        ├─ approvals/     drafts queue
│        ├─ notifications/
│        ├─ activity/      action log
│        ├─ admin/
│        └─ adapters/      one sub-package per outside system (see 5.3)
├─ vendor/                 git submodules: our thin forks of repos we must edit
├─ infra/                  docker-compose.yml, Dockerfiles, env templates
└─ docs/
```

### 5.3 How each outside repo or service is used

| Need | Repo / service | Mode | Adapter |
|---|---|---|---|
| LinkedIn reads & writes (profiles, search, connect, message, inbox, contact info) | `tomquirk/linkedin-api` | Pinned pip package | `LinkedInAdapter` → `VoyagerBackend` |
| LinkedIn fallback via real browser | Playwright + `browser-use` | Pinned packages | `LinkedInAdapter` → `BrowserBackend` |
| LinkedIn browser scraping logic (profiles, companies, jobs) | `stickerdaniel/linkedin-mcp-server` | **Fork in `vendor/`**, used as a library for its Playwright scrapers | `BrowserBackend` |
| Job collection | `python-jobspy` | Pinned pip package | `JobSourceAdapter` (one instance per board) |
| Company staff lists | `staffspy` | Pinned pip package | `PeopleSourceAdapter` → `StaffSpyBackend`, fallback `VoyagerBackend` people search |
| Email step 1 (contact info) | `linkedin-api` | as above | `EmailStep.LinkedInContactInfo` |
| Email step 2 (GitHub commit email) | GitHub REST API; logic modelled on `FindGitHubEmail` | Our code | `EmailStep.GitHubCommits` |
| Email step 3 (pattern + verify) | Patterns modelled on `email-sleuth` / `chloe4ai/email-finder`; verification by **Reacher** | Our code + unmodified container | `EmailStep.PatternVerify` |
| Email step 4 | SignalHire Person API (user key, async callback) | Our REST client | `EmailStep.SignalHire` |
| Email step 5 | Tomba, Apollo, Hunter (user keys) | Our REST clients | `EmailStep.Tomba` / `.Apollo` / `.Hunter` |
| Sending & reading the user's email | SMTP + IMAP with the user's app password (Gmail, Zoho, any provider) | Python stdlib / aiosmtplib / aioimaplib | `MailAdapter` |
| LLM | LiteLLM | Pinned package | `LLMAdapter` |

**Rules that keep connections from breaking**
1. **Nothing outside `adapters/` imports an outside library.** Feature code calls our interfaces only.
2. **Pinned versions.** Every dependency and submodule is pinned to an exact version/commit. Upgrades go through a PR that must pass contract tests.
3. **Fallback chains.** Each adapter tries its backends in order and records which one worked:
   - LinkedIn: Voyager → Browser → pause the account and notify the user.
   - People: StaffSpy → Voyager search → Browser.
   - Jobs: each board independent; one failing board never stops the others.
   - LLM: user's primary model → user's fallback model (if set) → keep the task waiting and notify.
4. **Per-adapter circuit breaker.** Repeated failures open the breaker for that backend (per account for LinkedIn, platform-wide for others) and the next backend is used.
5. **Contract tests.** Each adapter has tests run against recorded real responses (fixtures), so a change in an outside library's output shape fails CI before release.
6. **Live canary.** A scheduled job runs a small read-only check against each integration using the operator's own test credentials, and alerts the admin when something breaks.
7. **Kill switch.** Admin can disable any backend platform-wide (SRS FR-17.4) without a deploy.
8. **Forks stay thin.** Changes in `vendor/` forks are small and listed in `vendor/<name>/OUR_CHANGES.md`, so upstream fixes can be merged.

### 5.4 Authentication (individual accounts)

- **Invite-only.** Sign-up requires a valid invite link created by an admin (single use, optional expiry, optional note). The first admin is created by a setup command.
- Sign up with email + password; email verification required before connecting LinkedIn.
- Passwords hashed with Argon2id. Login rate-limited and locked out after repeated failures.
- Server-side sessions in Postgres, sent as `HttpOnly`, `Secure`, `SameSite=Lax` cookies; "sign out of all devices" supported. The web app and API are served from the same site, and every state-changing request must be JSON (`Content-Type: application/json`); together with `SameSite=Lax` this blocks cross-site form attacks without separate CSRF tokens.
- Password reset by email link (single use, 30-minute expiry).
- Platform emails (verification, reset, notifications) go through an SMTP server the operator configures in env (any free SMTP tier works; Mailpit in development).
- Roles: `user` and `admin` only.
- First-run consent screen explaining LinkedIn automation risk (FR-1.5).
- Data export and account deletion (FR-1.6).

### 5.5 Key vault

- Each secret encrypted with Fernet (AES + HMAC, from Python's `cryptography` library) using one master key from the environment.
- Secrets are decrypted only inside workers at the moment of use; never logged, never sent to the web app after saving (the UI shows `••••abcd`).
- Supported in Release 1: LLM (OpenAI, Anthropic, Google, OpenRouter, Groq, any OpenAI-compatible URL incl. Ollama), SignalHire, Tomba, Apollo, Hunter, mailbox (SMTP + IMAP host/port/user/app password, with presets for Gmail and Zoho), proxy URL, GitHub token.
- **Why app passwords, not Gmail/Outlook OAuth (builder's call):** Gmail's send/read API scopes are "restricted"; a public app using them needs Google verification plus a paid yearly security assessment, which breaks the free-only constraint. Gmail/Outlook OAuth can be added later as an optional adapter.
- Each has a "Test" action (FR-2.2). Missing keys disable features with a link to add them (FR-2.4).

### 5.6 LinkedIn connection and safety

- **Connect:** the user clicks "Connect LinkedIn", a remote Chromium opens inside the dashboard (noVNC), they log in normally (2FA/CAPTCHA handled by them), and we save the session cookies encrypted. Fallback: paste the `li_at` cookie with a guided helper.
- Each account has one persistent browser profile **stored on disk** and is bound to its proxy (if any). All LinkedIn traffic for the account — Voyager calls, browser actions and the remote login — goes through that proxy.
- **Browsers start on demand (builder's call):** a Chromium is launched with the account's saved profile only when that account needs the browser backend, and closed after the task or after 5 idle minutes. A global cap on concurrent browsers (env setting, default 3) queues the rest. Most work uses the Voyager backend and needs no browser.
- Without a proxy: the account shows a persistent "No proxy — higher restriction risk" warning, and budgets are capped at 50% of defaults.
- **One action at a time per account**, enforced by a Redis lock and a per-account queue.
- Every action passes through the **limiter**: budget left today/this week, inside working hours, warm-up multiplier, circuit breaker closed. Otherwise it is rescheduled.
- Default budgets, hard maximums and warm-up as in SRS FR-13.1–13.2. Random gaps between actions (45–180 s) and random breaks.
- Circuit breaker triggers (FR-13.5): CAPTCHA, checkpoint/verification page, warning banner, HTTP 999 / 429, sudden logout, error rate > 20% in an hour. Effect: account set to Paused, all queued actions held, user notified, user must resume manually.
- Health check every 6 hours (cheap read) updates status: Healthy / Needs re-login / Restricted / Paused.
- Stale pending invitations withdrawn after 21 days (FR-13.6).

### 5.7 Feature flows

**Jobs**
1. User sets job preferences (FR-7.1) — guided form with live preview count.
2. Scheduler runs collection twice a day per user (and on demand): JobSpy per enabled board, results de-duplicated by (normalised company, normalised title, location) and linked to a Company.
3. Match score: cosine similarity between the job text and the user's resume/preferences (fastembed + pgvector), adjusted by hard filters; a short reason is generated by the user's LLM only for jobs above a threshold (to save the user's tokens).
4. Job board view with filters, statuses (FR-7.5), and "Find people" on each job.

**People**
1. "Find people" queues a discovery task for the company with the user's chosen roles and counts (FR-8.1–8.2).
2. Results stored as the user's Contacts (never shared across users), with mutual connections / shared schools / shared companies when available (FR-8.4).

**Emails (waterfall)** — exactly SRS FR-9.1–9.7:
LinkedIn contact info → GitHub commit email → pattern + Reacher verify → SignalHire → Tomba/Apollo/Hunter. Free steps run automatically; paid steps only per contact or by a user rule. Step 3 is auto-disabled when the server cannot reach port 25 (checked at start-up). SignalHire results arrive on `POST /webhooks/signalhire/{token}`, matched by request ID, idempotent, acknowledged with 200.

**Resumes** — upload PDF/DOCX to the local uploads folder; text extracted locally (pypdf / python-docx); structured fields extracted with the user's LLM.

**Campaigns**
- Created from a job, a company, a selection of contacts or a saved filter.
- Step types in Release 1: connection request (with or without note), LinkedIn message (after acceptance), email (from the user's own mailbox, optional resume attachment), wait, condition (accepted / replied / email known / no reply after N days).
- Visual sequence builder (vertical step list with branches for conditions — not a free-form node canvas).
- Messages: templates with variables + optional LLM personalisation from the contact's profile and the job. Every generated message becomes a Draft.
- Rules FR-11.5–11.7: reply on any channel stops all automation for that contact; no double-enrolment; cooldown; opt-out line in emails; suppression list.

**Inbox**
- Sync LinkedIn messages (every 15 min per account, within budget), Gmail/Outlook via API, other mailboxes via IMAP.
- Each message linked to Contact + Campaign; classified by the user's LLM into the SRS FR-12.3 labels; user can correct.
- Unified, split-pane inbox; reply from the same channel; suggested reply as a Draft.

**Approvals** — one queue for every Draft (FR-0.3), with bulk approve, inline edit, regenerate, and keyboard shortcuts. In Release 1 every outgoing action is approve-only; the autonomy setting from SRS §3.0 is stored in the data model (fixed to Approve) so Auto can be enabled in a later release without a migration.

**Admin (full access)** — users list (view, suspend, delete), invites (create, revoke, see who used them), platform settings (hard maximums, `require_proxy_for_linkedin`, enabled job boards), adapter health with per-backend kill switches, queue status, and the full action log across users.

**Real-time updates** — the web app subscribes over Server-Sent Events to the user's own event stream (task progress, new replies, account status, approvals count).

### 5.8 Web app experience

**Screens (Release 1):** Sign in / Sign up / Verify / Reset · Onboarding (5 steps: consent → LLM key → connect LinkedIn → resume → job preferences) · Home · Jobs · Job detail · Companies · Company detail · Contacts (table + pipeline board) · Contact detail (timeline of everything that happened with this person) · Campaigns · Campaign builder · Inbox · Approvals · Activity · Settings (Profile, Security, Keys, LinkedIn account & safety, Email accounts, Outreach preferences, Notifications) · Admin.

**Interaction standards**
- Command palette (Ctrl/Cmd + K) to jump anywhere or run actions ("Find people at…", "New campaign").
- Keyboard-first approvals: `J`/`K` move, `A` approve, `E` edit, `R` regenerate, `X` reject.
- Optimistic updates with undo toasts for reversible actions; confirmation only for irreversible ones (send, delete).
- Live progress for long tasks (job collection, discovery, enrichment) via SSE, cancellable.
- Every empty state tells the user the next action; every error says what happened and how to fix it.
- Responsive down to mobile; visible keyboard focus; reduced motion respected; WCAG AA contrast; light and dark themes.

**Order of work (builder's call):** backend, API and workers are built first against fake adapters. Before any screen is built, the owner is shown mockups produced with the `frontend-design` skill and approves the visual direction; screens are then built on that design system.

**Visual direction (proposal, to be confirmed with mockups before UI work starts)** — following the project's `frontend-design` skill:
- Subject: a personal command centre for one person's job hunt. Calm, precise, information-dense — like a flight-ops board for a career, not a marketing SaaS.
- Spend boldness in one place: the **referral pipeline** on Home — each contact visibly moving through Found → Contacted → Connected → Replied → Referral, live as events arrive. Everything else stays quiet and disciplined.
- Avoid the generic tells listed in the skill (cream + terracotta, near-black + acid accent, identical rounded cards with soft shadows, ALL-CAPS eyebrows, `→` on every button).
- Exact palette, typefaces and layout are produced in a design pass using the `frontend-design` skill and shown to the owner as mockups before building screens.

### 5.9 Data model (Release 1 subset of SRS §6)

User, Session, OAuthAccount, Credential, LinkedInAccount, ActionBudget, ActionLog, JobPreference, Company, Job, Contact, ContactPoint, EnrichmentRequest, Resume, Campaign, SequenceStep, Enrollment, Conversation, Message, Draft, Suppression, Notification, AdapterHealth, FeatureFlag.

Every user-owned table has `user_id`, and every query goes through a repository layer that requires the current user (NFR-S3).

### 5.10 Testing

- Test-driven: business rules (limiter, warm-up, waterfall order, sequence engine, reply-stops-sequence, suppression) written test-first with `pytest`.
- Adapter contract tests against recorded fixtures; no live network in CI.
- API tests with a real Postgres + Redis in Docker.
- Web: component tests (Vitest + Testing Library) and end-to-end flows with Playwright against fake adapters (sign-up → onboarding → jobs → people → campaign → approve → reply arrives).
- Live canary (5.3 rule 6) runs outside CI. **Until the owner provides a spare LinkedIn test account,** contract-test fixtures are recorded from the developer's own account during development (personal data scrubbed before committing), and the canary is switched off.

### 5.11 Deployment

Release 1 target is **local**: `docker compose up` on a laptop brings up web, api, worker, postgres, redis, reacher, a remote-login browser (noVNC) and mailpit. One `.env` file; a setup command generates the master key and creates the first admin. Server deployment (Caddy for HTTPS, sizing) is decided after Release 1 works locally.

## 6. Release 1 definition of done

A new user can, on a fresh install:
1. open an admin invite link, sign up with email, verify, accept the risk notice;
2. add an LLM key and test it;
3. connect LinkedIn through the remote browser (or cookie), optionally with a proxy;
4. upload a resume and set job preferences;
5. see scored jobs within minutes;
6. find founders/HR/employees for a job's company;
7. get emails through the free waterfall steps (and SignalHire if they add a key);
8. create a campaign, approve drafts (singly or in bulk), and have messages sent within limits over LinkedIn and their own mailbox;
9. see replies classified in the unified inbox, with the contact's sequence stopped;
10. watch all of it happen in the activity log and on the Home pipeline;

…and the admin can see adapter health and disable a broken backend.

## 7. Left to the builder

- Exact library choices inside the decided stack (e.g. form library, table component).
- Database index design, exact table columns beyond SRS §6.
- Exact LLM prompts (must follow SRS rules: grounded, no generic praise, user's tone).
- Licence: AGPL-3.0 assumed; owner may change before first public release.
- Server size, scale targets and production deployment (after local Release 1).

## 8. Simplifications (owner rule, 2026-12-18: "keep the codebase easy and simple")

Removed from Release 1, can be added later if users ask: two-factor login (TOTP), Sign in with Google, admin read-only "view as user", envelope encryption with key rotation (now plain Fernet), separate scheduler process (arq does both), MinIO (local folder), CSRF tokens (same-site + JSON-only instead). General rule for all code: the fewest files, layers, libraries and options that meet the requirement.
- Project name: placeholder until the owner picks one.

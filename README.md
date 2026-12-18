# Platform

Self-hosted job search and referral outreach platform. See [docs/SRS.md](docs/SRS.md).

## Run locally

Needs Docker Desktop and [uv](https://docs.astral.sh/uv/).

1. Copy `infra/.env.example` to `infra/.env` and set `MASTER_KEY`
   (`python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`).
   If ports 5432 or 6379 are already in use, change `POSTGRES_HOST_PORT` / `REDIS_HOST_PORT`
   and the ports in `DATABASE_URL` / `REDIS_URL`.
2. Start the services (Postgres, Redis, Mailpit):

   ```
   docker compose -f infra/docker-compose.yml up -d
   ```

3. Run the tests and the API (from `apps/api`):

   ```
   uv run pytest
   uv run alembic upgrade head
   uv run uvicorn app.main:create_app --factory --reload
   ```

   Health check: http://localhost:8000/api/health. Mailpit inbox: http://localhost:8025.

4. Run the background worker (queued and scheduled jobs) in another terminal, from `apps/api`:

   ```
   uv run arq app.worker.WorkerSettings
   ```

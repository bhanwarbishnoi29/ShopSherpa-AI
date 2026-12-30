# Cloud deployment

**Status:** prepared, **not done**. Nothing was deployed, bought or registered. The container image has not been built yet, because the
build environment had no Docker. The same start command and the built website were tested without a container.

## What is ready
| File | Purpose |
|---|---|
| `Dockerfile` | One container: the API and the built website, one address |
| `docker-compose.yml`, profile `app` | Try the same container on your computer |
| `deploy/production.env.example` | All settings for a server |
| `.github/workflows/checks.yml` | Tests, secret scan and package audit after each push |

```mermaid
flowchart LR
  U[Browser] -- HTTPS --> W[Container: website + API]
  X[AI agent] -- HTTPS --> W
  W --> PG[(Managed PostgreSQL, Indian region)]
  J[Same container, worker mode] --> PG
  W --> F[Private disk or bucket]
  J --> F
```

## Step 1: try it on your computer (free)
```bash
docker compose --profile app up --build
docker compose --profile app run --rm web python -m scripts.seed      # demo data, only the first time
```
Open http://localhost:8080.

## Step 2: choose a provider (your decision, it can cost money)
Any service works that runs a container and offers PostgreSQL 16 with the extension `pg_trgm`. The PRD asks for a region in India, for
example Mumbai. Check price and free limits before you create anything.

1. Create the database. Its user must be allowed to create a role (`CREATEROLE`).
2. Put the values of `deploy/production.env.example` into the secret store. The server does not start with missing, short or public secrets.
3. Build the image from this folder and start it. Health check: `GET /api/v1/health`.
4. Before each new version run `alembic upgrade head` once in the same image.
5. Start a second container with `python -m app.jobs.housekeeping` and `RUN_JOBS_IN_WEB=false`.
6. Mount a disk at `/srv/uploads` in both. For a bucket, write a class with the same two methods as `LocalFileStorage`.

## Demo accounts and local data
- **Demo accounts never work in production.** Their password is public. The seed command refuses to run there, and a copied demo account
  cannot sign in.
- **Start with an empty database.** Never copy a local database to a server: demo products would still be visible.
- Always set `ENVIRONMENT=production`. The container does this by itself. A server without it runs with the unsafe local settings.
- A public demonstration needs its own safe design first, for example accounts that can only read.

## Before real customers
- Create the first operator by hand. No screen does this on purpose.
- Connect a licensed payment partner, an SMS partner and a courier. They are simulated now.
- Move the request counter (`core/rate_limit.py`) to Redis or to the load balancer when there are several servers.
- Each process may open 30 database connections. Keep `processes × 30` below the limit of the database.
- Add a malware scan, a second factor for administrators, backups with a tested restore, and monitoring (PRD §15.1 and §18.2).
- Ask a lawyer and a tax adviser about the points in PRD §15.3.

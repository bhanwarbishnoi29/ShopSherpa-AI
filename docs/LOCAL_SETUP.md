# Local setup

## 1. Install the tools
| Tool | Version | Check | On a Mac with Homebrew |
|---|---|---|---|
| Python | 3.11 or newer | `python3 --version` | `brew install python@3.13` |
| Node.js | 22.22.2 or newer in version 22, or 24.15 or newer | `node --version` | `brew install node@24` |
| Docker Desktop | current | `docker --version` | `brew install --cask docker`, then open it once |

## 2. The quick way (macOS and Linux)
Open a terminal in the project folder:
```bash
./scripts/setup.sh
./scripts/dev.sh
```
Open http://localhost:5173. The demo accounts are in the [README](../README.md#demo-accounts).

## 3. Updating to a newer version
1. Stop the running program with Ctrl+C.
2. Get the new files, then run `./scripts/dev.sh`. It installs new packages and updates the tables. Your existing data stays.

Your `.env` still works. New settings have defaults; you can see them in `.env.example`.

## 4. The same steps by hand
**Terminal 1: database and backend**
```bash
cp .env.example .env
docker compose up -d --wait db

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head          # create or update the tables
python -m scripts.seed        # create the demo data
uvicorn app.main:app --reload --port 8000
```
**Terminal 2: frontend**
```bash
cd frontend
npm install
npm run dev
```
On Windows, `py -3.13 -m venv .venv` and `.venv\Scripts\Activate.ps1` replace two lines. The scripts need Git Bash or WSL. These
Windows steps were not tested.

| Address | What |
|---|---|
| http://localhost:5173 | Website |
| http://localhost:8000/docs | Swagger |
| http://localhost:8000/api/v1/health | Should say `"status": "ok"` |

## 5. Start, stop and restart
In the project folder:
```bash
./scripts/dev.sh                 # start: opens the database, updates the tables, starts jobs, backend and website
```
| Task | How |
|---|---|
| Stop the application | Press `Ctrl+C` in that terminal. The data stays |
| Restart | `Ctrl+C`, then `./scripts/dev.sh` again |
| Stop the database too | `docker compose stop` |
| Start only the database | `docker compose up -d --wait db` |
| Is it healthy? | `curl http://localhost:8000/api/v1/health` |

What `dev.sh` starts:
```mermaid
flowchart LR
  D[dev.sh] --> A[Docker: PostgreSQL on port 5432]
  D --> B[alembic: update the tables]
  D --> C[seed: demo data if the database is empty]
  D --> E[Uvicorn: API on port 8000]
  D --> F[housekeeping: background jobs]
  D --> G[Vite: website on port 5173]
```

## 6. PostgreSQL without Docker
```bash
brew install postgresql@16 && brew services start postgresql@16
psql postgres -c "CREATE ROLE shopsherpa LOGIN CREATEDB CREATEROLE PASSWORD 'shopsherpa'"
createdb -O shopsherpa shopsherpa
SKIP_DOCKER=1 ./scripts/dev.sh
```
If the role `shopsherpa` already existed, run this once:
```bash
psql postgres -c "CREATE ROLE shopsherpa_app" -c "GRANT shopsherpa_app TO shopsherpa" -c "ALTER ROLE shopsherpa CREATEDB"
```
The migration needs this restricted role for row-level security.

## 7. Problems
| You see | Do this |
|---|---|
| `Cannot connect to the Docker daemon` | Open Docker Desktop and wait until it is running |
| `port is already allocated` for 5432 | Another PostgreSQL uses it. In `.env`, set `DB_PORT=5433` and change `5432` to `5433` in `DATABASE_URL` |
| `Address already in use` for 8000 | Find it with `lsof -i :8000` and stop that program |
| `may not create the restricted role` | Section 6, last command |
| "The server cannot be reached" on the website | The backend is not running. Look at its terminal |
| `password authentication failed` | The database on that port is not the one from this project. See the 5432 row |
| Products are missing or "Stock too old" | Demo stock is hidden after 72 hours. Run the seed command from section 9 |
| `permission denied: ./scripts/setup.sh` | `chmod +x scripts/*.sh` |

## 8. Settings (names only)
They are in `.env`. Every setting has a default for local use. **Never share the values and never put `.env` into Git.**

| Name | Meaning |
|---|---|
| `ENVIRONMENT` | local, test or production |
| `DATABASE_URL`, `DB_PORT` | Where the database is |
| `SECRET_KEY` | Protects codes; also makes the encryption key when `FIELD_ENCRYPTION_KEY` is empty |
| `FIELD_ENCRYPTION_KEY` | Encrypts addresses, phone and GST numbers. Do not change it later |
| `PARTNER_WEBHOOK_SECRET` | Signs the simulated payment and delivery messages |
| `CORS_ORIGINS` | Address of the website |
| `RUN_JOBS_IN_WEB` | Should the web server also do the background jobs? `dev.sh` uses false |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Optional language model. Empty = built-in rules |
| `UPLOAD_DIR`, `STATIC_DIR`, `FORWARDED_ALLOW_IPS` | For a server, see [CLOUD_DEPLOYMENT](CLOUD_DEPLOYMENT.md) |

More settings, such as the time of a quote or the limits for requests, are in `backend/app/core/config.py`.

## 9. Useful commands
| Task | Command |
|---|---|
| Fresh demo data (**deletes everything**) | `./scripts/reset-db.sh` |
| Make demo stock fresh again | `cd backend && .venv/bin/python -m scripts.seed` |
| Look inside the database | `docker compose exec db psql -U shopsherpa` |
| Stop the database, keep the data | `docker compose stop` |
| Try the production container | `docker compose --profile app up --build`, then http://localhost:8080 |

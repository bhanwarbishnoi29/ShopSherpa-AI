# Technology stack

Versions come from `backend/requirements.lock` (tested installation), `frontend/package-lock.json` and the configuration files.

## 1. Main table
| Layer | Technology | Version | Purpose | Why used |
|---|---|---|---|---|
| Language | Python | 3.13 (3.11 or newer works) | Backend, scripts, tests | Strong libraries for files and APIs |
| Language | TypeScript | 7.1.2 | Frontend | Finds wrong field names before the program runs |
| Language | SQL (PostgreSQL) | – | Rules, policies and indexes in migrations | Some rules are safest inside the database |
| Frontend | React | 19.3.1 | User interface from components | Common, good for screens that change often |
| Frontend | React Router | 8.5.5 | Addresses, layouts, pages loaded on demand | Standard router of React |
| Frontend | TanStack Query | 5.109.0 | Load, cache and refresh server data | No global store is needed for data that lives on the server |
| Frontend | Axios | 1.23.0 | HTTP requests | One client with one error handler |
| Frontend | Zod | 4.6.7 | Check form input | Rules and types in one place |
| Frontend | Tailwind CSS | 4.3.5 | Styling and responsive design | Same colours and spaces everywhere, no separate CSS files |
| Frontend | Fontsource Anek Latin, Mukta | 6.0.1, 6.0.0 | Fonts from our own server | Mukta also has Hindi letters; no request to a font service |
| Build | Vite | 8.4.6 | Development server and build | Fast start; passes `/api` to the backend |
| Build | Node.js | 22.22.2 or newer in version 22, or 24.15 or newer | Runs Vite and the tests | Needed by Vite and the test tools |
| Backend | FastAPI | 0.170.2 | API for people and agents | Checks data with type hints and writes the Swagger page |
| Backend | Starlette | 1.11.2 | Base of FastAPI | Comes with FastAPI |
| Backend | Uvicorn | 0.58.0 | Web server for Python | Standard server for FastAPI |
| Validation | Pydantic, pydantic-settings | 2.14.4, 2.16.4 | Requests, answers, model output, settings | Unknown and wrong data is refused at the door |
| Database | PostgreSQL | 16 (image `postgres:16-alpine`) | All records | Transactions, row locks, row-level security, JSONB |
| Database | Extension `pg_trgm` | comes with PostgreSQL | Fast search for parts of words | Needed for 30,000 products |
| ORM | SQLAlchemy | 2.0.59 | Tables as Python classes | Safe SQL with parameters, control over locks |
| Driver | psycopg | 3.3.11 | Connects Python with PostgreSQL | Current official driver |
| Migrations | Alembic | 1.20.1 | Changes of the tables, step by step | Works with SQLAlchemy |
| Sign-in | argon2-cffi | 25.1.0 | Password hashes (Argon2id) | Slow on purpose, so guessing is expensive |
| Encryption | cryptography (Fernet) | 51.0.1 | Encrypts addresses, phone and GST numbers | Well-known, safe defaults |
| Files | pandas | 3.1.2 | Reads CSV, Excel and JSON into rows | One way for three formats |
| Files | openpyxl | 3.1.5 | Reads and writes Excel | Used by pandas and for the export |
| Files | ReportLab | 4.5.1 | Creates PDF files | Confirmation, purchase order, comparison, packing slip |
| Files | Pillow | 13.0.0 | Opens and saves images again | Proves that a file is a picture and removes hidden data |
| Files | python-multipart | 0.0.37 | Receives uploaded files | Needed by FastAPI |
| HTTP client | httpx | 0.29.0 | Calls a language model, reads a feed address, used by Mitra | Has time limits and works for tests too |
| Container | Docker Compose | file in the project | Runs PostgreSQL on your computer | Same database for everybody |

## 2. Testing tools
| Tool | Version | Used for |
|---|---|---|
| Pytest | 9.2.0 | Backend tests with a real PostgreSQL database |
| Vitest | 5.1.2 | Frontend functions and components |
| React Testing Library, jest-dom, user-event | 16.3.3, 8.0.0, 14.6.15 | Test components like a user |
| jsdom | 31.3.0 | A pretend browser for Vitest |
| Playwright | 1.66.1 | Complete stories in Chromium |
| Own script `scripts/load_test.py` | – | 100 visitors during an import of 30,000 rows |
| Oxlint, Prettier, Ruff | 1.100.0, 3.10.3, – | Code checks and format. Ruff is a developer tool and is not in the requirements |

## 3. AI, models and agents
| Question | Answer from the code |
|---|---|
| Which language model is configured? | **None.** `LLM_API_KEY` and `LLM_MODEL` are empty. The health address answers `"assistant": "rules"` |
| Which provider can be connected? | Any service with an OpenAI-compatible chat interface. The default address is `https://api.openai.com/v1`; no model name is set |
| Is an AI framework used, for example LangChain? | No. `integrations/llm.py` sends one HTTP request |
| Traditional machine learning models? | No. There is no training, no scikit-learn, no PyTorch |
| RAG, embeddings, vector database? | No |
| Agent Gateway | Own code in `app/agents`, with OAuth code + PKCE and six tools |
| MCP | Own small server in `scripts/mcp_adapter.py`, without an MCP library |

## 4. Authentication and API technologies
- Session cookie (HttpOnly, SameSite=Lax), random 256-bit tokens, SHA-256 hashes of tokens. **No JWT** (version 1 used one).
- OAuth 2 authorization code with PKCE for agents.
- HMAC-SHA256 signatures for messages of partners and merchant systems.
- REST with JSON, OpenAPI and Swagger.

## 5. Other installed packages
These come with the packages above. The project does not call them directly: annotated-doc 0.0.7, annotated-types 0.9.0, anyio 4.16.0,
argon2-cffi-bindings 26.2.0, certifi 2026.11.20, cffi 2.1.1, charset-normalizer 3.5.3, click 8.5.1, dnspython 2.9.2,
email-validator 2.4.0 (used by Pydantic for e-mail fields), et_xmlfile 2.0.0, greenlet 3.5.6, h11 0.16.0, httpcore 1.0.9, httptools 0.9.0,
idna 3.22, iniconfig 2.3.1, Mako 1.4.3, MarkupSafe 3.0.4, numpy 2.6.0, opentelemetry-api 1.46.2, packaging 26.4, pluggy 1.7.0,
psycopg-binary 3.3.11, pycparser 3.12, pydantic_core 2.50.5, Pygments 2.21.1, python-dateutil 4.0.0, python-dotenv 1.2.5, PyYAML 6.0.5,
typing-inspection 0.4.5, typing_extensions 4.16.0, tzdata 2026.6 (time zones), uvloop 0.24.0, watchfiles 1.3.0, websockets 17.4.

Frontend development packages: @tailwindcss/vite 4.3.5, @vitejs/plugin-react 6.4.0, type packages for React and Node.

## 6. Not used, although one may expect it
| Technology | State |
|---|---|
| Redux or another global store | Not used. TanStack Query and one context for the signed-in user are enough |
| Redis, Celery, message queue | Not used. A `job` table in PostgreSQL does it |
| Kubernetes, cloud services | Not used. Nothing is deployed |
| Razorpay, Stripe, SMS or courier service | Not connected. Simulated |
| Nginx | Not used. In the container the backend serves the website |
| GitHub Actions | `.github/workflows/checks.yml` is prepared. It starts after each push to GitHub |

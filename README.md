# ShopSherpa AI

An agent-ready commerce platform for shoppers, companies and external AI agents. It turns a plain sentence into search filters, compares
sellers by their full delivered cost, and lets an agent prepare a purchase. **Only a person can approve it.**

> **Demonstration project.** Payments, courier delivery and SMS codes are simulated. No money moves, no parcel is sent, and no SMS or
> e-mail leaves the application. All companies, brands and people in the demo data are invented. The project runs locally and is not
> deployed.

![Search results for "750W mixer grinder under ₹4,000 to 411038"](docs/images/screenshots/03-search-results.png)

## Features

- **Search in plain words.** English, Hindi or mixed sentences become filters that the user can see and correct.
- **Landed cost.** Offers are compared by price plus delivery minus discount, with an open ranking formula and reasons.
- **Quotes and reservations.** A quote holds price and stock for 15 minutes. A changed price needs a new approval.
- **Agent Gateway.** External agents connect with OAuth and PKCE. They get their own rights, categories, spending limits and activity log,
  and the user can stop them at any time. No agent tool can approve or pay.
- **Company sourcing.** Requests for quotation (RFQs), sealed supplier prices, weighted comparison, approval by a second person, purchase
  orders and a three-way match.
- **Merchant tools.** CSV, Excel and JSON product feeds with a test run and error report, offers, orders, returns and refunds.
- **Data isolation.** Role checks, owner filters and PostgreSQL row-level security for private tables.

## What is real and what is simulated

| Area | Status |
|---|---|
| Search, pricing, ranking, stock reservation, approvals, RFQs, purchase orders, audit history | Implemented |
| Agent Gateway and the example agent "Mitra" | Implemented. Mitra follows a fixed script and does not use a language model |
| Messages inside the application | Implemented |
| Payments and refunds | **Simulated** by a local pretend payment page with signed test messages |
| Courier and delivery updates | **Simulated**. Merchants record the steps, or a signed test message does |
| One-time codes by SMS | **Simulated**. The code is shown on the screen |
| E-mail and SMS notifications | Not sent |
| Language model (LLM) | **Optional and switched off by default** |

### Rules first, LLM optional

Everything works without a language model. Sentences are read by a built-in, rule-based parser. Prices, ranking, limits and permissions
are always ordinary tested code, never the output of a model.

You can connect a service with an OpenAI-compatible chat API by setting `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL` in `.env`. It is then
used only to help with unclear search sentences, suggest missing product facts, and draft an RFQ. Every answer is validated, and the rules
take over if the service fails. This path was tested with fake model answers, not with a live model. The project does not use retrieval
(RAG) or a trained machine learning model.

## Technology

| Layer | Used here |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Zod |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Database | PostgreSQL 16 |
| Tests | Pytest, Vitest, Playwright |
| Local infrastructure | Docker Compose for PostgreSQL |

```mermaid
flowchart LR
  P[People] --> W[React website] -->|session| A[FastAPI: people API]
  X[AI agents] -->|limited token| G[FastAPI: Agent Gateway]
  Y[Simulated partners] -->|signed messages| C[Message check]
  A --> S[Shared business services]
  G --> S
  C --> S
  S --> D[(PostgreSQL)]
  J[Background jobs] --> D
  S -.-> L[Optional language model]
```

## Getting started

**Requirements**

- Python 3.11 or newer
- Node.js 22.22.2 or newer in version 22, or 24.15 or newer
- Docker Desktop, running (it runs PostgreSQL)

Open a terminal in the project folder (macOS or Linux):

```bash
./scripts/setup.sh     # once: installs everything and creates .env
./scripts/dev.sh       # every time: database, tables, demo data, backend and frontend
```

| What | Address |
|---|---|
| Website | http://localhost:5173 |
| API documentation (Swagger) | http://localhost:8000/docs |

Stop with `Ctrl+C`. The data stays in PostgreSQL. Manual steps, settings and solutions to common problems are in
[Local setup](docs/LOCAL_SETUP.md).

## Demo accounts

> **Local demo credentials only.** These accounts are created by the demo data in your own local database. They are not production
> credentials. Never use this password, or the default values from `.env.example`, on a public server.

Password for every demo account: `ShopSherpa@123`

| E-mail | Role |
|---|---|
| `consumer@shopsherpa.demo`, `consumer2@shopsherpa.demo` | Shopper |
| `merchant@shopsherpa.demo`, `merchant2@shopsherpa.demo`, `merchant3@shopsherpa.demo` | Merchant |
| `catalogue@shopsherpa.demo` | Catalogue manager of the first merchant |
| `requester@shopsherpa.demo` | Company buyer with an approval limit of ₹1,00,000 |
| `approver@shopsherpa.demo` | Company approver |
| `supplier1@shopsherpa.demo` to `supplier5@shopsherpa.demo` | Supplier |
| `operator@shopsherpa.demo` | Platform operator |

## Try it

**Shopper**

1. Sign in as `consumer` and search for `750 watt mixer grinder under ₹4,000 to 411038`.
2. Compare the reasons and points, then press **Choose**.
3. Press **Approve and pay** and pick a result on the simulated payment page.
4. In a private window, sign in as `merchant` and accept, pack and send the order.

**AI agent**

1. With the application running, open a second terminal in the project folder:

   ```bash
   cd backend && .venv/bin/python scripts/mitra_agent.py
   ```

2. The browser opens the consent page. Sign in as `consumer`, allow all listed actions, choose the category **Kitchen**, and connect.
3. Mitra searches, prepares a quote and asks. Only you can approve it on the website.
4. Run the script again with `greedy` or `liar` at the end to see how the gateway refuses unsafe requests.

**Company purchase**

1. Sign in as `requester`, open "500 LED battens for three warehouses" and compare the three quotations.
2. Recommend Nova Lumen with a reason. The total of ₹1,25,670 is above the requester's limit.
3. Sign in as `approver` and approve it.
4. Sign in as `requester` again and press **Create purchase order**.

**Product feed**

Sign in as `catalogue` and upload [sahyadri_stock.csv](docs/samples/sahyadri_stock.csv). One row contains a wrong price on purpose, so you
can see the error report.

## Screenshots

| Approval page | Agent consent |
|---|---|
| ![Approval page with the exact total](docs/images/screenshots/06-approval.png) | ![Consent page with rights and limits for an agent](docs/images/screenshots/09-agent-consent.png) |

| Quotation comparison | Feed report |
|---|---|
| ![Comparison of three supplier quotations](docs/images/screenshots/18-quotation-comparison.png) | ![Feed report with accepted and rejected rows](docs/images/screenshots/16-feed-report.png) |

## Tests

```bash
./scripts/test.sh      # backend tests, type check, frontend tests and build (needs the database)
```

The last complete local run, on 30 December 2026 on Linux, passed 224 backend, 11 frontend and 15 browser tests. How to run the browser and
load tests, and what is not tested, is described in [Testing](docs/TESTING.md).

## Documentation

| Topic | Document |
|---|---|
| Overview | [Project overview](docs/PROJECT_OVERVIEW.md), [User roles](docs/USER_ROLES.md), [Business workflows](docs/BUSINESS_WORKFLOWS.md) |
| Architecture | [Architecture](docs/ARCHITECTURE.md), [Frontend](docs/FRONTEND_ARCHITECTURE.md), [Backend](docs/BACKEND_ARCHITECTURE.md), [Folder structure](docs/FOLDER_STRUCTURE.md) |
| Data and API | [Database design](docs/DATABASE_DESIGN.md), [Database tables](docs/DATABASE_TABLES.md), [API reference](docs/API_REFERENCE.md) |
| AI and agents | [AI and agent workflow](docs/AI_AND_AGENT_WORKFLOW.md) |
| Engineering | [Technology stack](docs/TECHNOLOGY_STACK.md), [Decisions](docs/DECISIONS.md), [Development process](docs/DEVELOPMENT_PROCESS.md) |
| Operation | [Local setup](docs/LOCAL_SETUP.md), [Testing](docs/TESTING.md), [Security and reliability](docs/SECURITY_AND_RELIABILITY.md), [Deployment guide](docs/CLOUD_DEPLOYMENT.md) (prepared, not deployed) |

## Current limitations

- No payment provider, courier, SMS or e-mail service is connected.
- The optional language model was not tested with a live service.
- The `Dockerfile` for a server is included, but the image has not been built or deployed.
- Uploads are checked by type and content, but not scanned for malware.
- There has been no external security review. Do not use the project with real customer data.

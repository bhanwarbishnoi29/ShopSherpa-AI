# Project folder structure

Folders that are created on your computer and are not part of the project (`node_modules`, `.venv`, `dist`, caches) are left out.

```text
ShopSherpa AI project/
├── README.md                     start here: what it is, how to run it, demo accounts
├── Dockerfile                    production image: website and API in one container
├── docker-compose.yml            PostgreSQL for development; profile "app" for the whole container setup
├── .env                          your settings (secret, never share it)
├── .env.example                  the names of the settings with safe examples
├── .gitignore, .dockerignore     files that do not belong into Git or into the image
├── .github/workflows/checks.yml  checks prepared for GitHub, start after each push
├── deploy/production.env.example names of the settings for a real server
├── scripts/
│   ├── setup.sh                  install once
│   ├── dev.sh                    start everything
│   ├── reset-db.sh               delete all data and create the demo data
│   └── test.sh                   backend tests, type check, frontend tests, build
├── backend/
│   ├── requirements.txt          packages with allowed ranges
│   ├── requirements.lock         exact tested versions
│   ├── pyproject.toml            settings of Pytest and Ruff
│   ├── alembic.ini               settings of the migrations
│   ├── app/
│   │   ├── main.py               creates the application
│   │   ├── api/v1/endpoints/     13 files with addresses: auth, account, search, catalogue, merchant, feeds, checkout,
│   │   │                         agent_profiles, agent_gateway, b2b, operations, integrations, health
│   │   ├── schemas/              request and answer models
│   │   ├── services/             business rules, 40 files
│   │   ├── repositories/         database queries with the owner filter
│   │   ├── models/               69 tables in 8 files
│   │   ├── db/                   session, row-level security scope, migrations/versions/0001 to 0003
│   │   ├── core/                 config, permissions, errors, security, crypto, rate_limit, logging
│   │   ├── ai/                   assistant, rule_parser, dates, model_call, helpers, prompts/
│   │   ├── agents/               gateway, context, tools
│   │   ├── integrations/         payment, delivery, llm, storage, feed_source
│   │   ├── jobs/                 housekeeping, feed_jobs
│   │   └── utils/                money, time, calendar, numbers, paging, tax_ids
│   ├── scripts/                  seed, demo_data, mitra_agent, mcp_adapter, load_test, make_types
│   ├── tests/unit/               rules without a server
│   ├── tests/integration/        the API with a real database
│   └── var/uploads/              uploaded files (created while running)
├── frontend/
│   ├── package.json, package-lock.json   packages and exact versions
│   ├── vite.config.ts            development server, proxy, Vitest
│   ├── playwright.config.ts      browser tests
│   ├── src/app/                  start and router
│   ├── src/layouts/              frames of the pages
│   ├── src/features/             screens: account, agents, assistant, auth, b2b, catalogue, checkout, feeds, merchant,
│   │                             operations, orders, quotes, search
│   ├── src/components/           building blocks
│   ├── src/hooks/                useAction, useForm, useCategories
│   ├── src/api/                  requests to the backend
│   ├── src/types/                generated data types
│   ├── src/utils/                money, dates, form rules
│   └── e2e/                      Playwright stories
└── docs/
    ├── images/screenshots/       screens of the application
    ├── images/diagrams/          the most important diagrams as pictures
    └── samples/                  an example product feed
```

## Files to read first
| File | Why |
|---|---|
| `backend/app/services/pricing_service.py` | Short, and used everywhere |
| `backend/app/services/reservation_service.py` | Row locks |
| `backend/app/services/quote_service.py` | The centre of the shopping side |
| `backend/app/agents/gateway.py`, `context.py`, `tools.py` | The special idea of the project |
| `backend/app/ai/rule_parser.py`, `assistant.py` | How a sentence becomes filters |
| `backend/app/db/session.py` | Row-level security |
| `frontend/src/app/router.tsx` | All screens and their roles |

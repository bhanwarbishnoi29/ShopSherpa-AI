# System architecture

## 1. The short version
ShopSherpa is a **modular monolith**: one React application, one FastAPI application, one PostgreSQL database. "Modular" means that the code
is divided into clear parts. "Monolith" means that these parts run as one program, which is easier to test and to host.

There are two doors on purpose. **People** come through the website with a session. **AI agents** come through the Agent Gateway with their own
limited permission. Behind the doors both use the same prices, the same stock and the same rules.

## 2. High-level architecture
```mermaid
flowchart TB
  subgraph Outside
    B[Shopper, company buyer]
    M[Merchant, supplier]
    O[Operator]
    X[External AI agent, for example Mitra]
  end
  W[React website]
  subgraph API[FastAPI application]
    R[People door: /api/v1]
    G[Agent Gateway: /agent/v1]
    AI[Buyer assistant]
    S[Services: pricing, quotes, payments, orders, feeds, sourcing]
    REP[Repositories]
  end
  J[Background jobs: same code, own process]
  DB[(PostgreSQL 16 with row-level security)]
  F[File storage: local folder]
  L[Language model: optional, not configured]
  P[Payment partner: simulated]
  D[Delivery partner: simulated]
  B --> W
  M --> W
  O --> W
  W -- session cookie --> R
  X -- agent token --> G
  R --> AI
  R --> S
  G --> S
  S --> REP
  REP --> DB
  J --> S
  AI -.-> L
  S --> F
  P -- signed message --> R
  D -- signed message --> R
```

## 3. Every component in simple words
| Component | What it does | If it fails |
|---|---|---|
| React website | Screens for all roles. It never decides about money or rights | The user sees an error message and can try again |
| People door `/api/v1` | Checks the session and the role, then calls a service | Refuses when it is not sure |
| Agent Gateway `/agent/v1` | Checks each call of an agent and writes a log | The shop for people continues |
| Buyer assistant | Turns a sentence into filters with rules. A model may help | The rules or word search answer |
| Services | All business rules | The whole request is rolled back |
| Repositories | Database queries that always contain the owner | – |
| Background jobs | Large imports, expiry, refunds, late parcels, clean-up | Requests check expiry themselves too |
| PostgreSQL | Every record that must survive | Without it the application cannot work |
| File storage | Feed files, pictures, documents | The upload must be repeated |
| Payment and delivery adapter | One small file for each partner, so that a real partner can replace the simulation | A quiet payment is checked after 10 minutes |

**Do not mix up two names.** The *Agent Gateway* lets programs from outside in. The *AI gateway* (`app/ai/model_call.py`) is our own
controlled way to call a language model.

## 4. Frontend architecture
```mermaid
flowchart LR
  A[main.tsx] --> B[QueryClientProvider]
  B --> C[ToastProvider]
  C --> D[AuthProvider: who is signed in]
  D --> E[Router]
  E --> F[RequireRole]
  F --> G[Layout: Shop or Work]
  G --> H[Page in features/]
  H --> I[hooks: useQuery, useAction, useForm]
  I --> J[src/api: one Axios client]
  J --> K[Backend]
```
Details: [FRONTEND_ARCHITECTURE](FRONTEND_ARCHITECTURE.md).

## 5. Backend architecture
```mermaid
flowchart TB
  E[Endpoint: read the request, check the role, commit] --> SC[Schema: check the data with Pydantic]
  E --> SV[Service: business rules]
  SV --> RE[Repository: queries with owner filter]
  RE --> MO[Model: tables with SQLAlchemy]
  MO --> DB[(PostgreSQL)]
  SV --> IN[Integration: payment, delivery, model, storage]
```
Details: [BACKEND_ARCHITECTURE](BACKEND_ARCHITECTURE.md).

## 6. Database architecture
One database with 69 tables. Private tables have an owner column and a row-level security policy. The application works with the restricted
role `shopsherpa_app`. Details: [DATABASE_DESIGN](DATABASE_DESIGN.md).

## 7. AI architecture
Rules read the sentence first. Only if words remain, and a model is configured, the model is asked. Its answer must fit a schema. Everything
after that is normal code. Details: [AI_AND_AGENT_WORKFLOW](AI_AND_AGENT_WORKFLOW.md).

## 8. Agent Gateway architecture
```mermaid
flowchart LR
  A[Agent call with token, request_id, purpose, arguments] --> B{Token known and not expired?}
  B --> C{Profile and agent active?}
  C --> D{Below 60 calls a minute?}
  D --> E{Right in the profile?}
  E --> F{Arguments fit the schema?}
  F --> G[Tool: category, limits, normal service]
  G --> H[Answer without address, phone, e-mail]
  B -- no --> Q[401, no log entry because the agent is unknown]
  C -- no --> R[Refusal with a code]
  D -- no --> R
  E -- no --> R
  F -- no --> R
  G -- limit passed --> R
  H --> L[(agent_call log)]
  R --> L
```

## 9. External service integrations
| Service | Interface in the code | State |
|---|---|---|
| Language model | `integrations/llm.py`, OpenAI-compatible chat | Optional. Not configured. Tested with fake answers |
| Payment partner | `integrations/payment.py` | Simulated. It sends the same signed messages that a real partner would send |
| Delivery partner | `integrations/delivery.py` | Simulated. Merchants record steps, or a signed message arrives |
| File storage | `integrations/storage.py` | Local folder `backend/var/uploads` |
| Feed address of a merchant | `integrations/feed_source.py` | Real download, only `https` and only public addresses |
| SMS and e-mail | `code_service.py`, `notification_service.py` | Simulated. Codes and messages appear in the website |

## 10. Authentication and authorization
```mermaid
sequenceDiagram
  actor U as User
  participant W as Website
  participant A as FastAPI
  participant D as PostgreSQL
  U->>W: e-mail and password
  W->>A: POST /api/v1/auth/login
  A->>D: failed attempts in the last 15 minutes?
  A->>A: compare with the Argon2id hash
  A->>D: save the hash of a new random session value
  A-->>W: cookie shopsherpa_session (HttpOnly, SameSite=Lax) and the user
  W->>W: open the start page of the role
  W->>A: next request, the browser adds the cookie
  A->>D: session valid? load the user
  A->>A: same website? role allowed? below 120 requests a minute?
  A->>D: set role shopsherpa_app and the organization for this transaction
  D-->>A: only rows of this organization
```
- **Authentication** answers "Who are you?" It is the cookie for people and the token for agents.
- **Authorization** answers "May you do this?" It is the role check, the owner filter, row-level security, and the rights of an agent.

## 11. Data flow of one purchase
```mermaid
sequenceDiagram
  actor Buyer
  participant Web as React
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Pay as Payment partner (simulated)
  Buyer->>Web: "750 watt mixer grinder under 4000"
  Web->>API: POST /search
  API-->>Web: filters, ranked offers, reasons
  Buyer->>Web: Choose
  Web->>API: POST /quotes with Idempotency-Key
  API->>DB: lock offer, reserve stock, save quote with fingerprint
  Buyer->>Web: Approve and pay ₹3,499
  Web->>API: POST /quotes/{id}/approve with total and address
  API->>DB: compare price again, save the approval
  Pay->>API: POST /integrations/payment-events, signed
  API->>DB: check signature, age and amount, create one order, lower the stock
  API-->>Web: order number
```
The order is created by the partner's signed message and not by the browser, because a browser can be closed or changed.

## 12. Why this architecture?
| Choice | Reason | Other way |
|---|---|---|
| One application | Orders, stock and money need one transaction | Microservices would need complicated agreements between databases |
| Jobs in PostgreSQL | No extra service to install | Redis with Celery, useful with much more volume |
| Prices in one file | Two calculators would disagree one day | Calculation in search, checkout and agent separately |
| Adapters for partners | The simulation can be replaced in one place | Calls spread over the code |

When the project grows, search and the agent gateway are the first candidates for their own service. More reasons: [DECISIONS](DECISIONS.md).

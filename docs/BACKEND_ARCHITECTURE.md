# Backend architecture

FastAPI with SQLAlchemy. All paths start in `backend/`.

## 1. Folder structure
```text
backend/
├── app/
│   ├── main.py            creates the application: middleware, errors, routes, jobs, built website
│   ├── api/v1/endpoints/  the addresses, one file for each topic
│   ├── schemas/           Pydantic models for requests and answers
│   ├── services/          the business rules
│   ├── repositories/      database queries with the owner filter
│   ├── models/            the tables
│   ├── db/                session, base class, migrations
│   ├── core/              settings, permissions, errors, encryption, log
│   ├── ai/                sentence to filters, prompts, model calls
│   ├── agents/            gateway, context (limits) and tools
│   ├── integrations/      payment, delivery, model, storage, feed address
│   ├── jobs/              background work
│   └── utils/             money, time, calendar, GST and barcode checks
├── scripts/               demo data, Mitra, MCP adapter, load test, type generator
└── tests/                 unit and integration tests
```

## 2. The application (`main.py`)
`create_app()` does this in order: start the log, add the request log with a request number, allow only the configured website (CORS), register
the error handlers, add the routes, and, if `STATIC_DIR` is set, serve the built website.

## 3. Layers
| Layer | May do | May not do |
|---|---|---|
| Endpoint | Read the request, name the allowed role, call a service, `commit` | Business rules |
| Schema | Check types, lengths and allowed values. Unknown fields are refused | Read the database |
| Service | Rules, calculations, `flush`, audit entries | Know about HTTP requests |
| Repository | Queries, always with the owner | Decide something |
| Model | Tables, relations, database rules | – |

Example, `POST /api/v1/quotes`:
```python
@router.post("/quotes", response_model=s.QuoteOut, status_code=201, tags=["Quotes"])
def create_quote(data: s.QuoteCreate, user: Consumer, db: DB, key: IdempotencyKey = None):
```
- `data: s.QuoteCreate` checks the request.
- `user: Consumer` allows only shoppers. Everybody else gets 401 or 403.
- `db: DB` opens one database session for this request.
- `key` reads the header `Idempotency-Key`.

## 4. How a request travels
```mermaid
sequenceDiagram
  participant F as React
  participant M as Middleware
  participant P as Permissions
  participant E as Endpoint
  participant S as Service
  participant D as PostgreSQL
  F->>M: POST /api/v1/quotes
  M->>M: give the request a number, start the clock
  M->>P: read the cookie
  P->>D: session valid? which user?
  P->>D: SET LOCAL ROLE and organization
  P->>E: user with the right role
  E->>E: Pydantic checks the body
  E->>S: create_quote(...)
  S->>D: lock the offer, reserve stock, save the quote
  S-->>E: quote
  E->>D: COMMIT
  E-->>F: 201 with JSON
  Note over E,D: An error before COMMIT undoes everything
```

## 5. Services
| Group | Files | Main task |
|---|---|---|
| Price and search | `pricing_service`, `search_service`, `ranking_service`, `stock_service`, `reliability_service` | Totals, filters, points, freshness |
| Buying | `quote_service`, `reservation_service`, `approval_service`, `cart_service`, `payment_service`, `order_service`, `refund_service`, `return_service` | From quote to refund |
| Merchant and catalogue | `merchant_service`, `catalogue_service`, `quality_service`, `match_service`, `join_service` | Registration, products, matching |
| Feeds | `feed_reader`, `feed_rows`, `feed_service`, `feed_publisher` | Read, check, run, write |
| Agents | `agent_profile_service`, `agent_spend_service`, `code_service` | Consent, limits, one-time codes |
| Companies | `rfq_service`, `supplier_quote_service`, `comparison_service`, `scoring_service`, `award_service`, `budget_service`, `purchase_order_service`, `matching_service` | From request to three-way match |
| Helpers | `audit_service`, `notification_service`, `idempotency_service`, `file_service`, `export_service`, `auth_service`, `operations_service` | Used by the others |

## 6. Pydantic schemas
Request models inherit from `In`: unknown fields are refused, and spaces at the ends are removed. Answer models inherit from `Out`. Shared
types such as `Pincode`, `Paise` and `Quantity` are in `schemas/common.py`. The same tool checks the answer of a language model and the
settings.

## 7. Database models and sessions
- 69 SQLAlchemy classes in `models/`. `IdMixin` adds the UUID, `CreatedMixin` adds the times.
- `db/session.py` starts each transaction with the restricted role and the organization of the caller.
- One request has one session. Services `flush` (send to the database), endpoints `commit` (make it final). There are two planned
  exceptions: the gateway saves its own log, and an expired quote is saved before the request is refused.

## 8. Authentication and authorization
`core/permissions.py` is the only place that decides who the caller is.

| Name in the code | Allowed roles |
|---|---|
| `Consumer` | consumer |
| `Buyer` | consumer, requester (may connect an agent) |
| `Seller` | merchant, catalogue_manager, supplier |
| `MerchantOwner` | merchant, supplier |
| `Requester`, `Approver`, `BusinessUser` | requester; approver; both |
| `OrgAdmin` | requester, merchant, supplier |
| `Operator` | operator |
| `OptionalUser` | also visitors, for the search |

## 9. Error handling
Business rules raise `AppError(status, code, message)`. One handler turns every error into the same JSON:
```json
{"error": {"code": "SEALED_UNTIL", "message": "Quotations open at 19:38 on 03 Jan 2027", "fields": [], "details": {}, "request_id": "req_45463f8f00"}}
```
| Case | Answer |
|---|---|
| Broken JSON | 400 `BAD_REQUEST` |
| Wrong field | 422 `VALIDATION_ERROR` with the field names, without the rejected value (it may be a password) |
| Rule of the database is hit | 409 `CONFLICT` |
| Unknown error | 500 `INTERNAL_ERROR`. The details are only in the log |

`request_id` connects the message on the screen with the line in the log.

## 10. Background jobs
`jobs/housekeeping.py` runs every 5 seconds. Each task has its own transaction, so one problem does not stop the others.

| Task | How often |
|---|---|
| End quotes after 15 minutes and free the stock | 5 seconds |
| Close requests for quotation after the deadline | 5 seconds |
| Send refunds and ask if they arrived | 5 seconds |
| Ask about payments without a message for 10 minutes | 5 seconds |
| Cancel orders that the merchant did not accept in 4 working hours | 5 seconds |
| Start scheduled feeds, run large imports from the `job` table | 5 seconds |
| Late and quiet parcels, reminder before an agent permission ends, delete old data | 10 minutes |

`dev.sh` starts the jobs as their own process (`RUN_JOBS_IN_WEB=false`). Locked rows are skipped, so several job processes would not disturb each
other.

## 11. Helper scripts
| Script | Purpose |
|---|---|
| `scripts/seed.py`, `demo_data.py` | Demo data |
| `scripts/mitra_agent.py` | The example agent, a separate program |
| `scripts/mcp_adapter.py` | The same tools for programs that speak MCP |
| `scripts/load_test.py` | Performance test T-22 |
| `scripts/make_types.py` | TypeScript types from the schemas |

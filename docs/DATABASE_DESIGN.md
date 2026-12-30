# Database design

Every table with all columns, types, keys and rules is in [DATABASE_TABLES](DATABASE_TABLES.md). That page was generated from the code. This page
explains the ideas.

## 1. Technology
**PostgreSQL 16**, reached with SQLAlchemy 2 and the driver psycopg 3. Numbers: **69 tables, 692 columns, 116 foreign keys**, 3 migrations.

Why PostgreSQL?
- **Transactions and row locks.** Holding the last piece for one buyer needs both.
- **Rules inside the database.** It refuses a second order for a quote, even if the code has a bug.
- **Row-level security.** The database itself hides other organizations' rows.
- **JSONB** for data whose shape varies, such as search filters and category facts.

A document database would make these money and stock rules harder to guarantee.

## 2. Rules for every table
- The primary key `id` is a UUID. Nobody can guess the next one. Readable numbers such as `ORD-2026-0001` are only for people.
- Money is `BIGINT` in **paise**. `0.1 + 0.2` is not exactly `0.3` with decimal numbers in a computer; paise are always exact.
- Times are stored with a time zone and shown in Asia/Kolkata.
- Foreign keys have an index.
- States such as `open` or `shipped` have a CHECK rule with the allowed words.

## 3. Entity relationship diagram: overview
```mermaid
erDiagram
  organization ||--o{ app_user : employs
  organization ||--o| merchant : "sells as"
  merchant ||--o{ offer : makes
  product ||--o{ variant : "comes as"
  variant ||--o{ offer : "sold through"
  app_user ||--o{ quote : asks
  offer ||--o{ quote_line : "is quoted in"
  quote ||--o| customer_order : becomes
  app_user ||--o{ agent_profile : permits
  agent_profile |o--o{ quote : prepares
  organization ||--o{ rfq : owns
  merchant ||--o{ supplier_quote : answers
  rfq ||--o{ supplier_quote : receives
  rfq ||--o| purchase_order : "ends in"
```
`||--o{` means "one to many". `||--o|` means "one to at most one".

## 4. ERD: people, shops and catalogue
```mermaid
erDiagram
  organization {
    uuid id PK
    varchar name
    varchar kind
  }
  app_user {
    uuid id PK
    uuid org_id FK
    varchar email UK
    varchar password_hash
    varchar role
    bigint spending_limit_paise
  }
  merchant {
    uuid id PK
    uuid org_id FK
    varchar display_name
    varchar status
    text gstin_encrypted
  }
  category {
    uuid id PK
    varchar slug UK
    jsonb attribute_schema
  }
  product {
    uuid id PK
    uuid category_id FK
    varchar brand
    varchar model
    bigint version
  }
  variant {
    uuid id PK
    uuid product_id FK
    varchar name
    varchar gtin UK
  }
  product_attribute {
    uuid id PK
    uuid variant_id FK
    varchar name
    numeric value_num
    varchar source
    varchar status
  }
  offer {
    uuid id PK
    uuid merchant_id FK
    uuid variant_id FK
    bigint price_paise
    bigint stock_qty
    bigint reserved_qty
    timestamptz stock_updated_at
  }
  organization ||--o{ app_user : employs
  organization ||--o| merchant : "sells as"
  app_user ||--o{ user_session : "signs in with"
  merchant ||--o{ merchant_document : proves
  merchant ||--o{ merchant_bank_account : "is paid to"
  merchant ||--o{ merchant_score : "is rated by"
  merchant ||--o{ delivery_rule : delivers
  merchant ||--o| return_rule : promises
  category ||--o{ product : groups
  product ||--o{ variant : "comes as"
  variant ||--o{ product_attribute : "described by"
  merchant ||--o{ offer : makes
  variant ||--o{ offer : "sold through"
  offer ||--o{ price_step : "bulk price"
  offer ||--o{ price_history : remembers
```

## 5. ERD: feeds
```mermaid
erDiagram
  merchant ||--o{ feed : owns
  feed ||--o| feed_mapping : "columns"
  feed ||--o{ feed_run : "is run"
  feed_run ||--o{ feed_row_error : reports
  feed_run ||--o{ offer_change : writes
  offer ||--o{ offer_change : "is changed"
  merchant ||--o{ match_decision : "waits for"
  product ||--o{ match_decision : "may be the same"
```

## 6. ERD: quote, payment, order
```mermaid
erDiagram
  quote {
    uuid id PK
    uuid buyer_user_id FK
    uuid merchant_id FK
    uuid agent_profile_id FK
    varchar status
    bigint total_paise
    varchar content_hash
    timestamptz expires_at
  }
  payment_intent {
    uuid id PK
    uuid quote_id FK
    bigint amount_paise
    bigint refunded_paise
    varchar status
  }
  customer_order {
    uuid id PK
    uuid quote_id FK
    varchar order_no UK
    varchar status
    jsonb snapshot
  }
  app_user ||--o{ quote : asks
  quote ||--|{ quote_line : contains
  quote ||--o{ stock_reservation : holds
  quote ||--o| approval : needs
  quote ||--o{ payment_intent : "paid by"
  payment_intent ||--o{ payment_event : receives
  payment_intent ||--o{ refund : "gives back"
  quote ||--o| customer_order : becomes
  customer_order ||--|{ order_line : contains
  customer_order ||--o{ shipment : "sent as"
  customer_order ||--o{ shipment_event : tracked
  customer_order ||--o{ return_request : "may have"
  return_request ||--|{ return_line : contains
```

## 7. ERD: AI agents
```mermaid
erDiagram
  agent_app {
    uuid id PK
    varchar name
    varchar client_id UK
    varchar status
  }
  agent_profile {
    uuid id PK
    uuid user_id FK
    uuid agent_app_id FK
    varchar status
    timestamptz expires_at
  }
  agent_profile_version {
    uuid id PK
    uuid profile_id FK
    jsonb scopes
    jsonb category_slugs
    bigint per_order_limit_paise
    bigint monthly_limit_paise
    text consent_text
  }
  agent_app ||--o{ agent_profile : "connected as"
  app_user ||--o{ agent_profile : permits
  agent_profile ||--|{ agent_profile_version : "rules over time"
  agent_profile ||--o{ agent_auth_code : "starts with"
  agent_profile ||--o{ agent_token : "short-lived key"
  agent_profile ||--o{ agent_call : logs
  agent_profile ||--o{ agent_spend : counts
  quote ||--o| agent_spend : "is counted in"
```

## 8. ERD: company sourcing
```mermaid
erDiagram
  rfq {
    uuid id PK
    uuid org_id FK
    varchar rfq_no
    varchar status
    timestamptz deadline_at
    bigint weight_price
  }
  supplier_quote_version {
    uuid id PK
    uuid supplier_quote_id FK
    bigint version
    bigint landed_paise
    bigint delivery_days
    boolean is_late
  }
  organization ||--o{ rfq : owns
  organization ||--o{ org_budget : plans
  rfq ||--|| rfq_line : asks
  rfq ||--o{ rfq_delivery : "goes to"
  rfq ||--o{ rfq_supplier : invites
  merchant ||--o{ rfq_supplier : "is invited"
  rfq ||--o{ rfq_question : "is asked"
  rfq ||--o{ supplier_quote : receives
  supplier_quote ||--|{ supplier_quote_version : versions
  rfq ||--o| award : decides
  rfq ||--o| purchase_order : "ends in"
  purchase_order ||--o{ goods_receipt : "goods arrive"
  purchase_order ||--o{ supplier_invoice : "is billed"
```

## 9. The most important tables in simple words
| Table | In simple words |
|---|---|
| `organization` | The owner of private data. A consumer gets a personal organization |
| `app_user` | A person who can sign in, with one role |
| `merchant` | A seller. The same record is used for shop merchants and B2B suppliers |
| `category` | A category, its search words in English and Hindi, and which facts its products have |
| `product` | Shared catalogue record. Everyone can see it; only the creating organization or an operator edits it |
| `variant` | One version of a product, for example Red, 3 jars |
| `offer` | One merchant's price and stock for one variant |
| `feed` | A merchant's named product file. New versions of the file are uploaded to the same feed |
| `feed_run` | One test or publishing of a feed file, with counts |
| `match_decision` | Are two descriptions the same product? 90 points join, 70 to 89 wait for an operator |
| `search_session` | What was asked and shown. It never says who asked. Rows without an agent are deleted after 90 days |
| `quote` | A price held for 15 minutes. open -> approved -> payment_pending -> ordered, or rejected/expired/cancelled/replaced. A failed payment goes back to open: the quote stays valid for the rest of its time |
| `stock_reservation` | Pieces that are held for one quote until it ends |
| `approval` | Proof that a human said yes to one exact amount, with a copy of what the page showed |
| `payment_intent` | One try to pay a quote |
| `payment_event` | provider_event_id is unique, so a repeated message is processed only once |
| `customer_order` | A paid order of a shopper. One for each quote |
| `shipment` | One parcel. An order can have several; it is complete when all have arrived |
| `return_request` | A buyer wants to send something back: reason, solution, state |
| `refund` | 'approved' does not mean the money has arrived: requested -> approved -> sent_to_partner -> completed |
| `agent_app` | An outside AI assistant that applied to use the gateway. An operator reviews it |
| `agent_profile` | One buyer's permission for one agent |
| `agent_profile_version` | Permissions are never edited in place: each change adds a version, so history is provable |
| `agent_call` | Every tool call, allowed or refused, with the reason |
| `agent_spend` | Counts towards the monthly limit while open (approval asked) or spent (ordered) |
| `rfq` | Request for quotation, owned by the buying company |
| `supplier_quote_version` | landed_paise excludes GST; total_paise includes it. The two are never mixed |
| `award` | The recommended supplier and the company's decision on it |
| `purchase_order` | The formal order of a company to a supplier |
| `audit_event` | Append-only history: a database trigger refuses UPDATE and DELETE |
| `idempotency_key` | The key and answer of a request, so that a repeat gets the same answer |
| `job` | Background work. A job is tried again twice, then it stays visible as failed |
| `ai_call` | Every call to a language model: which prompt version, cost, time, and whether the answer was valid |

## 10. Constraints that protect the business
| Rule | How |
|---|---|
| No overselling | `offer`: CHECK `reserved_qty >= 0 and reserved_qty <= stock_qty` |
| Selling price not above MRP | CHECK on `offer` |
| One order for one quote | `customer_order.quote_id` UNIQUE |
| A repeated payment message does nothing | `payment_event.provider_event_id` UNIQUE |
| One successful and one waiting payment for a quote | two partial UNIQUE indexes on `payment_intent` |
| One active connection for a buyer and an agent | partial UNIQUE index on `agent_profile` |
| A file is published once in a feed | partial UNIQUE index on `feed_run` |
| Weights are 100 together | CHECK on `rfq` |
| History cannot be changed | no UPDATE or DELETE right for the application role, and a trigger, on `audit_event` |

A **partial** index applies only to some rows. Example: many failed payments may exist for a quote, but only one successful payment.

## 11. Indexes for speed
| Index | Helps |
|---|---|
| Trigram index on brand + name + model, and on the variant name (`pg_trgm`) | Finding parts of words in 30,000 products |
| `product (category_id, model)` | Matching of feed rows |
| `product_attribute (name, value_num)` | Filters such as 750 W |
| `stock_reservation (offer_id, expires_at)` | Finding active reservations |
| `agent_call (profile_id, created_at)` | Counting calls in the last minute |
| `agent_spend (profile_id, month)` | Month total of an agent |

## 12. Data isolation between companies
```mermaid
flowchart LR
  A[Request] --> B[Session: which organization?]
  B --> C["SET LOCAL ROLE shopsherpa_app<br/>app.org_id, app.merchant_id"]
  C --> D[Repository adds the owner to the query]
  D --> E{Policy of PostgreSQL: is it your row?}
  E -- yes --> F[Row]
  E -- no --> G[The row does not exist for you: 404]
```
There are two barriers: the owner filter in the repository, and row-level security in the database. 17 tables have a policy: `quote`,
`customer_order`, `purchase_order`, `cart_item`, `address`, `notification`, `stored_file`, `org_budget`, `feed`, `merchant_bank_account`,
`merchant_document`, `rfq`, `supplier_quote`, `supplier_quote_version`, `agent_profile`, `payment_intent`, `audit_event`.

- **Sealed prices:** before the deadline only the supplier who wrote a price can read it. Not the buyer, not the operator, not even system
  steps.
- **System scope:** the operator, and a few steps such as telling a merchant about a new order, need rows of others. The code opens this scope
  only around those lines.
- **Shared on purpose:** products, categories and offers are readable for everybody.
- **Honest limit:** detail tables such as `order_line` or `rfq_line` have no policy of their own. They are reached through their protected
  parent and the repository functions.

## 13. Reserving the last piece
1. Lock the offer row (`SELECT … FOR NO KEY UPDATE`).
2. Free pieces = `stock_qty − reserved_qty`.
3. Add the reservation and raise `reserved_qty`. 4. Commit, and the lock is gone.

A second buyer waits at step 1 and then sees that nothing is left. This lock lets searches go on. The stronger lock `FOR UPDATE` caused a deadlock
between an import and searches; the load test found it.

## 14. Migrations
| File | Content |
|---|---|
| `0001_initial_schema.py` | The first 47 tables |
| `0002_append_only_audit.py` | Trigger: `audit_event` cannot be changed or deleted |
| `0003_prd_alignment.py` | Everything from the PRD audit: new tables and columns, moves old data, row-level security, trigram indexes. It cannot be undone automatically; a backup is needed to go back |

`alembic upgrade head` runs what is missing. `dev.sh` does it at every start.

## 15. Demo data
`python -m scripts.seed` creates it. `./scripts/reset-db.sh` deletes everything and creates it again.

| What | Number |
|---|---|
| Users | 14, with 7 kinds of roles |
| Merchants | 3 shops and 5 suppliers |
| Categories | 4 main, 6 below them |
| Products | 12 with 15 variants |
| Shop offers | 23, and 3 business offers |
| Requests for quotation | 2: the PRD example with three answers, and an open one |
| Agents | Mitra (approved) and QuickBuy Bot (waiting for review) |

All names are invented. The numbers of the PRD examples are in `scripts/demo_data.py`.

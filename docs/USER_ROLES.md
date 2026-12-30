# User roles and their workflows

The demo password of all accounts is in the [README](../README.md#demo-accounts). It works only in your local demo database.

## 1. Why one login page for all roles?
1. **One person, one identity.** The system finds the account by the e-mail. The role is stored in the database, so the user need not choose it.
2. **Safer.** If the page asked "Are you an operator?", a person could try to choose a stronger role. Here the server decides.
3. **Less code.** One place for the password check, the lock after five wrong passwords, and the session.
4. **It reveals nothing.** The message for a wrong password and an unknown e-mail is the same.

After sign-in the website opens the start page of the role (`homeFor` in `AuthContext.tsx`).
```mermaid
flowchart LR
  L[One sign-in page] --> S[Server checks e-mail and password]
  S --> R{Role in the database}
  R -- consumer --> A["/ shop"]
  R -- merchant or catalogue_manager --> B["/merchant tasks"]
  R -- supplier --> C["/supplier quotation requests"]
  R -- requester or approver --> D["/business dashboard"]
  R -- operator --> E["/operations overview"]
```

The database has **seven** role names. Six are the roles below. The seventh, `catalogue_manager`, is a helper of the merchant and is explained there.

## 2. Who may do what?
| Action | Consumer | Merchant | Supplier | Requester | Approver | Operator |
|---|---|---|---|---|---|---|
| Search and see products | yes | yes | yes | yes, also business prices | yes, also business prices | yes |
| Buy in the shop | yes | – | – | – | – | – |
| Connect an AI agent | yes | – | – | yes, drafts only | – | – |
| Products, offers, feeds, orders | – | own shop | own shop | – | – | – |
| Answer requests for quotation | – | – | invited ones | – | – | – |
| Create and send requests | – | – | – | yes | – | – |
| Recommend a supplier | – | – | – | yes | – | – |
| Approve a purchase | own one | – | – | only below the own limit | yes, never the own recommendation | – |
| Review merchants, agents, joins | – | – | – | – | – | yes |
| Change prices or orders of others | – | – | – | – | – | – |
| See the audit history | own | own shop | own shop | own company | own company | platform |

Visitors without an account may search and open product pages.

## 3. Consumer
**Demo:** `consumer@shopsherpa.demo` (Neha Kapoor), `consumer2@…`

- **Login:** common page, then the shop `/`.
- **Dashboard:** the shop itself: search field, categories, products.
- **Features:** search, filters, comparison, product page, price history, cart, coupon, quotes, approval, simulated payment, orders, cancel, return, help,
  addresses, agents, messages, history, delete account.
- **May not:** see other people's orders, open merchant or company pages.

```mermaid
flowchart LR
  A[Describe the need] --> B[Check the filters] --> C[Compare offers] --> D[Choose: quote for 15 minutes]
  D --> E[Approve the exact total] --> F[Simulated payment] --> G[Order and tracking] --> H[Return if needed]
```

## 4. Merchant
**Demo:** `merchant@shopsherpa.demo` (Ashok Deshpande, owner of Sahyadri Home Store), `merchant2@…`, `merchant3@…`
**Helper:** `catalogue@shopsherpa.demo` (Pallavi Joshi, catalogue manager)

- **Login:** common page, then the task list `/merchant`.
- **Dashboard:** what to do first (orders to accept, returns to answer, hidden products), new orders, sales of 30 days, data quality, reliability with its
  calculation.
- **Features:** products, offers and stock, price steps, feeds, orders, packing slip, returns, delivery and return rules, coupons, bank account (simulated token),
  API secret, users.
- **Owner only:** business details, bank account, API secret, settings, users. The catalogue manager sees tasks, orders, returns, products, offers and feeds.
- **May not:** sell before the operator has approved the shop, change a shared product without a correction request.

```mermaid
flowchart LR
  A[Register] --> B[Business details and proofs] --> C[Operator approves] --> D[Delivery and return rules]
  D --> E[Upload a feed or add products] --> F[Accept orders in 4 working hours] --> G[Pack, send] --> H[Answer returns]
```

## 5. Business requester
**Demo:** `requester@shopsherpa.demo` (Imtiaz Khan, Trimurti Warehousing, limit ₹1,00,000)

- **Login:** common page, then `/business`.
- **Dashboard:** requests that wait for approval, wait for suppliers, or are ready to compare.
- **Features:** draft from one sentence, request with places and weights, suppliers, questions, comparison, one round of revised offers, recommendation, purchase
  order, goods receipt, three-way match, reports, budgets, team, an agent that may only draft.
- **May not:** see prices before the deadline, approve above the own limit, avoid the limit with several small orders (14-day rule).

```mermaid
flowchart LR
  A[Describe the need] --> B[Invite suppliers] --> C[Wait until the deadline] --> D[Compare points and conditions]
  D --> E[Recommend with a reason] --> F{Above my limit?}
  F -- yes --> G[Approver decides]
  F -- no --> H[Create the purchase order]
  G --> H
  H --> I[Record the goods] --> J[Three-way match]
```

## 6. Approver
**Demo:** `approver@shopsherpa.demo` (Shalini Nair)

- **Login:** common page, then `/business`.
- **Dashboard:** purchases that wait for a decision.
- **Features:** see amount, supplier, reason, alternatives, budget and warnings on one page; approve, ask a question, reject with a comment; include a late
  quotation; reports.
- **May not:** create requests, or approve a recommendation that the same person made.

```mermaid
flowchart LR
  A[Message: a purchase waits] --> B[Read reason, checks and comparison] --> C{Decision}
  C -- approve --> D[Requester can create the order]
  C -- ask --> E[Requester answers] --> B
  C -- reject with comment --> F[Requester can recommend again]
```

## 7. Supplier
**Demo:** `supplier1@…` Prakash Lighting, `supplier2@…` Ujjwal Electricals, `supplier3@…` Nova Lumen, `supplier4@…` Kiran Lights, `supplier5@…` Tejas Electric

- **Login:** common page, then the inbox `/supplier`.
- **Dashboard:** requests that wait, quoted ones, won ones.
- **Features:** ask a question, send a quotation (price for a piece or a box, quantity, freight, days, warranty, validity), change it until the deadline, decline, see
  purchase orders, send an invoice. A supplier is also a merchant and has the shop menu.
- **May not:** see who else is invited, other prices, or the approval steps inside the company. The supplier sees only "won" or "not selected".

```mermaid
flowchart LR
  A[New request] --> B[Ask a question] --> C[Send a sealed quotation] --> D[Change it before the deadline]
  D --> E{Result} -- won --> F[Purchase order] --> G[Deliver] --> H[Send the invoice]
```

## 8. Operator (administrator of the platform)
**Demo:** `operator@shopsherpa.demo` (Rohini Kale)

- **Login:** common page, then `/operations`.
- **Dashboard:** open reviews, cases, stopped feeds, agent calls, estimated AI cost of 24 hours.
- **Features:** approve, send back or close merchants; decide product joins and corrections; reported pictures; approve, pause or stop agents with a note; close cases;
  read the audit history.
- **May not:** change prices or orders, see sealed prices, create other operators. The first operator of a real system must be created by hand.

```mermaid
flowchart LR
  A[Overview] --> B[Merchant with review marks] --> C[Approve or send back with a note]
  A --> D[Product match with 70 to 89 points] --> E[Join or keep separate]
  A --> F[Agent with warnings] --> G[Pause or stop with a note, buyers see it]
  A --> H[Case, for example a wrong payment amount] --> I[Close with a note]
```

## 9. How accounts are created
| Role | How |
|---|---|
| Consumer, merchant, supplier, requester | "Create an account" on the website |
| Catalogue manager | Merchant owner adds the user under "Users" |
| Approver, second requester | Requester adds the user under "Team" |
| Operator | Not possible on a screen, on purpose |

# Project overview

## 1. What is ShopSherpa AI?
ShopSherpa AI is a commerce platform for people, companies and AI assistants. Merchants publish products once. Buyers describe what they
need in normal words. The platform finds offers from several sellers and compares the **full cost until the door**, not only the price on
the label. An outside AI agent may search and prepare a purchase, but **a person always gives the final approval**.

It has two sides:
- **B2C** (business to consumer): a person buys one product.
- **B2B** (business to business): a company asks several suppliers for a quotation, compares them, and creates a purchase order.

## 2. Which problem does it solve?
| Problem | What ShopSherpa does |
|---|---|
| The cheapest price is often not the cheapest purchase, because delivery is added later | It calculates the landed cost (price + delivery − discount) before the buyer chooses |
| Stock numbers are old, and a paid product is not there | It shows how old each number is, and reserves stock for 15 minutes when the buyer is serious |
| Sellers describe the same product in different words | It gives matching points and joins the descriptions to one product |
| An AI assistant with your password could do everything you can do | It gives the assistant its own limited permission that can be stopped at once |
| Companies compare quotations by hand in different formats | All suppliers answer in one form; prices stay sealed until the deadline; code calculates points |
| A broken file can empty a shop | A file with 40% fewer rows stops, and a price jump above 50% waits for a person |

## 3. Why was it developed?
It is an internship evaluation project for AI MILL. AI MILL gave a product requirements document (PRD, 73 pages). The PRD describes a
fictional merchant, Sahyadri Home Store, a shopper, Neha, her assistant Mitra, and a company that needs 500 LED lamps. All of these
people and companies are invented.

## 4. Objectives
1. Turn a sentence into exact filters, and always show real products.
2. Calculate price, stock, ranking and limits with tested code, never with a language model.
3. Let external AI agents take part safely.
4. Support a complete company purchase from request to three-way match.
5. Keep the data of different companies apart, and keep a history that the application cannot change or delete.
6. Prove the rules with automatic tests.

## 5. Target users
| User | Need |
|---|---|
| Consumer | Find the right product at the real price, with or without an AI assistant |
| Merchant and catalogue manager | Sell without typing products again and again; know what to do first |
| Company requester and approver | Compare suppliers fairly and document the decision |
| Supplier | Answer requests without other suppliers seeing the price |
| Platform operator | Check merchants, agents and difficult product matches |
| Developer of an AI agent | A clear interface instead of clicking through a website |

## 6. Main features
**Shopping:** search in English, Hindi and mixed text; editable filters; ranking with points and reasons; comparison of up to three
offers; quotes for 15 minutes; coupons; cart; approval page; simulated payment; tracking; returns and refunds; price history; substitutes.

**AI agents:** consent page; rights; categories; limits for one order and one month; activity list; stop button; six tools; MCP adapter.

**Merchants:** registration and review; tasks; CSV, Excel, JSON, web address and signed API feeds; column mapping; test run; error report;
orders; returns; delivery and return rules; users.

**Companies:** requests for quotation; sealed prices; questions; one round of revised offers; points; approval; budget; purchase order;
goods receipt; invoice; three-way match; PDF and Excel export.

**Platform:** merchant review; product joins; corrections; agent review and warnings; cases; audit history.

## 7. What is different from a normal e-commerce website?
| Normal shop | ShopSherpa AI |
|---|---|
| One seller, or paid places in the list | Several sellers with one public formula. Nobody can pay for a better place |
| Shows the product price first | Shows the landed cost and the arrival date first |
| Search with word lists | Understands a sentence and shows the filters that it understood |
| An AI assistant would need your login | The assistant has its own identity, rights and limits |
| The browser says "paid" | Only a signed message of the payment partner creates an order |
| Consumers only | Also sealed company sourcing with approval |

## 8. Real-world applications
- A marketplace for small local shops that have only a stock file.
- A purchasing tool for small and medium companies.
- A safe interface for AI shopping assistants on top of an existing shop.
- The feed module alone, to check product files.

These are possible uses. The project has no real customers.

## 9. Scope: what is real, simulated, incomplete or planned
| State | What |
|---|---|
| **Implemented and tested** | Accounts, catalogue, feeds, search and ranking, quotes, cart, approval, orders, returns, agent gateway, company sourcing, operations, audit |
| **Simulated on purpose** | Payment partner, refunds of money, SMS codes, courier, bank account token. No money moves and nothing is sent |
| **Implemented, but only tested with fake answers** | The connection to a language model. No key is configured, so the built-in rules do the work |
| **Prepared, not tested yet** | Docker image of the application, GitHub checks, cloud deployment |
| **Incomplete** | Some planned features are partial or missing. See [Current limitations](../README.md#current-limitations) |
| **Planned** | Real payment partner in test mode, e-mail and SMS, buying groups, meaning-based search |

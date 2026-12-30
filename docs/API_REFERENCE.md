# API reference

The complete, always current list with a "Try it" button is the Swagger page: **http://localhost:8000/docs**.
The tables below were generated from the code.

## Common rules
- People use `/api/v1` with the session cookie from `POST /auth/login`. Agents use `/agent/v1` with `Authorization: Bearer <agent token>`.
  The two do not work in each other's place.
- **Money:** `/api/v1` uses whole paise (fields end in `_paise`, ₹1 = 100). `/agent/v1` uses rupees such as `"3499.00"` with `"currency": "INR"`.
- **Idempotency-Key** header: needed for `POST /quotes` and `POST /quotes/{id}/approve`. The same key and body give the first answer. The same
  key with another body gives 422. Agents send `request_id` instead.
- **Lists:** `?page=1&page_size=20` (at most 100) gives `{"items": [...], "total": 42, "page": 1, "page_size": 20}`.
- **Large files** give 202 with a `job_id`. Ask `GET /jobs/{job_id}`.

| Status | Meaning |
|---|---|
| 401 | Not signed in, or the session or token has ended |
| 403 | Signed in, but not allowed, for example `HUMAN_REQUIRED`, `SCOPE_MISSING`, `SEALED_UNTIL` |
| 404 | Does not exist, or belongs to someone else. Both look the same on purpose |
| 409 | Not possible now, for example `RESERVED`, `QUOTE_EXPIRED`, `PRICE_CHANGED` |
| 422 | The data breaks a rule, for example `AREA_NOT_SERVED`, `REFUND_TOO_HIGH` |
| 423 | Sign-in is locked for 15 minutes |
| 429 | Too many requests |

## Examples
These are real answers of the running application with demo data. IDs are shortened, and nothing here is a secret. The password of the demo accounts is in the README.

### Sign in: `POST /api/v1/auth/login`
```json
{"email": "consumer@shopsherpa.demo", "password": "<demo password>"}
```
```json
{"user": {"id": "93cfe1f2…", "email": "consumer@shopsherpa.demo", "full_name": "Neha Kapoor", "role": "consumer", "organization_name": "Neha Kapoor",
  "pincode": "411038", "spending_limit_paise": 0}, "expires_at": "2026-12-30T00:08:03Z"}
```
The session itself is in the cookie `shopsherpa_session`, not in the JSON.

### Search with a sentence: `POST /api/v1/search`
```json
{"query": "750W mixer grinder under 4000 to 411038"}
```
Answer, shortened to one result:
```json
{"message": "5 matching offers", "mode": "patterns", "ranking_version": "rank-1",
 "results": [{"title": "Vayu 750 W Mixer Grinder", "variant_name": "Red, 3 jars", "merchant_name": "Deccan Appliances",
   "goods_paise": 329900, "delivery_paise": 14900, "landed_cost_paise": 344800, "promised_date": "2027-01-04", "stock_freshness": "fresh",
   "score": 99.5, "parts": {"match": 40.0, "price": 25.0, "freshness": 15.0, "reliability": 9.5, "date": 10.0},
   "why_for": "Fits everything, stock is fresh", "why_against": "Another offer arrives earlier, on Thu 31 Dec"}],
 "left_out": [{"title": "Nilgiri Turbo 750 Mixer Grinder", "merchant_name": "Deccan Appliances", "landed_cost_paise": 434800,
   "reasons": ["₹348 above your limit"]}]}
```

### Quote: `POST /api/v1/quotes` with the header `Idempotency-Key`
```json
{"items": [{"offer_id": "018d32b3…", "quantity": 1}], "deliver_to": "411038"}
```
```json
{"id": "cb183ab9…", "quote_no": "Q-1001", "status": "open", "merchant_name": "Sahyadri Home Store", "promised_date": "2026-12-31",
 "goods_paise": 349900, "delivery_paise": 0, "gst_included_paise": 53375, "total_paise": 349900, "expires_at": "2026-12-29T14:23:03Z",
 "lines": [{"title": "Vayu 750 W Mixer Grinder (Red, 3 jars)", "quantity": 1, "unit_price_paise": 349900}]}
```

### Approve: `POST /api/v1/quotes/{id}/approve` with the header `Idempotency-Key`
```json
{"approved_total_paise": 349900, "address_id": "…", "payment_method": "upi"}
```
```json
{"id": "49da1ab6…", "status": "pending", "amount_paise": 349900, "provider": "simulated", "redirect_url": "/pay/49da1ab6…",
 "message": "We are checking your payment", "order_no": null}
```
After the signed message of the partner, `GET /payments/{id}` answers `"status": "succeeded", "order_no": "ORD-2026-0001"`.

### Comparison of quotations: `GET /api/v1/rfqs/{id}/comparison`
```json
{"rfq_no": "RFQ-2026-0003", "quantity": 500, "required_days": 12, "weights": {"price": 50, "speed": 25, "reliability": 25},
 "rows": [
  {"supplier_name": "Prakash Lighting", "landed_paise": 11200000, "delivery_days": 7, "meets_date": true, "points": 96.5, "unmet": []},
  {"supplier_name": "Nova Lumen", "landed_paise": 10650000, "delivery_days": 9, "meets_date": true, "points": 92.4, "unmet": []},
  {"supplier_name": "Ujjwal Electricals", "landed_paise": 10850000, "delivery_days": 14, "meets_date": false, "points": 83.6,
   "unmet": ["14 days, required 12"]}]}
```

### Agent tool: `POST /agent/v1/tools/request_approval`
```json
{"request_id": "4f1c-22", "purpose": "User asked for a 750 W mixer", "arguments": {"quote_id": "904f9e4b…"}}
```
```json
{"status": "approval_required", "approval_url": "http://localhost:5173/approve/904f9e4b…",
 "month": {"limit": "10000.00", "used_and_open": "3448.00"}, "order_id": null}
```

### Refusals
```json
{"error": {"code": "ORDER_LIMIT", "message": "₹5,648 is above the limit of ₹4,000 for one order.",
  "fields": [{"name": "quote_id", "problem": "choose a cheaper offer, or ask the user to change the limit"}], "request_id": "req_e901e4b323"}}
```
| Case | Status and code |
|---|---|
| Agent token on the approval address | 403 `HUMAN_REQUIRED` |
| Agent asks for a television, but only Kitchen is allowed | 403 `CATEGORY_NOT_ALLOWED` |
| Agent after Stop | 401 `PROFILE_INACTIVE` |
| Prices before the deadline | 403 `SEALED_UNTIL`, "Quotations open at 19:38 on 03 Jan 2027" |
| Shopper opens a merchant page | 403 `FORBIDDEN` |
| Quote without the key | 400 `IDEMPOTENCY_KEY_REQUIRED` |

### Signed messages
Payment, delivery and merchant stock messages carry `X-Timestamp` and `X-Signature`. The signature is HMAC-SHA256 over the time and the body.
Messages older than 5 minutes are refused.

## All 156 operations

**How to read the tables.** A star (*) means "required". Names under "Response" are the Pydantic models in `backend/app/schemas`; Swagger shows all their fields.
"Anyone" includes visitors. "Merchant users" are owner, catalogue manager and supplier.

### Accounts and sessions
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/auth/register` | POST | Create an account and sign in | anyone | email*, password*, full_name*, account_type, organization_name, pincode, supplies_b2b | SessionOut |
| `/api/v1/auth/login` | POST | Sign in and set the session cookie. Five wrong passwords for one e-mail lock it for 15 minutes | anyone | email*, password* | SessionOut |
| `/api/v1/auth/logout` | POST | End the session | anyone | – | short status object |
| `/api/v1/auth/colleagues` | GET | People of my organization | signed in | – | list of UserOut |
| `/api/v1/auth/colleagues` | POST | A requester adds requesters and approvers. A merchant owner adds catalogue managers | administrator of the organization | email*, password*, full_name*, role*, spending_limit_paise | UserOut |

### My account
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/me` | GET | Who is signed in | signed in | – | UserOut |
| `/api/v1/me` | DELETE | Deletes personal data and signs out. The answer lists what the law asks us to keep | signed in | – | short status object |
| `/api/v1/me/addresses` | GET | My delivery addresses | signed in | – | list of AddressOut |
| `/api/v1/me/addresses` | POST | Save an address (stored encrypted) | signed in | label*, text*, pincode* | AddressOut |
| `/api/v1/me/addresses/{address_id}` | DELETE | Delete an address | signed in | – | short status object |
| `/api/v1/notifications` | GET | My messages and the number of unread ones | signed in | – | NotificationList |
| `/api/v1/notifications/read` | POST | Mark all messages as read | signed in | – | short status object |
| `/api/v1/codes` | POST | A one-time code for risky steps. SIMULATED: there is no SMS partner, so the answer contains the message | signed in | purpose | CodeSent |
| `/api/v1/files` | POST | Only JPG, PNG and (for merchant documents) PDF. The content is checked, not the name | signed in | file upload: file*, kind* | short status object |
| `/api/v1/files/{file_id}` | GET | Row-level security decides: only the owner, the other party of a return, and the operator see a file | signed in | – | file |
| `/api/v1/product-images/{file_id}` | GET | Public, but only for a file that a product really shows | anyone | – | file |

### Assistant and search
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/assistant/parse` | POST | Plain text in, filters out. The buyer can edit the filters before searching | anyone | text* | ParseResponse |
| `/api/v1/search` | POST | Search with a sentence or with filters | anyone | query, filters, deliver_to | SearchResponse |

### Products and offers
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/categories` | GET | Categories with their product facts | anyone | – | list of CategoryOut |
| `/api/v1/products` | GET | List or search products | anyone | query: category, q, mine, page, page_size | page of ProductOut |
| `/api/v1/products/{product_id}` | GET | Product page with all offers | anyone | query: quantity, pincode | ProductDetail |
| `/api/v1/products/{product_id}/substitutes` | GET | Similar products that are in stock | anyone | – | list of ProductOut |
| `/api/v1/products` | POST | Create a product with variants | approved merchant | category_slug*, name*, brand*, model, country_of_origin, description, variants* | ProductOut |
| `/api/v1/products/{product_id}` | PATCH | Change my own product (version check) | signed in | name, brand, model, description, status, version* | ProductOut |
| `/api/v1/products/{product_id}/suggest-facts` | POST | Reads missing facts from the text. They are marked "not confirmed by seller" until somebody confirms them | merchant users | – | short status object |
| `/api/v1/products/{product_id}/confirm-facts` | POST | Confirm suggested facts | merchant users | – | ProductOut |
| `/api/v1/products/{product_id}/image` | PUT | Set the product picture | merchant users | file_id* | ProductOut |
| `/api/v1/products/{product_id}/corrections` | POST | For a shared product that another seller created. An operator decides | approved merchant | field*, new_value*, reason* | short status object |
| `/api/v1/products/{product_id}/report-image` | POST | "This picture belongs to me": it is hidden until an operator has checked it | signed in | note* | short status object |
| `/api/v1/offers/{offer_id}` | GET | One offer with price and delivery | anyone | query: quantity, pincode | OfferResult |
| `/api/v1/offers/{offer_id}/price` | GET | Full price breakdown for a quantity, with bulk steps, freight and GST | anyone | query: pincode, quantity | PriceCheckOut |
| `/api/v1/offers/{offer_id}/price-history` | GET | Earlier prices of an offer | anyone | – | list of PricePoint |

### Merchant portal
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/merchant/dashboard` | GET | Task list and figures of the shop | merchant users | – | MerchantDashboard |
| `/api/v1/merchant/profile` | GET | Shop settings and rules | merchant users | – | MerchantOut |
| `/api/v1/merchant/details` | POST | Business details for the review by ShopSherpa. The GST number is checked with its check digit | merchant owner | legal_name*, trade_name*, gstin, address*, city*, pincode*, support_phone* | MerchantOut |
| `/api/v1/merchant/documents` | POST | Add a proof for the review | merchant owner | title*, file_id* | MerchantOut |
| `/api/v1/merchant/profile` | PUT | Change shop settings, delivery and return rules | merchant owner | display_name*, description, support_email*, support_phone*, packing_days, return_window_days, return_cost_paise, return_notes, delivery_rules* | MerchantOut |
| `/api/v1/merchant/{action}` | POST | A paused shop sells nothing new. Open orders must still be delivered | merchant owner | – | MerchantOut |
| `/api/v1/merchant/api-secret/new` | POST | For signing messages from the merchant's own system. The old one ends. It is shown once | merchant owner | – | short status object |
| `/api/v1/merchant/bank-account` | GET | Bank accounts (last digits only) | merchant owner | – | list of BankAccountOut |
| `/api/v1/merchant/bank-account/change` | POST | Needs a one-time code. A changed account is used only after 24 hours | merchant owner | account_number*, ifsc*, code* | list of BankAccountOut |
| `/api/v1/merchant/coupons` | GET | Discount codes | merchant users | – | list of CouponOut |
| `/api/v1/merchant/coupons/new` | POST | Create a discount code | merchant owner | code*, amount_paise*, minimum_paise, valid_until* | CouponOut |
| `/api/v1/merchant/coupons/{coupon_id}` | DELETE | Delete a discount code | merchant owner | – | short status object |
| `/api/v1/merchant/offers` | GET | My offers and stock | merchant users | query: page, page_size | page of MyOfferOut |
| `/api/v1/merchant/offers/new` | POST | Offer a product for sale | approved merchant | price_paise*, mrp_paise, stock_qty*, moq, gst_rate_bp, price_includes_gst, status, price_steps, variant_id*, merchant_sku* | MyOfferOut |
| `/api/v1/merchant/offers/confirm-stock` | POST | Confirm that all stock numbers are right now | approved merchant | – | short status object |
| `/api/v1/merchant/offers/{offer_id}` | PUT | Change price, stock or price steps | approved merchant | price_paise*, mrp_paise, stock_qty*, moq, gst_rate_bp, price_includes_gst, status, price_steps | MyOfferOut |
| `/api/v1/merchant/offers/export` | GET | The list in our feed format. It can be edited and uploaded again | merchant users | – | short status object |
| `/api/v1/merchant/offers/channels.json` | GET | Structured data (schema.org) for the merchant's own website and other channels | merchant users | – | short status object |
| `/api/v1/merchant/orders` | GET | Order list | merchant users | query: status, q, by_agent, since, page, page_size | page of OrderOut |
| `/api/v1/merchant/orders.csv` | GET | Orders as a CSV file | merchant users | – | file |
| `/api/v1/merchant/orders/{order_id}/packing-slip.pdf` | GET | Packing slip as PDF | merchant users | – | file |
| `/api/v1/merchant/orders/{order_id}/ship` | POST | Needs a tracking number. Several parcels are possible | merchant users | carrier*, tracking_no*, last_parcel | OrderOut |
| `/api/v1/merchant/orders/{order_id}/cancel` | POST | Cancel before the parcel leaves | merchant users | reason* | OrderOut |
| `/api/v1/merchant/orders/{order_id}/{step}` | POST | Accept, pack, or mark as delivered | merchant users | – | OrderOut |
| `/api/v1/merchant/returns` | GET | Returns of the shop | merchant users | – | list of ReturnOut |
| `/api/v1/merchant/returns/reasons` | GET | Number of returns by reason | merchant users | – | list of ReturnReport |
| `/api/v1/merchant/returns/{return_id}` | POST | Approve, reject or complete a return | merchant users | decision*, note | ReturnOut |

### Feeds
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/feeds/fields` | GET | Fields that a feed column can be mapped to | merchant users | – | list of FieldInfo |
| `/api/v1/feeds` | GET | My feeds | merchant users | – | list of FeedOut |
| `/api/v1/feeds/upload` | POST | CSV or JSON, UTF-8, up to 10 MB. "full" is the whole list, "changes" only the rows that changed | approved merchant | file upload: file*, name*, kind | FeedOut |
| `/api/v1/feeds/example.csv` | GET | A practice file with good rows and typical mistakes | merchant users | – | file |
| `/api/v1/feeds/held-prices` | GET | Price changes above 50% that wait | merchant users | – | list of HeldPrice |
| `/api/v1/feeds/held-prices/{offer_id}` | POST | Accept or refuse a waiting price | approved merchant | decision* | short status object |
| `/api/v1/feeds/{feed_id}/mapping` | PUT | Save which column is which (new version) | approved merchant | mapping* | FeedOut |
| `/api/v1/feeds/{feed_id}/test` | POST | Checks every row and changes nothing | approved merchant | – | FeedRunDetail or JobOut |
| `/api/v1/feeds/{feed_id}/run` | POST | Activates the feed: good rows are published, bad rows are reported | approved merchant | confirm_fewer_rows | FeedRunDetail or JobOut |
| `/api/v1/jobs/{job_id}` | GET | Status of a background import | merchant users | – | JobOut |
| `/api/v1/feeds/{feed_id}/schedule` | PUT | Reads the file from the merchant's https address every few hours. The mapping must be tested first | approved merchant | source_url*, every_hours | FeedOut |
| `/api/v1/feeds/{feed_id}/{action}` | POST | Pause or resume a feed | approved merchant | – | FeedOut |
| `/api/v1/feeds/{feed_id}/runs` | GET | Run history | merchant users | – | list of FeedRunOut |
| `/api/v1/feeds/{feed_id}/runs/{run_id}` | GET | One run with row errors | merchant users | – | FeedRunDetail |
| `/api/v1/feeds/{feed_id}/runs/{run_id}/errors.csv` | GET | The merchant's own rows with one extra column for the reason | merchant users | – | file |

### Cart, quotes, approval, payment, orders
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/cart` | GET | My cart, grouped by seller | shopper | query: pincode | list of CartGroup |
| `/api/v1/cart/items` | PUT | Add or change a cart item | shopper | offer_id*, quantity | list of CartGroup |
| `/api/v1/cart/items/{offer_id}` | DELETE | Remove a cart item | shopper | – | short status object |
| `/api/v1/cart/checkout` | POST | One quote for each seller. The buyer approves each one | shopper | deliver_to* | list of QuoteOut |
| `/api/v1/quotes` | POST | Holds the price and the stock for 15 minutes | shopper | items*, deliver_to*, coupon, search_id; header: Idempotency-Key | QuoteOut |
| `/api/v1/quotes` | GET | My quotes and approval requests | shopper | query: status, page, page_size | page of QuoteOut |
| `/api/v1/quotes/{quote_id}` | GET | One quote | shopper | – | QuoteOut |
| `/api/v1/quotes/{quote_id}/changes` | GET | What is different at the seller right now. Empty means that the quote is still exact | shopper | – | list of Change |
| `/api/v1/quotes/{quote_id}/refresh` | POST | Makes a new quote at current prices. The old one, and an approval of it, are not valid any more | shopper | – | QuoteOut |
| `/api/v1/quotes/{quote_id}/approve` | POST | The human decision, then the payment page. An agent token gets 403 HUMAN_REQUIRED here | shopper | approved_total_paise*, address_id*, payment_method; header: Idempotency-Key | PaymentOut |
| `/api/v1/quotes/{quote_id}/decline` | POST | "Not now". The stock is free again at once | shopper | – | QuoteOut |
| `/api/v1/payments/{payment_id}` | GET | Status of a payment | shopper | – | PaymentOut |
| `/api/v1/payments/{payment_id}/pretend-partner` | POST | SIMULATED payment page. It sends the same signed messages that a real partner would send to | shopper | outcome, send_twice | PaymentOut |
| `/api/v1/orders` | GET | Order list | shopper | query: page, page_size | page of OrderOut |
| `/api/v1/orders/{order_id}` | GET | One order with tracking, returns and refunds | shopper | – | OrderOut |
| `/api/v1/orders/{order_id}/confirmation.pdf` | GET | Order confirmation as PDF | shopper | – | file |
| `/api/v1/orders/{order_id}/cancel` | POST | Cancel before the parcel leaves | shopper | reason* | OrderOut |
| `/api/v1/orders/{order_id}/returns` | POST | Ask for a return | shopper | items, reason_code*, solution*, reason*, photo_file_id | OrderOut |
| `/api/v1/orders/{order_id}/help` | POST | For example "It says delivered, but I have nothing". An operator looks at it | shopper | kind*, text* | short status object |

### Agent permissions (for people)
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/agent-apps` | POST | An agent developer applies. An operator must approve the agent before buyers can connect it | signed in | name*, developer*, contact_email*, privacy_url*, redirect_uri*, description | AgentAppCredentials |
| `/api/v1/agent-apps` | GET | Agents that the operator has approved | signed in | – | list of ConnectRequestOut |
| `/api/v1/agent-apps/connect/{client_id}` | GET | What the consent page shows about the agent | shopper, company requester | – | ConnectRequestOut |
| `/api/v1/agent-profiles` | POST | The buyer's consent. The browser then returns to the agent with a one-time authorization code | shopper, company requester | scopes*, category_slugs*, per_order_limit_paise*, monthly_limit_paise*, approval_mode, code, client_id*, valid_days, consent*, adult*, code_challenge | ProfileCreated |
| `/api/v1/agent-profiles` | GET | My connected agents with limits and use | shopper, company requester | – | list of ProfileOut |
| `/api/v1/agent-profiles/{profile_id}` | PATCH | Takes effect on the agent's next call. Raising a limit needs a one-time code; lowering it does not | shopper, company requester | scopes*, category_slugs*, per_order_limit_paise*, monthly_limit_paise*, approval_mode, code | file |
| `/api/v1/agent-profiles/{profile_id}/revoke` | POST | Stops the agent at once. Repeating it is safe | shopper, company requester | – | file |
| `/api/v1/agent-profiles/{profile_id}/calls` | GET | Activity of one agent | shopper, company requester | query: page, page_size | file |
| `/api/v1/agent-profiles/{profile_id}/calls.csv` | GET | Activity as a CSV file | shopper, company requester | – | file |

### Agent Gateway (for AI agents)
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/agent/v1/token` | POST | OAuth 2: swap the code from the consent page (or the refresh token) for a 30 minute token | agent ID and secret | grant_type*, client_id*, client_secret*, code, code_verifier, refresh_token | TokenResponse |
| `/agent/v1/tools` | GET | List the tools and which ones this agent may use | agent token | – | list of ToolInfo |
| `/agent/v1/tools/{tool_name}` | POST | The body has a request_id, a purpose and the tool's arguments. Answers use rupees with a currency | agent token | request_id, purpose*, arguments | short status object |

### Company sourcing
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/suppliers` | GET | Suppliers that can be invited | requester, approver | – | list of SupplierOut |
| `/api/v1/rfqs/draft-from-text` | POST | One sentence in, a filled form with open questions out. Nothing is saved or sent | requester | text* | RfqDraftText |
| `/api/v1/budgets` | GET | Company budgets with used and left amounts | requester, approver | – | list of BudgetOut |
| `/api/v1/budgets` | PUT | Set a budget for a category | approver | category*, amount_paise* | list of BudgetOut |
| `/api/v1/reports/sourcing` | GET | Spending, time and suppliers in a period | requester, approver | query: start, end | SourcingReport |
| `/api/v1/rfqs` | POST | Create a request for quotation (draft or sent) | requester | title*, description*, specifications*, quantity*, deliveries*, required_by*, deadline_at*, min_warranty_months, budget_category, weight_price, weight_delivery, weight_reliability, supplier_ids, send_now | RfqOut |
| `/api/v1/rfqs` | GET | Requests of the company | requester, approver | query: status, page, page_size | page of RfqOut |
| `/api/v1/rfqs/{rfq_id}` | GET | One request with suppliers, questions and decision | requester, approver | – | RfqOut |
| `/api/v1/rfqs/{rfq_id}` | PUT | Change a draft | requester | title*, description*, specifications*, quantity*, deliveries*, required_by*, deadline_at*, min_warranty_months, budget_category, weight_price, weight_delivery, weight_reliability, supplier_ids | RfqOut |
| `/api/v1/rfqs/{rfq_id}/send` | POST | Send the request to the suppliers | requester | – | RfqOut |
| `/api/v1/rfqs/{rfq_id}/reopen` | POST | After the deadline: one round of revised offers from everybody, or more time if too few answered | requester | deadline_at* | RfqOut |
| `/api/v1/rfqs/{rfq_id}/questions/{question_id}` | POST | All suppliers see the question and the answer, without the name of the one who asked | requester | answer* | RfqOut |
| `/api/v1/rfqs/{rfq_id}/late-quotes/{merchant_id}` | POST | A late quotation is stored but left out, until an approver includes it | approver | – | RfqOut |
| `/api/v1/rfqs/{rfq_id}/comparison` | GET | 403 SEALED_UNTIL until the deadline has passed | requester, approver | – | ComparisonOut |
| `/api/v1/rfqs/{rfq_id}/comparison.{file_type}` | GET | Comparison as PDF or Excel | requester, approver | – | file |
| `/api/v1/rfqs/{rfq_id}/recommend` | POST | Recommend a supplier with a reason | requester | merchant_id*, reason*, extra_reason | RfqOut |
| `/api/v1/rfqs/{rfq_id}/approve` | POST | Approve, reject, or ask a question | approver | decision*, note | RfqOut |
| `/api/v1/rfqs/{rfq_id}/approval-answer` | POST | Answer the question of the approver | requester | answer* | RfqOut |
| `/api/v1/rfqs/{rfq_id}/purchase-order` | POST | Create the purchase order after the approval | requester | – | PurchaseOrderOut |
| `/api/v1/purchase-orders` | GET | Purchase orders of the company | requester, approver | query: page, page_size | page of PurchaseOrderOut |
| `/api/v1/purchase-orders/{po_id}` | GET | One purchase order with receipts, invoices and three-way match | requester, approver | – | PurchaseOrderOut |
| `/api/v1/purchase-orders/{po_id}/order.pdf` | GET | Purchase order as PDF | requester, approver | – | file |
| `/api/v1/purchase-orders/{po_id}/receipts` | POST | Record accepted and rejected pieces | requester | quantity_accepted*, quantity_rejected, notes | PurchaseOrderOut |
| `/api/v1/supplier/rfqs` | GET | Requests that invite this supplier | merchant users | – | list of SupplierRfqOut |
| `/api/v1/supplier/rfqs/{rfq_id}/questions` | POST | The buyer and the other suppliers do not see who asked | approved merchant | text* | SupplierRfqOut |
| `/api/v1/supplier/quotes/{rfq_id}` | GET | My quotation with all versions | merchant users | – | SupplierQuoteOut |
| `/api/v1/rfqs/{rfq_id}/suppliers/{supplier_id}/quotes` | POST | Send or change a quotation (adds a version) | approved merchant | pack_price_paise*, pack_size, offered_quantity*, freight_paise, gst_rate_bp, delivery_days*, warranty_months, valid_until*, notes | SupplierQuoteOut |
| `/api/v1/supplier/rfqs/{rfq_id}/decline` | POST | Say that no quotation will come | approved merchant | – | short status object |
| `/api/v1/supplier/purchase-orders` | GET | Purchase orders that this supplier received | merchant users | query: page, page_size | page of PurchaseOrderOut |
| `/api/v1/supplier/purchase-orders/{po_id}/invoices` | POST | Send an invoice for a purchase order | approved merchant | invoice_no*, quantity*, unit_price_paise*, freight_paise, gst_paise* | PurchaseOrderOut |

### Platform operations
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/operations/summary` | GET | Figures for the operator | operator | – | OperationsSummary |
| `/api/v1/operations/merchants` | GET | Merchants with review marks and documents | operator | – | list of MerchantReview |
| `/api/v1/operations/merchants/{merchant_id}/status` | POST | Approve, send back with a note, or close | operator | status*, note | short status object |
| `/api/v1/operations/agents` | GET | All registered agents | operator | – | list of AgentReview |
| `/api/v1/operations/agents/{app_id}/status` | POST | Approve, pause or stop an agent (note needed) | operator | status*, note | AgentReview |
| `/api/v1/operations/agent-activity` | GET | Calls, refusals and warnings for each agent | operator | query: hours | list of AgentActivity |
| `/api/v1/operations/joins` | GET | Rows with 70 to 89 points: is it the same product or not? | operator | query: status | list of JoinOut |
| `/api/v1/operations/joins/{decision_id}` | POST | Decide if two products are the same | operator | decision*, note | JoinOut |
| `/api/v1/operations/offers/{offer_id}/separate` | POST | Repairs a wrong join: the offer gets its own product. Old orders do not change | operator | note* | short status object |
| `/api/v1/operations/corrections` | GET | Proposed product corrections | operator | – | list of CorrectionOut |
| `/api/v1/operations/corrections/{correction_id}/{decision}` | POST | Accept or refuse a correction | operator | – | CorrectionOut |
| `/api/v1/operations/products/{product_id}/image/{decision}` | POST | Keep or remove a reported picture | operator | – | short status object |
| `/api/v1/operations/cases` | GET | Open cases | operator | query: status | list of CaseOut |
| `/api/v1/operations/cases/{case_id}/close` | POST | The note is sent to the buyer if the case is about an order | operator | note* | CaseOut |
| `/api/v1/operations/audit` | GET | Audit history of the platform | operator | query: action, page, page_size | page of AuditOut |
| `/api/v1/audit` | GET | History of the caller's own organization only | signed in | query: page, page_size | page of AuditOut |

### Messages from partners
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/integrations/payment-events` | POST | Signature = HMAC-SHA256(secret, timestamp + "." + body). Sending a message twice changes nothing | signed message | event_id, payment_id, status, amount | short status object |
| `/api/v1/integrations/delivery-events` | POST | Tracking message of a delivery partner | signed message | event_id, tracking_no, status, place, at | short status object |
| `/api/v1/merchant-api/feed` | POST | Same checks as a file upload. Headers: X-Merchant-Id, X-Timestamp, X-Signature | signed message | kind, rows | FeedRunDetail |
| `/api/v1/merchant/offers/stock` | PATCH | Fast stock update for up to 500 items. An older `updated_at` is ignored | signed message | items | StockPatchResult |

### Health
| API Endpoint | HTTP Method | Purpose | Authentication | Request | Response |
|---|---|---|---|---|---|
| `/api/v1/health` | GET | Is the server and the database working? | anyone | – | short status object |

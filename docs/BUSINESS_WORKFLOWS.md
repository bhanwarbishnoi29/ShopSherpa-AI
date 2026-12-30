# Business workflows

Twelve workflows, as they work in the code. "Simulated" is written where no real service is connected.

## A. Merchant registration and approval
```mermaid
stateDiagram-v2
  [*] --> registered: create account
  registered --> under_review: details and proofs sent
  under_review --> active: operator approves
  under_review --> registered: operator sends back with a note
  active --> paused: owner pauses the shop
  paused --> active: owner continues
  active --> closed: operator closes with a note
  closed --> active: operator approves again
```
1. The merchant creates an account ("I sell") and confirms details: legal and trade name, GST number, address, phone, support e-mail.
2. The program checks the GST number (15 characters, pattern, check digit) and marks points for the review: number used twice, different names, no document.
3. The operator sees only the facts and the marks, then approves or sends back with a note.
4. Now the merchant sets delivery areas and the return rule and can sell. Before the approval no offer is visible.

The PRD also names a state `details_complete`. In the code, sending the details leads directly to `under_review`.
**Code:** `merchant_service.py`, `operations_service.py`.

## B. Products and catalogue
```mermaid
flowchart TD
  A[New product description] --> B{Same barcode?}
  B -- yes --> J[Join]
  B -- no --> C[Points: brand 30, model 40, main facts 15, colour 10, title 5]
  C --> D{Points}
  D -- 90 or more --> J
  D -- 70 to 89 --> E[Operator decides]
  D -- below 70 --> F[New product]
  E -- same --> J
  E -- different --> F
```
- A **product** (Vayu 750 W) has **variants** (red, black). Each merchant has an **offer** with price and stock for a variant.
- Facts found in the title are "suggested" until the merchant confirms them. Buyers see "not confirmed by seller".
- A shared product cannot be changed silently. The merchant proposes a correction and the operator decides.
- If somebody else changed the product in the meantime, the second one gets 409.
- An operator can separate a wrong join. Old orders keep their old title.

Matching compares rows of **feeds**. A product that is typed into the form becomes a new product, unless the merchant picks an existing one.
**Code:** `match_service.py`, `join_service.py`, `catalogue_service.py`.

## C. Feed: upload, mapping, test, publish
```mermaid
sequenceDiagram
  actor P as Catalogue manager
  participant W as Website
  participant F as Feed service
  participant D as Database
  P->>W: upload CSV, Excel or JSON
  W->>F: check type, size, characters
  F-->>P: suggested columns, for example "MRP incl tax" is mrp
  P->>F: confirm the columns, run a test
  F-->>P: 2 rows accepted, 1 rejected: Row 4, KET-15L: price must be above 0
  Note over F,D: the test changes nothing
  P->>F: activate
  F->>F: 40% fewer rows? more than half wrong? then stop
  F->>D: write only differences, in groups of 500
  F-->>P: report, and a file with the wrong rows
```
| Protection | Rule |
|---|---|
| Short file | A full list with 40% fewer rows than the last one stops |
| Price jump | A change above 50% waits for a person |
| Missing row | Stock becomes 0 after two full files without it, not after one |
| Same file | SHA-256 fingerprint is known: nothing is written |
| Old data | A row with an older time than the known one is ignored |
| Open quotes | Stock cannot fall below reserved pieces |

Other ways: a web address that is read on a schedule, and signed messages from the merchant's own system. Files with more than 2,000 rows run in the background job.
**Try it:** `docs/samples/sahyadri_stock.csv`. **Code:** `feed_reader.py`, `feed_rows.py`, `feed_service.py`, `feed_publisher.py`.

## D. Search with normal words
```mermaid
flowchart LR
  A["750W mixer under ₹4,000 to 411038"] --> B[Rules make filters] --> C[Chips: Mixer grinder, 750 W, ₹4,000, 411038]
  C --> D[SQL finds offers] --> E[Price, date, stock for each] --> F{Fits all?}
  F -- yes --> G[Ranking with points and reasons]
  F -- no --> H["Left out: ₹348 above your limit"]
```
The buyer can remove a chip, and the search runs again. If nothing fits, the page says which filter removes the most offers, and the lowest real price. How the rules
work: [AI_AND_AGENT_WORKFLOW](AI_AND_AGENT_WORKFLOW.md#4-from-a-sentence-to-offers).

## E. Comparison and landed cost
```text
Consumer: landed cost = price with GST × quantity + delivery − discount
Business: landed cost = price step × quantity + freight          GST is shown separately
```
| | Deccan Appliances | Sahyadri Home Store |
|---|---|---|
| Product price | ₹3,299 | ₹3,499 |
| Delivery to 411038 | ₹149 | ₹0 (free from ₹999) |
| **Landed cost** | **₹3,448** | **₹3,499** |
| Travel | 5 working days | 2 working days |

Deccan is ₹51 cheaper, Sahyadri is faster. The page shows both facts, and the buyer decides. Up to three offers can be put side by side.

The delivery rule with the **smallest** area that contains the PIN code is used. Arrival = today + packing days + travel days, without Sundays and holidays.
**Code:** `pricing_service.py`, the only place that calculates a total.

## F. Quote, expiry and new check
```mermaid
stateDiagram-v2
  [*] --> open: Choose (stock is reserved)
  open --> approved: buyer approves the exact total
  open --> expired: 15 minutes are over
  open --> rejected: Not now
  open --> replaced: buyer takes a new quote
  open --> cancelled: agent was stopped
  approved --> payment_pending: payment starts
  approved --> expired: 15 minutes are over
  payment_pending --> approved: payment failed, time is left
  payment_pending --> ordered: signed message "paid"
  payment_pending --> cancelled: wrong amount
```
1. The offer row is locked, the pieces are reserved, and the quote gets a fingerprint of seller, items, prices, place and total.
2. Before the approval the program compares the fingerprint with the prices now. If something changed: 409 `PRICE_CHANGED` with the old and the new value.
3. A new quote replaces the old one, and the old approval is worthless.
4. After 15 minutes the stock is free again.

**Limit:** the stock number comes from the merchant's last update. The program does not call the merchant's own system. If the number is older than 72 hours, no quote is
possible. **Code:** `quote_service.py`, `reservation_service.py`.

## G. Approval and simulated payment
```mermaid
sequenceDiagram
  actor N as Neha
  participant S as ShopSherpa
  participant P as Payment partner (simulated)
  N->>S: Approve and pay ₹3,499, address Home
  S->>S: price the same? total the same? address in the same PIN code?
  S->>S: save the approval with a copy of the page
  S-->>N: simulated payment page
  N->>P: chooses pay, decline, or a wrong amount
  P->>S: signed message
  S->>S: signature, age below 5 minutes, amount, new event?
  alt right
    S->>S: one order, stock goes down
    S-->>N: Order ORD-2026-0001
  else declined
    S-->>N: nothing was charged, try again while the quote is valid
  else wrong amount
    S->>S: no order, case for the operator
  end
```
**Simulated:** no money moves, and the page asks for no card or UPI data. The messages have the same form and signature that a real partner would use.
**Code:** `approval_service.py`, `payment_service.py`, `integrations/payment.py`.

## H. AI agent connection and purchase request
1. The developer registers the agent; the operator approves it.
2. Mitra opens the consent page. Neha signs in, chooses rights, categories and limits, confirms with a one-time code (simulated SMS).
3. Mitra gets a token for 30 minutes.
4. Mitra searches, creates a quote, and asks for the approval.
5. Neha gets a message, opens the page and approves or refuses.
6. Mitra asks again and gets the answer and the order status.
7. Neha can press Stop at any time.

Diagrams: [connection](AI_AND_AGENT_WORKFLOW.md#71-connecting-mitra-oauth-with-pkce), [approval](AI_AND_AGENT_WORKFLOW.md#76-human-approval).

## I. Request for 500 units (RFQ)
```mermaid
stateDiagram-v2
  [*] --> draft: written by a person, or drafted by an agent
  draft --> open: sent to at least 2 suppliers
  open --> closed: deadline
  closed --> open: one round of revised offers, or more time
  closed --> awaiting_approval: recommendation above the limit
  closed --> approved: recommendation within the limit
  awaiting_approval --> approved: approver agrees
  awaiting_approval --> rejected: approver refuses
  rejected --> awaiting_approval: new recommendation
  approved --> ordered: purchase order
```
Example from the PRD: 500 LED battens, 20 W, 4 ft, 6500 K; 200 + 200 + 100 pieces for three warehouses; needed 12 days after the deadline.

Checks before sending: at least 3 facts, sum of the places = quantity, at least 24 hours to answer, at least 2 active suppliers, weights together 100, date after the deadline.
A sentence can fill the form. A person always sends it. **Code:** `rfq_service.py`.

## J. Supplier quotations and comparison
```mermaid
sequenceDiagram
  participant S as Suppliers
  participant A as ShopSherpa
  actor R as Requester
  S->>A: question
  R->>A: answer
  A->>S: question and answer to all, without a name
  S->>A: price, quantity, freight, days, warranty, validity
  R->>A: show me the prices
  A-->>R: 403 SEALED_UNTIL
  Note over A: deadline
  R->>A: compare
  A-->>R: landed cost, points, conditions that are not met
```
```text
Points = 50 × lowest cost ÷ this cost + 25 × shortest days ÷ these days + 25 × on-time share
```
| | Prakash Lighting | Nova Lumen | Ujjwal Electricals |
|---|---|---|---|
| Unit price × 500 | ₹212 | ₹205 | ₹198 |
| Freight | ₹6,000 | ₹4,000 | ₹9,500 |
| Landed cost without GST | ₹1,12,000 | ₹1,06,500 | ₹1,08,500 |
| Days | 7 | 9 | 14 (required 12) |
| On time | 96% | 92% | 88% |
| **Points** | **96.5** | **92.4** | **83.6** |

The lowest unit price (Ujjwal) is neither the cheapest nor fast enough. That is the reason for landed cost. A partial quantity is compared for the full quantity. A
late answer is stored but not included, unless an approver allows it. **Code:** `supplier_quote_service.py`, `comparison_service.py`, `scoring_service.py`.

## K. Company approval and purchase order
```mermaid
flowchart TD
  A[Requester recommends Nova Lumen with a reason] --> B["Total with GST ₹1,25,670 + same item in the last 14 days"]
  B --> C{Above the limit of ₹1,00,000?}
  C -- no --> F[Approved within the own limit]
  C -- yes --> D[Approver sees reason, budget, warnings]
  D -- question --> A2[Requester answers] --> D
  D -- reject --> A
  D -- approve --> F
  F --> G[Purchase order to the supplier]
  G --> H[Goods receipt: 496 accepted, 4 rejected]
  G --> I[Invoice of the supplier: 500]
  H --> J{Three-way match}
  I --> J
  J --> K["Difference: 4 pieces, ₹820. Do not pay yet"]
```
Choosing a supplier that misses a condition needs an extra reason. Nobody can approve the own recommendation. The system says what may be paid; the payment of the invoice itself is
outside of the project. **Code:** `award_service.py`, `budget_service.py`, `purchase_order_service.py`, `matching_service.py`.

## L. Tracking, returns and refunds
```mermaid
stateDiagram-v2
  [*] --> ordered
  ordered --> accepted: merchant, within 4 working hours
  ordered --> cancelled: not accepted in time, or buyer
  accepted --> packed
  accepted --> cancelled
  packed --> part_shipped: first parcel
  packed --> shipped: tracking number needed
  packed --> cancelled
  part_shipped --> shipped: last parcel
  shipped --> delivered: all parcels arrived
  delivered --> returned: everything came back
```
| Case | Refund |
|---|---|
| Cancelled before it left | Everything that was paid |
| Damaged, wrong or not as described | Price of the pieces, and delivery when everything goes back. After the merchant's approval |
| Changed mind | Price minus the return cost that was shown before. After the goods are back |
| Part of an order | 3 × ₹500 with ₹150 discount, one goes back: 500 − 50 = **₹450** |

- A refund has its own states: approved → sent to partner → completed. It can never be more than what was paid.
- Damage needs a photo. Damaged goods can be reported for at least 7 days, whatever the shop rule says.
- Messages in the wrong order do not matter: they are sorted by the time when it happened. "Delivered" stays delivered.
- Three days without news: the buyer is told, and the merchant gets a task.
- "I need help with this order" opens a case for the operator.

**Simulated:** the courier and the money transfer. **Code:** `order_service.py`, `return_service.py`, `refund_service.py`.

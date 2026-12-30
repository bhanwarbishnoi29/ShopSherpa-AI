# Security and reliability

No outside person has tested the security. This page says what the code does, and what is missing.

## 1. Passwords
- Hashed with **Argon2id**. The password itself is never stored. The hash cannot be turned back.
- At least 10 characters.
- Five wrong passwords for one e-mail lock the sign-in for 15 minutes (423 `LOGIN_LOCKED`).
- Wrong password and unknown e-mail give the same message. An unknown e-mail is compared with a dummy hash, so the time is similar too.

## 2. Authentication
| Who | How |
|---|---|
| People | A random 256-bit value in the cookie `shopsherpa_session`: HttpOnly (scripts cannot read it), SameSite=Lax, Secure in production, 10 hours. The database keeps only its SHA-256 hash |
| Agents | Token for 30 minutes, also stored as a hash. Refresh token to get a new one |
| Partners, merchant systems | No login. Each message has an HMAC-SHA256 signature over time and body, and must be younger than 5 minutes |

A plain SHA-256 is enough for random tokens, because nobody can guess 256 random bits. Passwords are easier to guess, so they need slow Argon2id.

**CSRF** (another website sends a request with your cookie): the server compares the `Origin` of every changing request with its own address.

## 3. Role-based access control
Each endpoint names its role. A merchant that opens a consumer endpoint gets 403. Hiding a menu item is only for comfort. Details: [USER_ROLES](USER_ROLES.md).

## 4. Company data separation
Two barriers: the owner filter in the queries, and row-level security in PostgreSQL. Foreign records give 404, the same answer as for a record that does not exist.
Details: [DATABASE_DESIGN](DATABASE_DESIGN.md#12-data-isolation-between-companies).

## 5. Agent rights, limits and approval
See [AI_AND_AGENT_WORKFLOW](AI_AND_AGENT_WORKFLOW.md#7-the-agent-gateway). In short: five rights, categories, two limits, no tool for approving or paying, 403
`HUMAN_REQUIRED`, stop works at once, every call is logged.

## 6. Input validation
| Input | Check |
|---|---|
| Requests | Pydantic: types, lengths, allowed values. Unknown fields are refused |
| Database | All values are sent as parameters, which prevents SQL injection |
| Product text | React shows it as text, not as HTML. Descriptions with scripts are refused in feeds |
| Model answers | Must fit a schema; unknown categories are removed |
| GST number, barcode, PIN code | Pattern and check digit |

## 7. Audit log
`audit_event` stores who did what, when, with which request number, and for important changes the values before and after. Examples: sign-in, approval, limit changes, feed runs,
exports, deleted account. It is written in the same transaction as the change, so there is never one without the other. The database role of the application
has no right to change or delete entries, and a trigger refuses it as well.

## 8. No duplicate payment or order
```mermaid
flowchart TD
  A[Double click on Approve and pay] --> B[Same Idempotency-Key] --> C[The second request gets the first answer]
  D[Partner sends the message twice] --> E{event_id already stored?}
  E -- yes --> F[200, nothing happens]
  E -- no --> G{Signature, age, amount right?}
  G -- no --> H[401, or a case for the operator]
  G -- yes --> I{Quote already has an order?}
  I -- yes --> F
  I -- no --> J[One order]
```
The last guard is the UNIQUE rule on `customer_order.quote_id`.

## 9. Stock and many buyers at once
- The offer row is locked, the free pieces are counted, and the reservation is saved in one transaction.
- Rows are always locked in the same order (by ID). That prevents two transactions from waiting for each other.
- The CHECK rule `reserved_qty <= stock_qty` refuses overselling even if the code had a bug.
- Test: eight requests for one last piece at the same time. One wins, seven get 409 `RESERVED`.

## 10. Reliability
| Situation | Reaction |
|---|---|
| Error in the middle of a request | The whole transaction is undone |
| Price changed after the quote | 409 `PRICE_CHANGED`, both values are shown, new approval |
| Quote older than 15 minutes | Stock is free again, a new quote is offered |
| Money arrives after the end | Refund, no order |
| No payment message for 10 minutes | The partner is asked. The screen says "We are checking your payment" |
| Refund fails | Three tries, then a case for the operator |
| Feed address not reachable | Again after 5, 15 and 45 minutes. Old offers stay and get older |
| File with 40% fewer rows | Stops. Nothing changes |
| Model not available | Rules or word search |
| Job process stops | Requests check expiry themselves; the job continues after a restart |

## 11. File uploads
- The content decides the type, not the file name. At most 10 MB.
- Pictures are opened and saved again. This proves that they are pictures and removes hidden data such as a GPS position.
- Excel files that become too large when unpacked are refused (zip bomb).
- Files get a random name. The user's name is never part of the path.
- Exported cells that start with `=`, `+`, `-` or `@` get a quote mark, so that they cannot run in Excel.
- A feed address must be `https` and public, so nobody can use our server to reach an internal network.

## 12. Encryption and secrets
- Addresses, phone numbers, GST numbers and API secrets are encrypted in the database (Fernet).
- GST numbers also have a "blind index": the same number gives the same code, so duplicates are found without reading it.
- Settings come from the environment. `.env` is not in Git. The program starts only when `ENVIRONMENT` is exactly `local`, `test` or `production`.
- With `ENVIRONMENT=production` it refuses to start when `SECRET_KEY` or `PARTNER_WEBHOOK_SECRET` is missing, public or shorter than 32
  characters.
- Production never accepts demo accounts: not at sign-in, not with an old session, not through an agent, and not with a merchant API key.
- In production, stored tokens and agent secrets also depend on `SECRET_KEY`. Tokens and agents from a local database do not work there.
- **Card numbers, UPI PINs and payment passwords are never asked for or stored.** There is no field for them.

## 13. Remaining security limits
| Limit | Meaning |
|---|---|
| No malware scan | Uploads are checked for their type, not for viruses |
| No real second factor | The one-time code is shown on the screen, because no SMS service is connected |
| Request counter in memory | With several web servers each one counts for itself |
| Detail tables without own policy | Protected through their parent table and the code |
| Feed download | The address is checked before the download; a hostile DNS server could change its answer in between |
| Quotes wait during a large import | Buyers of the same merchant wait until the import ends, about 30 to 45 seconds for 30,000 rows |
| One known weakness in Pillow 13.0.0 | CVE-2026-137940, in a function (`ImageMath`) that this project does not use. No fixed version existed on 30 December 2026 |
| No outside review, no legal check | Needed before real customers |

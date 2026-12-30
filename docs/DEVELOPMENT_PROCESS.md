# Development process and engineering decisions

Section 1 to 5 describe what really happened. Section 6 separates facts from assumptions.

## 1. How the project was planned
| Step | What happened (29 December 2026) |
|---|---|
| 1. First version | Built from a written project brief. The PRD file was not available then. Result: a working application with 47 tables |
| 2. Audit | The original PRD (73 pages) was read. It was divided into 190 requirements, each with page, code and status |
| 3. Finding | Version 1 fulfilled 40 requirements, 71 partly, and 76 were missing. Three do not apply yet |
| 4. Repair | First the P0 requirements (core), then P1 (commercial expansion), then P2 where it was practical |
| 5. Tests | Backend, frontend, browser, migration and load tests. They found more problems, which were fixed |
| 6. Documents | Setup, design, testing and security documents |

The project was developed with the help of an AI coding assistant (Claude).

**From requirement to test, one example**
1. PRD §6.8: "S2 shows '14 days, required 12'".
2. Data: `rfq.required_days`, `supplier_quote_version.delivery_days`.
3. Code: `comparison_service.unmet_conditions`.
4. Screen: row "Conditions not met" in `ComparisonSection.tsx`.
5. Test: `test_ac1_the_three_quotations_of_the_prd`, and the browser story D.

## 2. Why this technology?
| Decision | Reason | Other possibilities |
|---|---|---|
| Python and FastAPI | Strong libraries, checks data, writes the API page | Django (more built in, heavier), Node.js |
| React and TypeScript | Screens with many states; mistakes are found early | Plain HTML pages, Angular, Vue |
| PostgreSQL | Locks, rules, row-level security | MongoDB: harder to guarantee money and stock rules |
| SQLAlchemy and Alembic | Control over locks, documented table changes | Raw SQL |
| Rules before a model | Free, fast, always the same answer | Sending every sentence to a model |
| Own small gateway | The rules are the core of the project and must be understandable | An agent framework |

## 3. Why modular?
- One topic, one place: a price is calculated only in `pricing_service.py`.
- Website and agent use the same services, so they can never show different prices.
- A partner can be replaced in one file of `integrations/`.
- Parts can be tested alone.
- It is still **one** program, because an order changes stock, payment, limit and history together, and that needs one transaction.

## 4. Technical challenges and bugs that were fixed
| Problem | How it was found | Cause | Solution |
|---|---|---|---|
| Import and searches blocked each other (deadlock) | Load test | Saving search results needs a small lock on the same offers that an import locks fully | Weaker lock `FOR NO KEY UPDATE` |
| Two payment messages blocked each other | Parallel test | They locked quote and payment in a different order | Always lock the quote first |
| Word search took up to 0.5 seconds with 30,000 products | Load test | PostgreSQL read every row | Trigram index; first find IDs, then load rows |
| Sometimes searches took seconds after an import | Load test, then the plan of PostgreSQL | It still believed that there are 27 offers | Refresh the statistics after a large import |
| Import slowed down the website | Load test | Python runs one thing at a time in one process | Jobs run in their own process |
| New products of a feed could not be saved | Test | History rows were written before the product existed | Write products and offers first, then the rows that point to them |
| An error message was hidden by a second error | Test | The scope was reset on a broken transaction | Handle it and show the first error |
| The update failed with an unclear text for some database users | Test with a simple user | Creating a role needs a special right | Clear message with the command |
| A package had known weaknesses | `pip-audit` | Old version of `cryptography` | Update to 51.0.1 |

## 5. Important architectural decisions
Each has a short note with reason, alternative and test in [DECISIONS](DECISIONS.md): paise in the website API, row-level security, session cookie, lock type,
imports in their own process, and a simulated partner that behaves like a real one.

### Simulated instead of connected
| Part | Why simulated | What is real |
|---|---|---|
| Payment partner and refunds | Needs a contract and an account; money of others is regulated | Signed messages, amount check, one order, states of a refund |
| SMS code | Costs money | The code itself: 6 digits, 5 minutes, 5 tries |
| Courier | Needs a contract | Tracking numbers, signed messages, order of events |
| Bank account | Data must be held by a partner | A token, last digits, waiting time of 24 hours |
| E-mail | Not needed for the demonstration | Messages inside the website |

## 6. Facts and assumptions
| Statement | Fact or assumption? |
|---|---|
| All 215 automatic tests passed (189 + 11 + 15) | Fact. Measured on Linux on 29 December 2026 |
| 95% of the searches in less than 40 ms during an import | Fact for the test machine with 2 cores. **Not** measured on other computers |
| A real language model would understand more sentences | Assumption. Never tested |
| The container works | Assumption. The image was never built. The same program ran without a container |
| It works in Safari and Firefox | Assumption. Only Chromium was tested |
| Small merchants need this | Assumption. The PRD says so too. No merchant was asked |

## 7. Current limits and future improvements
| Now | Next step |
|---|---|
| Simulated payment | Partner in test mode behind `integrations/payment.py` |
| Stock from the last update | Ask the merchant's system when a quote is made |
| Rules for language | Connect a model, compare both on the same labelled sentences |
| No meaning-based search | Embeddings with pgvector, after measuring that word search is not enough |
| Request counter in memory | Redis or the load balancer |
| No malware scan | A scanner service |
| Buying groups are missing | Shared approvals and split payments |
| No public address | Deployment, with the owner's permission |

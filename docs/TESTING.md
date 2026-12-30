# Testing

## Latest results (30 December 2026; load test on 29 December 2026)
| Kind | Tool | Result |
|---|---|---|
| Backend: rules and API on real PostgreSQL 16 | Pytest | 224 of 224 passed |
| Frontend: units and components | Vitest, React Testing Library | 11 of 11 passed (4 files) |
| Browser stories and screen widths | Playwright, Chromium | 15 of 15 passed (10 stories, 5 roles in all three widths) |
| Types, lint, production build | TypeScript, Oxlint, Vite | passed. Lint gives a few hints about fast reload, no errors |
| Load test T-22 | `scripts/load_test.py` | reached in 3 of 3 runs, 28 to 36 ms, with imports in their own process |

## Which kinds of tests exist?
| Kind | In simple words | Where | Number |
|---|---|---|---|
| Unit test | One rule alone, without server and database | `backend/tests/unit` | 34 |
| Integration and API test | A real request to the API with a real PostgreSQL database | `backend/tests/integration` | 190 |
| Frontend test | Functions and one important screen in a pretend browser | `frontend/src/**/*.test.ts(x)` | 11 |
| Browser test (end-to-end) | A real browser clicks through the complete story | `frontend/e2e` | 10 stories |
| Responsive test | The screens of five roles in three widths | `frontend/e2e/responsive.spec.ts` | 5 |
| Performance test | Many visitors during a large import | `backend/scripts/load_test.py` | run by hand |

**Failed tests in the final run: 0.** During development many tests failed. That is their purpose; the fixed problems are listed in
[DEVELOPMENT_PROCESS](DEVELOPMENT_PROCESS.md#4-technical-challenges-and-bugs-that-were-fixed).

| Backend file | Tests | Topic |
|---|---|---|
| `test_auth_and_isolation.py` | 30 | Sign-in, roles, isolation, encryption, merchant registration |
| `test_production_safety.py` | 35 | Production refuses weak secrets, demo accounts, and old sessions, tokens and keys |
| `test_catalogue_and_search.py` | 30 | Search, ranking, model answers, products, attacks |
| `test_agent_gateway.py` | 26 | Rights, limits, consent, stop |
| `test_feeds.py` | 21 | Files, mapping, protection, schedule |
| `test_checkout.py` | 19 | Quotes, payment, idempotency |
| `test_b2b.py` | 15 | Requests, sealed prices, approval, orders |
| `test_fulfilment.py` | 13 | Parcels, returns, refunds |
| `test_mcp_adapter.py` | 1 | MCP tools |
| `test_rule_parser.py` | 18 | Sentences in English and Hindi |
| `test_pricing_and_scoring.py` | 15 | Totals, points, dates, tax numbers |
| `test_types_are_current.py` | 1 | TypeScript types fit the API |

**Database tests.** The integration tests use a real database because locks, rules and row-level security cannot be tested with a fake. Examples: a query without a
filter returns no foreign rows; an audit entry cannot be changed. The update from version 1 to version 2 was tested with real version 1 data.

**API tests** send HTTP requests to the application and check status, code and answer, also for wrong roles and wrong data.

## Run them
```bash
./scripts/test.sh          # backend, types, frontend tests, build. Needs the database
```
Backend tests use the database `shopsherpa_test`. They create it when it is missing and **empty it** before each test. The name must end in
`_test`, so your normal data is safe. The database user needs the right to create databases (Docker: already there).

**Browser tests** change data, so they need fresh demo data. Allow more requests in one minute than a person would send:
```bash
./scripts/reset-db.sh
REQUESTS_PER_MINUTE=5000 ./scripts/dev.sh     # terminal 1
cd frontend                                   # terminal 2
npx playwright install chromium               # only the first time
npm run e2e
```

**Load test.** It uses its own database, which it empties:
```bash
docker compose exec db createdb -U shopsherpa shopsherpa_load
cd backend
export DATABASE_URL=postgresql+psycopg://shopsherpa:shopsherpa@localhost:5432/shopsherpa_load
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.load_test
unset DATABASE_URL
```

## Results of the load test
100 visitors search while 30,000 rows are imported. Goal: 95% of the answers in less than 500 ms.

| Run | Arrangement | Searches | Half of the answers | 95% | Slowest | Goal |
|---|---|---|---|---|---|---|
| 1 | as `dev.sh`: 1 web process, import separate | 996 | 16 ms | **28 ms** | 54 ms | reached |
| 2 | the same | 996 | 18 ms | **36 ms** | 59 ms | reached |
| 3 | the same | 996 | 16 ms | **29 ms** | 63 ms | reached |
| 4 | 2 web processes, import separate | 992 | 30 ms | **71 ms** | 326 ms | reached |
| 5 | the same | 985 | 54 ms | **121 ms** | 564 ms | reached |
| 6 | the same | 992 | 27 ms | **66 ms** | 405 ms | reached |
| 7 | import **inside** the web server | 1,317 | 206 ms | **2,384 ms** | 3,479 ms | missed |
| 8 | the same | 1,355 | 125 ms | **2,197 ms** | 3,368 ms | missed |

**The goal was reached in every one of the six runs with imports in their own process.** One Linux machine with 2 cores ran everything, with one web process and the import in its own process, as
`dev.sh` does it. Other arrangements: `--web 2` for two web processes, `--in-web` for the import inside the web server. With `--in-web`
the goal was **missed** (2,384 and 2,197 ms).

**How it was measured.** The program first imports 30,000 products. Then 100 simulated visitors search; each one waits 4 seconds after an answer, like a person who reads.
At the same time a second list with 30,000 changed rows is imported. The time from sending a request until the complete answer is measured. "95%" means: 95 of 100 answers
were at least this fast.

**Known performance issues**
- The goal is missed when the web server does the import itself. `dev.sh` avoids this.
- Quotes for products of the same merchant wait until the import is finished, about 30 to 45 seconds for 30,000 rows.
- An import of 30,000 rows took between 29 and 42 seconds.
- The numbers come from one Linux machine. Other computers were not measured.

How we got there (95% of the answers, during the import):
| Step | Result |
|---|---|
| First run | stopped with a deadlock |
| Weaker row lock | about 10,300 ms |
| Trigram index, and first ids then complete rows | about 4,600 ms |
| Import in its own process | between 39 and 4,100 ms: sometimes a slow database plan |
| Statistics refreshed after the import, categories looked up first | see the table above |

## Tests of the PRD (§17)
| PRD test | Our test | Result |
|---|---|---|
| T-01 | `test_t01_landed_cost_and_cheaper_quantity`, `test_required_500_unit_example` | passed |
| T-02 | `test_t02_ranking_formula`, `test_t02_ranking_of_the_example_offers` | passed |
| T-03 | `test_t03_price_change_needs_a_new_approval` | passed |
| T-04 | `test_t04_two_buyers_cannot_buy_the_last_piece` | passed |
| T-05 | `test_t05_sample_file_from_the_prd` | passed |
| T-06 | `test_ac1_missing_right_and_t06_wrong_category` | passed |
| T-07 | `test_t07_month_limit_with_parallel_requests` | passed |
| T-08 | `test_t08_order_limit` | passed |
| T-09 | `test_t09_stop_ends_everything_at_once` | passed |
| T-10 | `test_t10_agent_cannot_approve_its_own_request` | passed |
| T-11 | `test_t11_forged_and_repeated_payment` | passed |
| T-12 | `test_t12_forty_attack_texts_change_nothing` | passed |
| T-13 | `test_t13_too_many_open_quotes` | passed |
| T-14 | `test_t14_no_personal_data_in_any_answer` | passed |
| T-15 | `test_ac2_t15_prices_are_sealed_until_the_deadline` | passed |
| T-16 | `test_t16_formula_text_is_exported_as_text` | passed |
| T-17 | `test_t17_a_short_file_stops_and_keeps_all_offers` | passed |
| T-18 | `test_t18_older_data_is_ignored` | passed |
| T-19 | `test_t19_model_down_gives_word_search_with_a_note` | passed |
| T-20 | `test_t20_partial_refund` | passed |
| T-21 | `test_t21_nobody_approves_their_own_recommendation` | passed |
| T-22 | `scripts/load_test.py` | reached in 3 of 3 runs, 28 to 36 ms, with imports in their own process |
| T-23 | `test_t23_orders_and_quotes_are_private` | passed |

## Browser stories
| Story | File |
|---|---|
| A: upload, map, test, activate, held price, join decision; new merchant from registration to an open shop | `e2e/merchant.spec.ts` |
| B: plain words, reasons, compare, approve, pay, deliver, return; changed price; cart with two sellers | `e2e/b2c.spec.ts` |
| C: the real Mitra program: connect, search, ask, approve, pay, stop | `e2e/agent.spec.ts` |
| D: comparison, recommendation, question, approval, order, goods, invoice; sealed prices | `e2e/b2b.spec.ts` |
| E: packing, sending, delivery and return are part of story B; parcels, late events and refunds are in `tests/integration/test_fulfilment.py` | |
| All screens of all roles at 390, 768 and 1440 px, without sideways scrolling and without errors in the console | `e2e/responsive.spec.ts` |

## Not tested
A real language model, the container image, the GitHub checks, Safari and Firefox, a cloud server, screen readers, and a run on
macOS.

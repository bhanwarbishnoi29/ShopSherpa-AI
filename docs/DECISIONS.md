# Decision notes

The PRD (§19) asks for a short note for each important choice.

## 1. Whole paise in the website API
- **What:** `/api/v1` sends `total_paise: 349900`. The agent gateway sends `"3499.00"` and `"currency": "INR"`, as the PRD wants.
- **Why:** The browser never has to calculate with decimal numbers.
- **Instead:** Decimal rupees everywhere.
- **Tested:** `test_money_helpers`, `test_t01_landed_cost_and_cheaper_quantity`.
- **Requirement:** §12.1 Money. Partly different from the PRD.

## 2. A second barrier in the database
- **What:** Row-level security with the role `shopsherpa_app`.
- **Why:** One forgotten `WHERE` would show another company's data.
- **Instead:** Only filters in the code, as in version 1.
- **Tested:** `test_database_hides_rows_even_from_a_careless_query`.
- **Requirement:** §11.2, §15.1.

## 3. Session cookie instead of tokens in the browser
- **What:** One random value in an HttpOnly cookie for 10 hours. The database keeps only its hash.
- **Why:** Scripts in the page cannot read it, and sign-out works at once.
- **Instead:** Version 1 used a JWT and a refresh token.
- **Tested:** `test_register_and_sign_out`, `test_request_from_another_website_is_refused`.
- **Requirement:** §12.2.

## 4. A weaker row lock for offers
- **What:** `FOR NO KEY UPDATE` instead of `FOR UPDATE`.
- **Why:** The load test found a deadlock: saving search results needs a small lock on the same rows as an import.
- **Instead:** Searches without a stored history.
- **Tested:** `scripts/load_test.py`, `test_t04_two_buyers_cannot_buy_the_last_piece`.
- **Requirement:** T-22, §11.2.

## 5. Imports run in their own process
- **What:** `dev.sh` and the container files start `python -m app.jobs.housekeeping` next to the web server (`RUN_JOBS_IN_WEB=false`).
- **Why:** Python runs one thing at a time in a process. A large import slowed down the searches.
- **Instead:** A queue service such as Redis. The PRD says that a table in PostgreSQL is enough at first.
- **Tested:** `scripts/load_test.py`. Own process: 95% of the searches in 28 to 121 ms. Inside the web server (`--in-web`): 2,200 to 2,400 ms.
- **Requirement:** §14.1, T-22.

## 6. A simulated payment partner that behaves like a real one
- **What:** The simulated page sends signed messages to the same address that a real partner would use.
- **Why:** Signature, amount, repeated and late messages can be tested without an account or money.
- **Instead:** A "Pay" button that creates the order directly, as in version 1.
- **Tested:** `test_t11_forged_and_repeated_payment`, `test_wrong_amount_makes_no_order_but_a_case`.
- **Requirement:** SS-M9, §16.

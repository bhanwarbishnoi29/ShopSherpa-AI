# All 69 database tables

Generated from the SQLAlchemy models in `backend/app/models`. The ideas and diagrams are in [DATABASE_DESIGN](DATABASE_DESIGN.md).

- **Type** is the type in PostgreSQL. `BIGINT` columns that end in `_paise` are money in whole paise.
- `created_at` and `updated_at` are set by the database.
- Each foreign key also has its own index. Only rules with several columns or conditions are listed under "Rules".

| Group | Tables |
|---|---|
| People, organizations and shops | `address`, `app_user`, `login_failure`, `merchant`, `merchant_bank_account`, `merchant_document`, `merchant_score`, `notification`, `one_time_code`, `organization`, `stored_file`, `user_session` |
| Catalogue | `category`, `coupon`, `delivery_rule`, `match_decision`, `offer`, `offer_change`, `price_history`, `price_step`, `product`, `product_attribute`, `product_correction`, `return_rule`, `variant` |
| Feeds and jobs | `feed`, `feed_mapping`, `feed_row_error`, `feed_run`, `job` |
| Search, cart and quotes | `cart_item`, `quote`, `quote_line`, `search_result`, `search_session`, `stock_reservation` |
| Approval, payment, orders and returns | `approval`, `customer_order`, `order_line`, `payment_event`, `payment_intent`, `refund`, `return_line`, `return_request`, `shipment`, `shipment_event` |
| AI agents | `agent_app`, `agent_auth_code`, `agent_call`, `agent_profile`, `agent_profile_version`, `agent_spend`, `agent_token` |
| Company sourcing | `award`, `goods_receipt`, `org_budget`, `purchase_order`, `rfq`, `rfq_delivery`, `rfq_line`, `rfq_question`, `rfq_supplier`, `supplier_invoice`, `supplier_quote`, `supplier_quote_version` |
| Safety and records | `ai_call`, `audit_event`, `idempotency_key`, `ops_case` |

## People, organizations and shops

### `address`
A delivery address of a person. The text is encrypted. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization` |
| `user_id` | UUID | no | foreign key → `app_user` |
| `label` | VARCHAR(40) | no |  |
| `text_encrypted` | VARCHAR(1500) | no |  |
| `pincode` | VARCHAR(6) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: UNIQUE (user_id, label).

### `app_user`
A person who can sign in, with one role.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization` |
| `email` | VARCHAR(254) | no | unique |
| `full_name` | VARCHAR(120) | no |  |
| `password_hash` | VARCHAR(255) | no |  |
| `role` | VARCHAR(20) | no |  |
| `pincode` | VARCHAR(6) | yes |  |
| `spending_limit_paise` | BIGINT | no |  |
| `is_active` | BOOLEAN | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `spending_limit_paise >= 0`; CHECK `role in ('consumer', 'merchant', 'catalogue_manager', 'supplier', 'requester', 'approver', 'operator')`.

### `login_failure`
Failed sign-ins per e-mail (as a hash). Five in 15 minutes lock sign-in for that e-mail.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `email_hash` | VARCHAR(64) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `merchant`
A seller. The same record is used for shop merchants and B2B suppliers.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization`, unique |
| `display_name` | VARCHAR(160) | no |  |
| `legal_name` | VARCHAR(160) | no |  |
| `description` | VARCHAR(1000) | no |  |
| `support_email` | VARCHAR(254) | yes |  |
| `support_phone_encrypted` | VARCHAR(300) | yes |  |
| `address_encrypted` | VARCHAR(1500) | yes |  |
| `gstin_encrypted` | VARCHAR(300) | yes |  |
| `gstin_index` | VARCHAR(64) | yes |  |
| `city` | VARCHAR(80) | yes |  |
| `pincode` | VARCHAR(6) | yes |  |
| `status` | VARCHAR(20) | no |  |
| `review_flags` | JSONB | no |  |
| `review_note` | VARCHAR(500) | yes |  |
| `supplies_b2b` | BOOLEAN | no |  |
| `packing_days` | BIGINT | no |  |
| `history_orders` | BIGINT | no |  |
| `history_cancelled` | BIGINT | no |  |
| `history_late` | BIGINT | no |  |
| `api_secret_encrypted` | VARCHAR(300) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('registered', 'details_complete', 'under_review', 'active', 'paused', 'closed')`; UNIQUE index (org_id).

### `merchant_bank_account`
Only a token from the (simulated) payment partner and the last digits. A new account waits 24 hours. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `partner_token` | VARCHAR(80) | no |  |
| `last_digits` | VARCHAR(4) | no |  |
| `usable_from` | TIMESTAMP WITH TIME ZONE | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `merchant_document`
A proof that a merchant uploaded for the review. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `file_id` | UUID | no | foreign key → `stored_file` |
| `title` | VARCHAR(80) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `merchant_score`
One row per day. Search and comparison read the newest one.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `day` | DATE | no |  |
| `orders` | BIGINT | no |  |
| `cancelled` | BIGINT | no |  |
| `late` | BIGINT | no |  |
| `score` | NUMERIC(5, 1) | no |  |
| `on_time_pct` | NUMERIC(5, 1) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `score between 0 and 100 and on_time_pct between 0 and 100`; UNIQUE (merchant_id, day).

### `notification`
Messages inside ShopSherpa. They stand in for e-mail and SMS. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization` |
| `kind` | VARCHAR(40) | no |  |
| `title` | VARCHAR(200) | no |  |
| `body` | VARCHAR(600) | no |  |
| `link` | VARCHAR(200) | yes |  |
| `read_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `dedupe_key` | VARCHAR(120) | yes | unique |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `one_time_code`
Confirms connecting an agent or raising its limit. Delivery by SMS is simulated.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `user_id` | UUID | no | foreign key → `app_user` |
| `purpose` | VARCHAR(40) | no |  |
| `code_hash` | VARCHAR(64) | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `used_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `attempts` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `organization`
The owner of private data. A consumer gets a personal organization.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `name` | VARCHAR(160) | no |  |
| `kind` | VARCHAR(20) | no |  |
| `gstin` | VARCHAR(15) | yes |  |
| `is_demo` | BOOLEAN | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `kind in ('personal','merchant','business','platform')`.

### `stored_file`
A private upload: product image, merchant document, or photo for a return. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization` |
| `kind` | VARCHAR(30) | no |  |
| `storage_key` | VARCHAR(300) | no |  |
| `content_type` | VARCHAR(60) | no |  |
| `file_name` | VARCHAR(200) | no |  |
| `size` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `kind in ('product_image','merchant_document','return_photo')`.

### `user_session`
A signed-in browser. The cookie holds a random token; only its hash is stored.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `user_id` | UUID | no | foreign key → `app_user` |
| `token_hash` | VARCHAR(64) | no | unique |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

## Catalogue

### `category`
A category, its search words in English and Hindi, and which facts its products have.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `slug` | VARCHAR(60) | no | unique |
| `parent_slug` | VARCHAR(60) | yes |  |
| `name` | VARCHAR(120) | no |  |
| `synonyms` | JSONB | no |  |
| `attribute_schema` | JSONB | no |  |
| `id` | UUID | no | primary key |

### `coupon`
A discount code of one shop.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `code` | VARCHAR(30) | no |  |
| `amount_paise` | BIGINT | no |  |
| `minimum_paise` | BIGINT | no |  |
| `valid_until` | TIMESTAMP WITH TIME ZONE | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `amount_paise > 0`; UNIQUE (merchant_id, code).

### `delivery_rule`
An area from pin_from to pin_to. If several areas contain a PIN code, the smallest one is used.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `pin_from` | BIGINT | no |  |
| `pin_to` | BIGINT | no |  |
| `charge_paise` | BIGINT | no |  |
| `free_above_paise` | BIGINT | yes |  |
| `days` | BIGINT | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `pin_from between 100000 and 999999 and pin_to between pin_from and 999999`; CHECK `charge_paise >= 0 and days >= 0`; UNIQUE (merchant_id, pin_from, pin_to).

### `match_decision`
Are two descriptions the same product? 90 points join, 70 to 89 wait for an operator.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `product_id` | UUID | no | foreign key → `product` |
| `offer_id` | UUID | yes | foreign key → `offer` |
| `points` | BIGINT | no |  |
| `parts` | JSONB | no |  |
| `row` | JSONB | no |  |
| `status` | VARCHAR(12) | no |  |
| `decided_by_user_id` | UUID | yes | foreign key → `app_user` |
| `note` | VARCHAR(300) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('auto_joined','waiting','joined','separate')`.

### `offer`
One merchant's price and stock for one variant.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `variant_id` | UUID | no | foreign key → `variant` |
| `merchant_sku` | VARCHAR(80) | no |  |
| `feed_id` | UUID | yes | foreign key → `feed` |
| `title` | VARCHAR(200) | no |  |
| `area_from` | BIGINT | yes |  |
| `area_to` | BIGINT | yes |  |
| `price_paise` | BIGINT | no |  |
| `mrp_paise` | BIGINT | yes |  |
| `held_price_paise` | BIGINT | yes |  |
| `missing_runs` | BIGINT | no |  |
| `gst_rate_bp` | BIGINT | no |  |
| `price_includes_gst` | BOOLEAN | no |  |
| `stock_qty` | BIGINT | no |  |
| `reserved_qty` | BIGINT | no |  |
| `moq` | BIGINT | no |  |
| `stock_updated_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `status` | VARCHAR(20) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `moq >= 1`; CHECK `price_paise > 0`; CHECK `mrp_paise is null or price_paise <= mrp_paise`; CHECK `reserved_qty >= 0 and reserved_qty <= stock_qty`; CHECK `status in ('active','paused')`; CHECK `stock_qty >= 0`; UNIQUE (merchant_id, merchant_sku); UNIQUE (merchant_id, variant_id).

### `offer_change`
What a feed run changed: old value, new value and the run.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `offer_id` | UUID | no | foreign key → `offer` |
| `run_id` | UUID | yes | foreign key → `feed_run` |
| `field` | VARCHAR(20) | no |  |
| `old_value` | VARCHAR(60) | yes |  |
| `new_value` | VARCHAR(60) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `price_history`
Every price that an offer had.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `offer_id` | UUID | no | foreign key → `offer` |
| `price_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `price_step`
Bulk price: from min_qty units, each unit costs unit_price_paise.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `offer_id` | UUID | no | foreign key → `offer` |
| `min_qty` | BIGINT | no |  |
| `unit_price_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `min_qty > 1 and unit_price_paise > 0`; UNIQUE (offer_id, min_qty).

### `product`
Shared catalogue record. Everyone can see it; only the creating organization or an operator edits it.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `category_id` | UUID | no | foreign key → `category` |
| `created_by_org_id` | UUID | no | foreign key → `organization` |
| `name` | VARCHAR(200) | no |  |
| `brand` | VARCHAR(100) | no |  |
| `model` | VARCHAR(60) | no |  |
| `country_of_origin` | VARCHAR(60) | no |  |
| `image_file_id` | UUID | yes | foreign key → `stored_file` |
| `image_reported` | BOOLEAN | no |  |
| `description` | TEXT | no |  |
| `status` | VARCHAR(20) | no |  |
| `quality_score` | BIGINT | no |  |
| `is_demo` | BOOLEAN | no |  |
| `version` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('active','archived')`; index (category_id, model).

### `product_attribute`
One fact of a variant, for example power 750 W, with its source.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `variant_id` | UUID | no | foreign key → `variant` |
| `name` | VARCHAR(60) | no |  |
| `value_text` | VARCHAR(200) | yes |  |
| `value_num` | NUMERIC(14, 3) | yes |  |
| `source` | VARCHAR(12) | no |  |
| `status` | VARCHAR(10) | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `value_num is not null or value_text is not null`; CHECK `source in ('feed','merchant','operator','suggestion')`; CHECK `status in ('confirmed','suggested')`; UNIQUE (variant_id, name); index (name, value_num).

### `product_correction`
A merchant's proposal to change a shared product that somebody else created.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `product_id` | UUID | no | foreign key → `product` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `field` | VARCHAR(60) | no |  |
| `old_value` | VARCHAR(4000) | no |  |
| `new_value` | VARCHAR(4000) | no |  |
| `reason` | VARCHAR(500) | no |  |
| `status` | VARCHAR(10) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('waiting','accepted','rejected')`.

### `return_rule`
The return promise of a shop: days and cost.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant`, unique |
| `window_days` | BIGINT | no |  |
| `return_cost_paise` | BIGINT | no |  |
| `notes` | VARCHAR(500) | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `window_days >= 0`; UNIQUE index (merchant_id).

### `variant`
One version of a product, for example Red, 3 jars.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `product_id` | UUID | no | foreign key → `product` |
| `sku` | VARCHAR(80) | no | unique |
| `name` | VARCHAR(120) | no |  |
| `gtin` | VARCHAR(14) | yes | unique |
| `colour` | VARCHAR(30) | no |  |
| `id` | UUID | no | primary key |

## Feeds and jobs

### `feed`
A merchant's named product file. New versions of the file are uploaded to the same feed. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `name` | VARCHAR(120) | no |  |
| `file_format` | VARCHAR(10) | no |  |
| `file_key` | VARCHAR(300) | no |  |
| `file_name` | VARCHAR(200) | no |  |
| `file_sha256` | VARCHAR(64) | no |  |
| `data_as_of` | TIMESTAMP WITH TIME ZONE | no |  |
| `state` | VARCHAR(10) | no |  |
| `kind` | VARCHAR(10) | no |  |
| `source_url` | VARCHAR(500) | yes |  |
| `every_hours` | BIGINT | yes |  |
| `next_run_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `failures` | BIGINT | no |  |
| `last_message` | VARCHAR(300) | no |  |
| `columns` | JSONB | no |  |
| `examples` | JSONB | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `kind in ('full','changes')`; CHECK `state in ('draft','active','paused')`; UNIQUE (merchant_id, name).

### `feed_mapping`
Which column of the merchant's file is which field.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `feed_id` | UUID | no | foreign key → `feed`, unique |
| `version` | BIGINT | no |  |
| `mapping` | JSONB | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: UNIQUE index (feed_id).

### `feed_row_error`
One wrong row of a file, with the reason.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `run_id` | UUID | no | foreign key → `feed_run` |
| `row_number` | BIGINT | no |  |
| `field` | VARCHAR(80) | no |  |
| `reason` | VARCHAR(300) | no |  |
| `raw` | JSONB | no |  |
| `id` | UUID | no | primary key |

### `feed_run`
One test or publishing of a feed file, with counts.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `feed_id` | UUID | no | foreign key → `feed` |
| `mode` | VARCHAR(10) | no |  |
| `status` | VARCHAR(10) | no |  |
| `file_name` | VARCHAR(200) | no |  |
| `file_sha256` | VARCHAR(64) | no |  |
| `total_rows` | BIGINT | no |  |
| `accepted_rows` | BIGINT | no |  |
| `rejected_rows` | BIGINT | no |  |
| `changed_offers` | BIGINT | no |  |
| `held_rows` | BIGINT | no |  |
| `waiting_rows` | BIGINT | no |  |
| `missing_offers` | BIGINT | no |  |
| `stale_stock_rows` | BIGINT | no |  |
| `message` | VARCHAR(500) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `mode in ('test','publish')`; CHECK `status in ('queued','passed','published','partial','blocked','failed')`; UNIQUE index (feed_id, file_sha256) where `status in ('published','partial')`.

### `job`
Background work. A job is tried again twice, then it stays visible as failed.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `kind` | VARCHAR(30) | no |  |
| `payload` | JSONB | no |  |
| `status` | VARCHAR(10) | no |  |
| `attempts` | BIGINT | no |  |
| `run_after` | TIMESTAMP WITH TIME ZONE | no |  |
| `error` | VARCHAR(300) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('waiting','running','done','failed')`.

## Search, cart and quotes

### `cart_item`
One offer in a shopper's cart. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization` |
| `user_id` | UUID | no | foreign key → `app_user` |
| `offer_id` | UUID | no | foreign key → `offer` |
| `quantity` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `quantity > 0`; UNIQUE (user_id, offer_id).

### `quote`
A price held for 15 minutes. open -> approved -> payment_pending -> ordered, or rejected/expired/cancelled/replaced. A failed payment goes back to open: the quote stays valid for the rest of its time. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `buyer_user_id` | UUID | no | foreign key → `app_user` |
| `org_id` | UUID | no | foreign key → `organization` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `agent_profile_id` | UUID | yes | foreign key → `agent_profile` |
| `refreshed_from_id` | UUID | yes | foreign key → `quote` |
| `quote_no` | VARCHAR(20) | no | unique |
| `status` | VARCHAR(20) | no |  |
| `coupon_code` | VARCHAR(30) | yes |  |
| `content_hash` | VARCHAR(64) | no |  |
| `deliver_to` | VARCHAR(6) | no |  |
| `promised_date` | DATE | no |  |
| `goods_paise` | BIGINT | no |  |
| `discount_paise` | BIGINT | no |  |
| `delivery_paise` | BIGINT | no |  |
| `gst_added_paise` | BIGINT | no |  |
| `gst_included_paise` | BIGINT | no |  |
| `total_paise` | BIGINT | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('open','approved','payment_pending','ordered','rejected','expired','cancelled','replaced')`; CHECK `total_paise = goods_paise - discount_paise + delivery_paise + gst_added_paise`.

### `quote_line`
One item inside a quote.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `quote_id` | UUID | no | foreign key → `quote` |
| `offer_id` | UUID | no | foreign key → `offer` |
| `title` | VARCHAR(300) | no |  |
| `quantity` | BIGINT | no |  |
| `unit_price_paise` | BIGINT | no |  |
| `line_total_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `quantity > 0`; CHECK `line_total_paise = quantity * unit_price_paise`.

### `search_result`
One shown offer of a search with its place and points.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `session_id` | UUID | no | foreign key → `search_session` |
| `offer_id` | UUID | no | foreign key → `offer` |
| `rank` | BIGINT | no |  |
| `score` | FLOAT | no |  |
| `parts` | JSONB | no |  |
| `landed_cost_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |

### `search_session`
What was asked and shown. It never says who asked. Rows without an agent are deleted after 90 days.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `agent_profile_id` | UUID | yes | foreign key → `agent_profile` |
| `query_text` | TEXT | yes |  |
| `filters` | JSONB | no |  |
| `mode` | VARCHAR(12) | no |  |
| `ranking_version` | VARCHAR(20) | no |  |
| `result_count` | BIGINT | no |  |
| `chosen_offer_id` | UUID | yes | foreign key → `offer` |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `stock_reservation`
Pieces that are held for one quote until it ends.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `quote_id` | UUID | no | foreign key → `quote` |
| `offer_id` | UUID | no | foreign key → `offer` |
| `quantity` | BIGINT | no |  |
| `status` | VARCHAR(10) | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('held','consumed','released')`; index (offer_id, expires_at).

## Approval, payment, orders and returns

### `approval`
Proof that a human said yes to one exact amount, with a copy of what the page showed.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `quote_id` | UUID | no | foreign key → `quote`, unique |
| `requested_by_profile_id` | UUID | yes | foreign key → `agent_profile` |
| `status` | VARCHAR(10) | no |  |
| `amount_paise` | BIGINT | no |  |
| `decided_by_user_id` | UUID | yes | foreign key → `app_user` |
| `decided_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `address_id` | UUID | yes | foreign key → `address` |
| `payment_method` | VARCHAR(20) | yes |  |
| `agent_note` | VARCHAR(500) | yes |  |
| `snapshot` | JSONB | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('pending','approved','rejected','expired')`; UNIQUE index (quote_id).

### `customer_order`
A paid order of a shopper. One for each quote. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `order_no` | VARCHAR(20) | no | unique |
| `quote_id` | UUID | no | foreign key → `quote`, unique |
| `payment_intent_id` | UUID | no | foreign key → `payment_intent`, unique |
| `buyer_user_id` | UUID | no | foreign key → `app_user` |
| `org_id` | UUID | no | foreign key → `organization` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `agent_profile_id` | UUID | yes | foreign key → `agent_profile` |
| `status` | VARCHAR(20) | no |  |
| `deliver_to` | VARCHAR(6) | no |  |
| `address_encrypted` | VARCHAR(1500) | yes |  |
| `promised_date` | DATE | no |  |
| `accept_by` | TIMESTAMP WITH TIME ZONE | yes |  |
| `goods_paise` | BIGINT | no |  |
| `discount_paise` | BIGINT | no |  |
| `delivery_paise` | BIGINT | no |  |
| `gst_added_paise` | BIGINT | no |  |
| `total_paise` | BIGINT | no |  |
| `snapshot` | JSONB | no |  |
| `delivered_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `cancelled_by` | VARCHAR(10) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('ordered', 'accepted', 'packed', 'part_shipped', 'shipped', 'delivered', 'cancelled', 'returned')`; CHECK `total_paise = goods_paise - discount_paise + delivery_paise + gst_added_paise`; UNIQUE index (payment_intent_id); UNIQUE index (quote_id).

### `order_line`
One item of an order. It keeps the title and price of that day.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `order_id` | UUID | no | foreign key → `customer_order` |
| `offer_id` | UUID | no | foreign key → `offer` |
| `title` | VARCHAR(300) | no |  |
| `quantity` | BIGINT | no |  |
| `unit_price_paise` | BIGINT | no |  |
| `line_total_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |

### `payment_event`
provider_event_id is unique, so a repeated message is processed only once.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `provider_event_id` | VARCHAR(80) | no | unique |
| `intent_id` | UUID | no | foreign key → `payment_intent` |
| `event_type` | VARCHAR(30) | no |  |
| `payload` | JSONB | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `payment_intent`
One try to pay a quote. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `quote_id` | UUID | no | foreign key → `quote` |
| `user_id` | UUID | no | foreign key → `app_user` |
| `amount_paise` | BIGINT | no |  |
| `refunded_paise` | BIGINT | no |  |
| `status` | VARCHAR(10) | no |  |
| `provider` | VARCHAR(30) | no |  |
| `provider_ref` | VARCHAR(80) | no | unique |
| `failure_reason` | VARCHAR(200) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `refunded_paise between 0 and amount_paise`; CHECK `status in ('pending','succeeded','failed','refunded','mismatch')`; UNIQUE index (quote_id) where `status = 'pending'`; UNIQUE index (quote_id) where `status = 'succeeded'`.

### `refund`
'approved' does not mean the money has arrived: requested -> approved -> sent_to_partner -> completed.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `payment_intent_id` | UUID | no | foreign key → `payment_intent` |
| `return_request_id` | UUID | yes | foreign key → `return_request` |
| `amount_paise` | BIGINT | no |  |
| `status` | VARCHAR(20) | no |  |
| `attempts` | BIGINT | no |  |
| `provider_ref` | VARCHAR(80) | yes |  |
| `reason` | VARCHAR(300) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `amount_paise > 0`; CHECK `status in ('requested','approved','sent_to_partner','completed','failed')`.

### `return_line`
Which pieces of an order go back.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `return_id` | UUID | no | foreign key → `return_request` |
| `order_line_id` | UUID | no | foreign key → `order_line` |
| `quantity` | BIGINT | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `quantity > 0`.

### `return_request`
A buyer wants to send something back: reason, solution, state.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `order_id` | UUID | no | foreign key → `customer_order` |
| `reason_code` | VARCHAR(30) | no |  |
| `solution` | VARCHAR(10) | no |  |
| `reason` | VARCHAR(500) | no |  |
| `photo_file_id` | UUID | yes | foreign key → `stored_file` |
| `refund_paise` | BIGINT | no |  |
| `status` | VARCHAR(20) | no |  |
| `merchant_note` | VARCHAR(500) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `solution in ('refund','replace','repair')`; CHECK `status in ('requested','approved','rejected','completed')`.

### `shipment`
One parcel. An order can have several; it is complete when all have arrived.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `order_id` | UUID | no | foreign key → `customer_order` |
| `carrier` | VARCHAR(60) | no |  |
| `tracking_no` | VARCHAR(60) | no | unique |
| `status` | VARCHAR(12) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('shipped','delivered')`.

### `shipment_event`
event_at is when it happened, created_at is when we heard about it. History is sorted by event_at.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `order_id` | UUID | no | foreign key → `customer_order` |
| `shipment_id` | UUID | yes | foreign key → `shipment` |
| `provider_event_id` | VARCHAR(80) | yes | unique |
| `event_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `status` | VARCHAR(20) | no |  |
| `note` | VARCHAR(300) | no |  |
| `tracking_ref` | VARCHAR(60) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

## AI agents

### `agent_app`
An outside AI assistant that applied to use the gateway. An operator reviews it.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `name` | VARCHAR(80) | no | unique |
| `developer` | VARCHAR(120) | no |  |
| `contact_email` | VARCHAR(254) | no |  |
| `description` | VARCHAR(1000) | no |  |
| `status` | VARCHAR(20) | no |  |
| `client_id` | VARCHAR(60) | no | unique |
| `client_secret_hash` | VARCHAR(64) | no |  |
| `redirect_uri` | VARCHAR(300) | no |  |
| `privacy_url` | VARCHAR(300) | no |  |
| `status_note` | VARCHAR(300) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('pending','approved','paused','stopped')`.

### `agent_auth_code`
The one-time code between consent and the first token (OAuth authorization code with PKCE).

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `profile_id` | UUID | no | foreign key → `agent_profile` |
| `code_hash` | VARCHAR(64) | no | unique |
| `code_challenge` | VARCHAR(128) | yes |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `used_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `agent_call`
Every tool call, allowed or refused, with the reason.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `profile_id` | UUID | no | foreign key → `agent_profile` |
| `profile_version` | BIGINT | no |  |
| `tool` | VARCHAR(60) | no |  |
| `purpose` | VARCHAR(200) | no |  |
| `outcome` | VARCHAR(10) | no |  |
| `refusal_code` | VARCHAR(60) | yes |  |
| `refusal_reason` | VARCHAR(500) | yes |  |
| `arguments` | JSONB | no |  |
| `duration_ms` | BIGINT | no |  |
| `request_id` | VARCHAR(20) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: index (profile_id, created_at).

### `agent_profile`
One buyer's permission for one agent. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `user_id` | UUID | no | foreign key → `app_user` |
| `agent_app_id` | UUID | no | foreign key → `agent_app` |
| `status` | VARCHAR(20) | no |  |
| `refresh_token_hash` | VARCHAR(64) | yes | unique |
| `current_version` | BIGINT | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('active','revoked')`; UNIQUE index (user_id, agent_app_id) where `status = 'active'`.

### `agent_profile_version`
Permissions are never edited in place: each change adds a version, so history is provable.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `profile_id` | UUID | no | foreign key → `agent_profile` |
| `version` | BIGINT | no |  |
| `scopes` | JSONB | no |  |
| `category_slugs` | JSONB | no |  |
| `per_order_limit_paise` | BIGINT | no |  |
| `monthly_limit_paise` | BIGINT | no |  |
| `approval_mode` | VARCHAR(20) | no |  |
| `consent_text` | TEXT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `approval_mode in ('every','above_amount')`; CHECK `per_order_limit_paise > 0 and monthly_limit_paise >= per_order_limit_paise`; UNIQUE (profile_id, version).

### `agent_spend`
Counts towards the monthly limit while open (approval asked) or spent (ordered).

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `profile_id` | UUID | no | foreign key → `agent_profile` |
| `quote_id` | UUID | no | foreign key → `quote`, unique |
| `month` | VARCHAR(7) | no |  |
| `amount_paise` | BIGINT | no |  |
| `status` | VARCHAR(10) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('open','spent','released')`; index (profile_id, month); UNIQUE index (quote_id).

### `agent_token`
A short-lived key of an agent. Only its hash is stored.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `profile_id` | UUID | no | foreign key → `agent_profile` |
| `token_hash` | VARCHAR(64) | no | unique |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

## Company sourcing

### `award`
The recommended supplier and the company's decision on it.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_id` | UUID | no | foreign key → `rfq`, unique |
| `quote_version_id` | UUID | no | foreign key → `supplier_quote_version` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `recommended_by_user_id` | UUID | no | foreign key → `app_user` |
| `score` | FLOAT | no |  |
| `reason` | TEXT | no |  |
| `comparison` | TEXT | no |  |
| `question` | VARCHAR(500) | yes |  |
| `question_answer` | VARCHAR(500) | yes |  |
| `status` | VARCHAR(10) | no |  |
| `decided_by_user_id` | UUID | yes | foreign key → `app_user` |
| `decided_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `decision_note` | VARCHAR(500) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('pending','approved','rejected')`; UNIQUE index (rfq_id).

### `goods_receipt`
Which pieces of a purchase order arrived, accepted and rejected.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `po_id` | UUID | no | foreign key → `purchase_order` |
| `received_by_user_id` | UUID | no | foreign key → `app_user` |
| `quantity_accepted` | BIGINT | no |  |
| `quantity_rejected` | BIGINT | no |  |
| `notes` | VARCHAR(500) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `quantity_accepted >= 0 and quantity_rejected >= 0 and quantity_accepted + quantity_rejected > 0`.

### `org_budget`
What a company may spend on a category this year. The approver sees what is left. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | no | foreign key → `organization` |
| `category` | VARCHAR(60) | no |  |
| `amount_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `amount_paise > 0`; UNIQUE (org_id, category).

### `purchase_order`
The formal order of a company to a supplier. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `po_no` | VARCHAR(20) | no | unique |
| `rfq_id` | UUID | no | foreign key → `rfq`, unique |
| `org_id` | UUID | no | foreign key → `organization` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `issued_by_user_id` | UUID | no | foreign key → `app_user` |
| `status` | VARCHAR(20) | no |  |
| `description` | VARCHAR(300) | no |  |
| `deliver_to` | VARCHAR(6) | no |  |
| `deliver_by` | DATE | no |  |
| `quantity` | BIGINT | no |  |
| `unit_price_paise` | BIGINT | no |  |
| `goods_paise` | BIGINT | no |  |
| `freight_paise` | BIGINT | no |  |
| `gst_rate_bp` | BIGINT | no |  |
| `gst_paise` | BIGINT | no |  |
| `total_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('issued','part_received','received')`; CHECK `total_paise = goods_paise + freight_paise + gst_paise`; UNIQUE index (rfq_id).

### `rfq`
Request for quotation, owned by the buying company. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_no` | VARCHAR(20) | no | unique |
| `org_id` | UUID | no | foreign key → `organization` |
| `created_by_user_id` | UUID | no | foreign key → `app_user` |
| `created_by_profile_id` | UUID | yes | foreign key → `agent_profile` |
| `title` | VARCHAR(200) | no |  |
| `status` | VARCHAR(20) | no |  |
| `deliver_to` | VARCHAR(6) | no |  |
| `required_days` | BIGINT | no |  |
| `required_by` | DATE | no |  |
| `deadline_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `round_no` | BIGINT | no |  |
| `min_warranty_months` | BIGINT | no |  |
| `budget_category` | VARCHAR(60) | yes |  |
| `weight_price` | BIGINT | no |  |
| `weight_delivery` | BIGINT | no |  |
| `weight_reliability` | BIGINT | no |  |
| `is_demo` | BOOLEAN | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `required_days > 0`; CHECK `status in ('draft', 'open', 'closed', 'awaiting_approval', 'approved', 'rejected', 'ordered')`; CHECK `weight_price + weight_delivery + weight_reliability = 100`.

### `rfq_delivery`
One warehouse and its share. The shares add up to the quantity.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_id` | UUID | no | foreign key → `rfq` |
| `label` | VARCHAR(80) | no |  |
| `pincode` | VARCHAR(6) | no |  |
| `quantity` | BIGINT | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `quantity > 0`.

### `rfq_line`
Version 1 supports one item per RFQ (the unique rfq_id enforces it).

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_id` | UUID | no | foreign key → `rfq`, unique |
| `description` | VARCHAR(300) | no |  |
| `specifications` | TEXT | no |  |
| `quantity` | BIGINT | no |  |
| `id` | UUID | no | primary key |

Rules: CHECK `quantity > 0`; UNIQUE index (rfq_id).

### `rfq_question`
All invited suppliers see the question and the answer, never who asked.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_id` | UUID | no | foreign key → `rfq` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `question` | VARCHAR(500) | no |  |
| `answer` | VARCHAR(1000) | yes |  |
| `answered_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `rfq_supplier`
Which suppliers are invited to a request, and if they answered.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_id` | UUID | no | foreign key → `rfq` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `status` | VARCHAR(10) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('invited','quoted','declined')`; UNIQUE (rfq_id, merchant_id).

### `supplier_invoice`
Compared with the purchase order and goods received (three-way match).

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `po_id` | UUID | no | foreign key → `purchase_order` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `invoice_no` | VARCHAR(60) | no |  |
| `quantity` | BIGINT | no |  |
| `unit_price_paise` | BIGINT | no |  |
| `freight_paise` | BIGINT | no |  |
| `gst_paise` | BIGINT | no |  |
| `total_paise` | BIGINT | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `quantity > 0`; UNIQUE (merchant_id, invoice_no).

### `supplier_quote`
The quotation of one supplier for one request. The numbers are in its versions. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `rfq_id` | UUID | no | foreign key → `rfq` |
| `merchant_id` | UUID | no | foreign key → `merchant` |
| `current_version` | BIGINT | no |  |
| `late_accepted` | BOOLEAN | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: UNIQUE (rfq_id, merchant_id).

### `supplier_quote_version`
landed_paise excludes GST; total_paise includes it. The two are never mixed. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `supplier_quote_id` | UUID | no | foreign key → `supplier_quote` |
| `version` | BIGINT | no |  |
| `unit_price_paise` | BIGINT | no |  |
| `goods_paise` | BIGINT | no |  |
| `freight_paise` | BIGINT | no |  |
| `landed_paise` | BIGINT | no |  |
| `gst_rate_bp` | BIGINT | no |  |
| `gst_paise` | BIGINT | no |  |
| `total_paise` | BIGINT | no |  |
| `delivery_days` | BIGINT | no |  |
| `offered_quantity` | BIGINT | no |  |
| `pack_size` | BIGINT | no |  |
| `pack_price_paise` | BIGINT | no |  |
| `warranty_months` | BIGINT | no |  |
| `valid_until` | DATE | no |  |
| `round_no` | BIGINT | no |  |
| `is_late` | BOOLEAN | no |  |
| `notes` | VARCHAR(500) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `delivery_days > 0`; CHECK `landed_paise = goods_paise + freight_paise`; CHECK `offered_quantity > 0 and pack_size > 0`; CHECK `total_paise = landed_paise + gst_paise`; UNIQUE (supplier_quote_id, version).

## Safety and records

### `ai_call`
Every call to a language model: which prompt version, cost, time, and whether the answer was valid.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | yes | foreign key → `organization` |
| `task` | VARCHAR(40) | no |  |
| `model` | VARCHAR(80) | no |  |
| `prompt_version` | VARCHAR(40) | no |  |
| `input_tokens` | BIGINT | no |  |
| `output_tokens` | BIGINT | no |  |
| `cost_paise` | FLOAT | no |  |
| `latency_ms` | BIGINT | no |  |
| `result` | VARCHAR(20) | no |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `audit_event`
Append-only history: a database trigger refuses UPDATE and DELETE. **Protected by row-level security.**

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `org_id` | UUID | yes | foreign key → `organization` |
| `actor_type` | VARCHAR(10) | no |  |
| `actor_id` | UUID | yes |  |
| `action` | VARCHAR(60) | no |  |
| `entity_type` | VARCHAR(40) | no |  |
| `entity_id` | UUID | yes |  |
| `details` | JSONB | no |  |
| `before` | JSONB | yes |  |
| `after` | JSONB | yes |  |
| `request_id` | VARCHAR(20) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: index (entity_type, entity_id).

### `idempotency_key`
The key and answer of a request, so that a repeat gets the same answer.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `owner` | VARCHAR(80) | no |  |
| `operation` | VARCHAR(60) | no |  |
| `key` | VARCHAR(100) | no |  |
| `request_hash` | VARCHAR(64) | no |  |
| `response` | JSONB | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: UNIQUE (owner, operation, key).

### `ops_case`
Something a person at ShopSherpa must look at: a dispute, a wrong payment amount, a repeated GST number.

| Column | Type | Empty allowed | Key |
|---|---|---|---|
| `kind` | VARCHAR(30) | no |  |
| `title` | VARCHAR(200) | no |  |
| `details` | VARCHAR(1000) | no |  |
| `order_id` | UUID | yes | foreign key → `customer_order` |
| `merchant_id` | UUID | yes | foreign key → `merchant` |
| `product_id` | UUID | yes | foreign key → `product` |
| `status` | VARCHAR(10) | no |  |
| `closing_note` | VARCHAR(500) | yes |  |
| `id` | UUID | no | primary key |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |

Rules: CHECK `status in ('open','closed')`.

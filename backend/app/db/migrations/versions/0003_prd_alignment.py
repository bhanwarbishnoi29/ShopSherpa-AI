"""Bring the schema in line with the PRD, keep existing data, and add row-level security

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


# Old value -> new value. Runs after the new columns exist and before they become NOT NULL.
DATA = [
    "UPDATE delivery_rule SET pin_from = rpad(pin_prefix, 6, '0')::int, pin_to = rpad(pin_prefix, 6, '9')::int "
    "WHERE pin_prefix <> ''",
    "UPDATE delivery_rule SET pin_from = 100000, pin_to = 999999 WHERE pin_prefix = ''",
    "UPDATE merchant SET status = CASE status WHEN 'approved' THEN 'active' WHEN 'suspended' THEN 'paused' "
    "ELSE 'registered' END, legal_name = display_name",
    # The old percentage becomes 100 earlier orders with that share on time.
    "UPDATE merchant SET history_orders = 100, history_late = (100 - reliability_pct) / 2",
    "UPDATE quote SET quote_no = 'Q-' || upper(substr(replace(id::text, '-', ''), 1, 8))",
    "UPDATE customer_order SET gst_added_paise = total_paise - goods_paise - delivery_paise",
    "UPDATE customer_order SET status = 'ordered' WHERE status = 'confirmed'",
    "UPDATE shipment_event SET event_at = created_at",
    "UPDATE shipment_event SET status = 'ordered' WHERE status = 'confirmed'",
    "UPDATE return_request SET reason_code = 'other', solution = 'refund'",
    "UPDATE return_request SET status = CASE status WHEN 'refunded' THEN 'completed' WHEN 'accepted' THEN 'approved' "
    "ELSE status END",
    "UPDATE payment_intent p SET refunded_paise = p.amount_paise FROM refund r WHERE r.payment_intent_id = p.id",
    "UPDATE rfq SET required_by = (deadline_at AT TIME ZONE 'Asia/Kolkata')::date + required_days::int",
    "UPDATE supplier_quote_version v SET offered_quantity = goods_paise / unit_price_paise, "
    "pack_price_paise = unit_price_paise, valid_until = (created_at + interval '30 days')::date",
    "UPDATE agent_profile_version SET approval_mode = 'every'",
    "UPDATE agent_profile_version SET scopes = (SELECT jsonb_agg(CASE s WHEN 'offers:read' THEN 'catalogue.read' "
    "WHEN 'quotes:create' THEN 'quote.create' WHEN 'approvals:request' THEN 'order.request' "
    "WHEN 'orders:read' THEN 'order.read_own' ELSE 'rfq.draft' END) FROM jsonb_array_elements_text(scopes) s)",
    "UPDATE agent_spend SET status = 'open' WHERE status = 'held'",
    # Agents connected in the old way must be connected again through the new consent page.
    "UPDATE agent_profile SET status = 'revoked', revoked_at = now() WHERE status = 'active'",
    "UPDATE category SET parent_slug = CASE WHEN slug IN ('mixer_grinder', 'electric_kettle') THEN 'kitchen' "
    "WHEN slug = 'led_batten' THEN 'lighting' WHEN slug = 'backpack' THEN 'home' ELSE 'electronics' END",
    "INSERT INTO category (id, slug, name, synonyms, attribute_schema) SELECT gen_random_uuid(), v.slug, v.name, "
    "'[]', '{}' FROM (VALUES ('kitchen', 'Kitchen'), ('home', 'Home'), ('lighting', 'Lighting'), "
    "('electronics', 'Electronics')) AS v(slug, name) WHERE EXISTS (SELECT 1 FROM category) "
    "ON CONFLICT (slug) DO NOTHING",
]

OLD_CHECKS = [
    ('agent_profile_version', 'ck_agent_profile_version_approval_mode'),
    ('agent_spend', 'ck_agent_spend_status'),
    ('app_user', 'ck_app_user_role'),
    ('customer_order', 'ck_customer_order_status'),
    ('feed_run', 'ck_feed_run_status'),
    ('merchant', 'ck_merchant_reliability'),
    ('merchant', 'ck_merchant_status'),
    ('payment_intent', 'ck_payment_intent_status'),
    ('quote', 'ck_quote_status'),
    ('quote', 'ck_quote_total_adds_up'),
    ('return_request', 'ck_return_request_status'),
]

NEW_CHECKS = [
    ('agent_profile_version', 'ck_agent_profile_version_approval_mode',
     "CHECK (((approval_mode)::text = ANY ((ARRAY['every'::character varying, 'above_amount'::character varying])::text[])))"),
    ('agent_spend', 'ck_agent_spend_status',
     "CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'spent'::character varying, 'released'::character varying])::text[])))"),
    ('app_user', 'ck_app_user_role',
     "CHECK (((role)::text = ANY ((ARRAY['consumer'::character varying, 'merchant'::character varying, 'catalogue_manager'::character varying, 'supplier'::character varying, 'requester'::character varying, 'approver'::character varying, 'operator'::character varying])::text[])))"),
    ('customer_order', 'ck_customer_order_status',
     "CHECK (((status)::text = ANY ((ARRAY['ordered'::character varying, 'accepted'::character varying, 'packed'::character varying, 'part_shipped'::character varying, 'shipped'::character varying, 'delivered'::character varying, 'cancelled'::character varying, 'returned'::character varying])::text[])))"),
    ('customer_order', 'ck_customer_order_total',
     'CHECK ((total_paise = (((goods_paise - discount_paise) + delivery_paise) + gst_added_paise)))'),
    ('delivery_rule', 'ck_delivery_rule_area',
     'CHECK ((((pin_from >= 100000) AND (pin_from <= 999999)) AND ((pin_to >= pin_from) AND (pin_to <= 999999))))'),
    ('feed', 'ck_feed_kind',
     "CHECK (((kind)::text = ANY ((ARRAY['full'::character varying, 'changes'::character varying])::text[])))"),
    ('feed', 'ck_feed_state',
     "CHECK (((state)::text = ANY ((ARRAY['draft'::character varying, 'active'::character varying, 'paused'::character varying])::text[])))"),
    ('feed_run', 'ck_feed_run_status',
     "CHECK (((status)::text = ANY ((ARRAY['queued'::character varying, 'passed'::character varying, 'published'::character varying, 'partial'::character varying, 'blocked'::character varying, 'failed'::character varying])::text[])))"),
    ('merchant', 'ck_merchant_status',
     "CHECK (((status)::text = ANY ((ARRAY['registered'::character varying, 'details_complete'::character varying, 'under_review'::character varying, 'active'::character varying, 'paused'::character varying, 'closed'::character varying])::text[])))"),
    ('offer', 'ck_offer_price_within_mrp',
     'CHECK (((mrp_paise IS NULL) OR (price_paise <= mrp_paise)))'),
    ('payment_intent', 'ck_payment_intent_refund_within_payment',
     'CHECK (((refunded_paise >= 0) AND (refunded_paise <= amount_paise)))'),
    ('payment_intent', 'ck_payment_intent_status',
     "CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'succeeded'::character varying, 'failed'::character varying, 'refunded'::character varying, 'mismatch'::character varying])::text[])))"),
    ('product_attribute', 'ck_product_attribute_source',
     "CHECK (((source)::text = ANY ((ARRAY['feed'::character varying, 'merchant'::character varying, 'operator'::character varying, 'suggestion'::character varying])::text[])))"),
    ('product_attribute', 'ck_product_attribute_status',
     "CHECK (((status)::text = ANY ((ARRAY['confirmed'::character varying, 'suggested'::character varying])::text[])))"),
    ('quote', 'ck_quote_status',
     "CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'approved'::character varying, 'payment_pending'::character varying, 'ordered'::character varying, 'rejected'::character varying, 'expired'::character varying, 'cancelled'::character varying, 'replaced'::character varying])::text[])))"),
    ('quote', 'ck_quote_total_adds_up',
     'CHECK ((total_paise = (((goods_paise - discount_paise) + delivery_paise) + gst_added_paise)))'),
    ('refund', 'ck_refund_amount',
     'CHECK ((amount_paise > 0))'),
    ('refund', 'ck_refund_status',
     "CHECK (((status)::text = ANY ((ARRAY['requested'::character varying, 'approved'::character varying, 'sent_to_partner'::character varying, 'completed'::character varying, 'failed'::character varying])::text[])))"),
    ('return_request', 'ck_return_request_solution',
     "CHECK (((solution)::text = ANY ((ARRAY['refund'::character varying, 'replace'::character varying, 'repair'::character varying])::text[])))"),
    ('return_request', 'ck_return_request_status',
     "CHECK (((status)::text = ANY ((ARRAY['requested'::character varying, 'approved'::character varying, 'rejected'::character varying, 'completed'::character varying])::text[])))"),
    ('supplier_quote_version', 'ck_supplier_quote_version_quantity',
     'CHECK (((offered_quantity > 0) AND (pack_size > 0)))'),
]

# Private rows are visible to their organization, to the merchant of the deal, or to a declared system step.
SYSTEM = "current_setting('app.system', true) = 'on'"
ORG = "org_id = nullif(current_setting('app.org_id', true), '')::uuid"
MERCHANT = "merchant_id = nullif(current_setting('app.merchant_id', true), '')::uuid"
INVITED = ("id IN (SELECT rfq_id FROM rfq_supplier WHERE merchant_id = "
           "nullif(current_setting('app.merchant_id', true), '')::uuid)")
BUYERS_RFQ = "rfq_id IN (SELECT id FROM rfq WHERE org_id = nullif(current_setting('app.org_id', true), '')::uuid)"
MY_USERS = "user_id IN (SELECT id FROM app_user WHERE org_id = nullif(current_setting('app.org_id', true), '')::uuid)"
RETURN_PHOTO = ("id IN (SELECT r.photo_file_id FROM return_request r JOIN customer_order o ON o.id = r.order_id "
                "WHERE o.merchant_id = nullif(current_setting('app.merchant_id', true), '')::uuid)")
POLICIES = {
    "quote": [ORG, MERCHANT], "customer_order": [ORG, MERCHANT], "purchase_order": [ORG, MERCHANT],
    "cart_item": [ORG], "address": [ORG], "notification": [ORG], "stored_file": [ORG, RETURN_PHOTO], "org_budget": [ORG],
    "feed": [MERCHANT], "merchant_bank_account": [MERCHANT], "merchant_document": [MERCHANT],
    "rfq": [ORG, INVITED], "supplier_quote": [MERCHANT, BUYERS_RFQ], "agent_profile": [MY_USERS],
    "payment_intent": [MY_USERS],
}
# Prices of an open RFQ: only the supplier who wrote them. Not the buyer, not the operator, not even system steps.
SEALED = ("EXISTS (SELECT 1 FROM supplier_quote q JOIN rfq r ON r.id = q.rfq_id WHERE q.id = supplier_quote_id AND "
          "(q.merchant_id = nullif(current_setting('app.merchant_id', true), '')::uuid OR r.status <> 'open' "
          "OR r.deadline_at <= now()))")


def upgrade() -> None:
    for table, name in OLD_CHECKS:
        op.drop_constraint(op.f(name), table, type_="check")
    op.create_table('job',
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('attempts', sa.BigInteger(), nullable=False),
    sa.Column('run_after', sa.DateTime(timezone=True), nullable=False),
    sa.Column('error', sa.String(length=300), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint("status in ('waiting','running','done','failed')", name=op.f('ck_job_status')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_job'))
    )
    op.create_index(op.f('ix_job_created_at'), 'job', ['created_at'], unique=False)
    op.create_index(op.f('ix_job_status'), 'job', ['status'], unique=False)
    op.create_table('login_failure',
    sa.Column('email_hash', sa.String(length=64), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_login_failure'))
    )
    op.create_index(op.f('ix_login_failure_created_at'), 'login_failure', ['created_at'], unique=False)
    op.create_index(op.f('ix_login_failure_email_hash'), 'login_failure', ['email_hash'], unique=False)
    op.create_table('ai_call',
    sa.Column('org_id', sa.Uuid(), nullable=True),
    sa.Column('task', sa.String(length=40), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=False),
    sa.Column('prompt_version', sa.String(length=40), nullable=False),
    sa.Column('input_tokens', sa.BigInteger(), nullable=False),
    sa.Column('output_tokens', sa.BigInteger(), nullable=False),
    sa.Column('cost_paise', sa.Float(), nullable=False),
    sa.Column('latency_ms', sa.BigInteger(), nullable=False),
    sa.Column('result', sa.String(length=20), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_ai_call_org_id_organization')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_call'))
    )
    op.create_index(op.f('ix_ai_call_created_at'), 'ai_call', ['created_at'], unique=False)
    op.create_index(op.f('ix_ai_call_org_id'), 'ai_call', ['org_id'], unique=False)
    op.create_table('notification',
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('body', sa.String(length=600), nullable=False),
    sa.Column('link', sa.String(length=200), nullable=True),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('dedupe_key', sa.String(length=120), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_notification_org_id_organization')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notification')),
    sa.UniqueConstraint('dedupe_key', name=op.f('uq_notification_dedupe_key'))
    )
    op.create_index(op.f('ix_notification_created_at'), 'notification', ['created_at'], unique=False)
    op.create_index(op.f('ix_notification_org_id'), 'notification', ['org_id'], unique=False)
    op.create_table('org_budget',
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('category', sa.String(length=60), nullable=False),
    sa.Column('amount_paise', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_org_budget_amount')),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_org_budget_org_id_organization')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_org_budget')),
    sa.UniqueConstraint('org_id', 'category', name=op.f('uq_org_budget_org_id_category'))
    )
    op.create_index(op.f('ix_org_budget_created_at'), 'org_budget', ['created_at'], unique=False)
    op.create_index(op.f('ix_org_budget_org_id'), 'org_budget', ['org_id'], unique=False)
    op.create_table('stored_file',
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('storage_key', sa.String(length=300), nullable=False),
    sa.Column('content_type', sa.String(length=60), nullable=False),
    sa.Column('file_name', sa.String(length=200), nullable=False),
    sa.Column('size', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint("kind in ('product_image','merchant_document','return_photo')", name=op.f('ck_stored_file_kind')),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_stored_file_org_id_organization')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_stored_file'))
    )
    op.create_index(op.f('ix_stored_file_created_at'), 'stored_file', ['created_at'], unique=False)
    op.create_index(op.f('ix_stored_file_org_id'), 'stored_file', ['org_id'], unique=False)
    op.create_table('address',
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('label', sa.String(length=40), nullable=False),
    sa.Column('text_encrypted', sa.String(length=1500), nullable=False),
    sa.Column('pincode', sa.String(length=6), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_address_org_id_organization')),
    sa.ForeignKeyConstraint(['user_id'], ['app_user.id'], name=op.f('fk_address_user_id_app_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_address')),
    sa.UniqueConstraint('user_id', 'label', name=op.f('uq_address_user_id_label'))
    )
    op.create_index(op.f('ix_address_created_at'), 'address', ['created_at'], unique=False)
    op.create_index(op.f('ix_address_org_id'), 'address', ['org_id'], unique=False)
    op.create_index(op.f('ix_address_user_id'), 'address', ['user_id'], unique=False)
    op.create_table('coupon',
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('amount_paise', sa.BigInteger(), nullable=False),
    sa.Column('minimum_paise', sa.BigInteger(), nullable=False),
    sa.Column('valid_until', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_coupon_amount')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_coupon_merchant_id_merchant'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_coupon')),
    sa.UniqueConstraint('merchant_id', 'code', name=op.f('uq_coupon_merchant_id_code'))
    )
    op.create_index(op.f('ix_coupon_created_at'), 'coupon', ['created_at'], unique=False)
    op.create_index(op.f('ix_coupon_merchant_id'), 'coupon', ['merchant_id'], unique=False)
    op.create_table('merchant_bank_account',
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('partner_token', sa.String(length=80), nullable=False),
    sa.Column('last_digits', sa.String(length=4), nullable=False),
    sa.Column('usable_from', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_merchant_bank_account_merchant_id_merchant'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_merchant_bank_account'))
    )
    op.create_index(op.f('ix_merchant_bank_account_created_at'), 'merchant_bank_account', ['created_at'], unique=False)
    op.create_index(op.f('ix_merchant_bank_account_merchant_id'), 'merchant_bank_account', ['merchant_id'], unique=False)
    op.create_table('merchant_document',
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=80), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['file_id'], ['stored_file.id'], name=op.f('fk_merchant_document_file_id_stored_file')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_merchant_document_merchant_id_merchant'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_merchant_document'))
    )
    op.create_index(op.f('ix_merchant_document_created_at'), 'merchant_document', ['created_at'], unique=False)
    op.create_index(op.f('ix_merchant_document_file_id'), 'merchant_document', ['file_id'], unique=False)
    op.create_index(op.f('ix_merchant_document_merchant_id'), 'merchant_document', ['merchant_id'], unique=False)
    op.create_table('merchant_score',
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('orders', sa.BigInteger(), nullable=False),
    sa.Column('cancelled', sa.BigInteger(), nullable=False),
    sa.Column('late', sa.BigInteger(), nullable=False),
    sa.Column('score', sa.Numeric(precision=5, scale=1, asdecimal=False), nullable=False),
    sa.Column('on_time_pct', sa.Numeric(precision=5, scale=1, asdecimal=False), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint('score between 0 and 100 and on_time_pct between 0 and 100', name=op.f('ck_merchant_score_range')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_merchant_score_merchant_id_merchant'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_merchant_score')),
    sa.UniqueConstraint('merchant_id', 'day', name=op.f('uq_merchant_score_merchant_id_day'))
    )
    op.create_index(op.f('ix_merchant_score_created_at'), 'merchant_score', ['created_at'], unique=False)
    op.create_index(op.f('ix_merchant_score_merchant_id'), 'merchant_score', ['merchant_id'], unique=False)
    op.create_table('one_time_code',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('purpose', sa.String(length=40), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('attempts', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['app_user.id'], name=op.f('fk_one_time_code_user_id_app_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_one_time_code'))
    )
    op.create_index(op.f('ix_one_time_code_created_at'), 'one_time_code', ['created_at'], unique=False)
    op.create_index(op.f('ix_one_time_code_user_id'), 'one_time_code', ['user_id'], unique=False)
    op.create_table('user_session',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['app_user.id'], name=op.f('fk_user_session_user_id_app_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user_session')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_user_session_token_hash'))
    )
    op.create_index(op.f('ix_user_session_created_at'), 'user_session', ['created_at'], unique=False)
    op.create_index(op.f('ix_user_session_user_id'), 'user_session', ['user_id'], unique=False)
    op.create_table('agent_auth_code',
    sa.Column('profile_id', sa.Uuid(), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('code_challenge', sa.String(length=128), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['profile_id'], ['agent_profile.id'], name=op.f('fk_agent_auth_code_profile_id_agent_profile'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_agent_auth_code')),
    sa.UniqueConstraint('code_hash', name=op.f('uq_agent_auth_code_code_hash'))
    )
    op.create_index(op.f('ix_agent_auth_code_created_at'), 'agent_auth_code', ['created_at'], unique=False)
    op.create_index(op.f('ix_agent_auth_code_profile_id'), 'agent_auth_code', ['profile_id'], unique=False)
    op.create_table('product_correction',
    sa.Column('product_id', sa.Uuid(), nullable=False),
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('field', sa.String(length=60), nullable=False),
    sa.Column('old_value', sa.String(length=4000), nullable=False),
    sa.Column('new_value', sa.String(length=4000), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint("status in ('waiting','accepted','rejected')", name=op.f('ck_product_correction_status')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_product_correction_merchant_id_merchant')),
    sa.ForeignKeyConstraint(['product_id'], ['product.id'], name=op.f('fk_product_correction_product_id_product'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_product_correction'))
    )
    op.create_index(op.f('ix_product_correction_created_at'), 'product_correction', ['created_at'], unique=False)
    op.create_index(op.f('ix_product_correction_merchant_id'), 'product_correction', ['merchant_id'], unique=False)
    op.create_index(op.f('ix_product_correction_product_id'), 'product_correction', ['product_id'], unique=False)
    op.create_table('rfq_delivery',
    sa.Column('rfq_id', sa.Uuid(), nullable=False),
    sa.Column('label', sa.String(length=80), nullable=False),
    sa.Column('pincode', sa.String(length=6), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_rfq_delivery_quantity')),
    sa.ForeignKeyConstraint(['rfq_id'], ['rfq.id'], name=op.f('fk_rfq_delivery_rfq_id_rfq'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rfq_delivery'))
    )
    op.create_index(op.f('ix_rfq_delivery_rfq_id'), 'rfq_delivery', ['rfq_id'], unique=False)
    op.create_table('rfq_question',
    sa.Column('rfq_id', sa.Uuid(), nullable=False),
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('question', sa.String(length=500), nullable=False),
    sa.Column('answer', sa.String(length=1000), nullable=True),
    sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_rfq_question_merchant_id_merchant')),
    sa.ForeignKeyConstraint(['rfq_id'], ['rfq.id'], name=op.f('fk_rfq_question_rfq_id_rfq'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rfq_question'))
    )
    op.create_index(op.f('ix_rfq_question_created_at'), 'rfq_question', ['created_at'], unique=False)
    op.create_index(op.f('ix_rfq_question_merchant_id'), 'rfq_question', ['merchant_id'], unique=False)
    op.create_index(op.f('ix_rfq_question_rfq_id'), 'rfq_question', ['rfq_id'], unique=False)
    op.create_table('cart_item',
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('offer_id', sa.Uuid(), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_cart_item_quantity')),
    sa.ForeignKeyConstraint(['offer_id'], ['offer.id'], name=op.f('fk_cart_item_offer_id_offer'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_cart_item_org_id_organization')),
    sa.ForeignKeyConstraint(['user_id'], ['app_user.id'], name=op.f('fk_cart_item_user_id_app_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cart_item')),
    sa.UniqueConstraint('user_id', 'offer_id', name=op.f('uq_cart_item_user_id_offer_id'))
    )
    op.create_index(op.f('ix_cart_item_created_at'), 'cart_item', ['created_at'], unique=False)
    op.create_index(op.f('ix_cart_item_offer_id'), 'cart_item', ['offer_id'], unique=False)
    op.create_index(op.f('ix_cart_item_org_id'), 'cart_item', ['org_id'], unique=False)
    op.create_index(op.f('ix_cart_item_user_id'), 'cart_item', ['user_id'], unique=False)
    op.create_table('match_decision',
    sa.Column('merchant_id', sa.Uuid(), nullable=False),
    sa.Column('product_id', sa.Uuid(), nullable=False),
    sa.Column('offer_id', sa.Uuid(), nullable=True),
    sa.Column('points', sa.BigInteger(), nullable=False),
    sa.Column('parts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('row', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('decided_by_user_id', sa.Uuid(), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint("status in ('auto_joined','waiting','joined','separate')", name=op.f('ck_match_decision_status')),
    sa.ForeignKeyConstraint(['decided_by_user_id'], ['app_user.id'], name=op.f('fk_match_decision_decided_by_user_id_app_user')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_match_decision_merchant_id_merchant')),
    sa.ForeignKeyConstraint(['offer_id'], ['offer.id'], name=op.f('fk_match_decision_offer_id_offer'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['product_id'], ['product.id'], name=op.f('fk_match_decision_product_id_product')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_match_decision'))
    )
    op.create_index(op.f('ix_match_decision_created_at'), 'match_decision', ['created_at'], unique=False)
    op.create_index(op.f('ix_match_decision_decided_by_user_id'), 'match_decision', ['decided_by_user_id'], unique=False)
    op.create_index(op.f('ix_match_decision_merchant_id'), 'match_decision', ['merchant_id'], unique=False)
    op.create_index(op.f('ix_match_decision_offer_id'), 'match_decision', ['offer_id'], unique=False)
    op.create_index(op.f('ix_match_decision_product_id'), 'match_decision', ['product_id'], unique=False)
    op.create_table('offer_change',
    sa.Column('offer_id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=True),
    sa.Column('field', sa.String(length=20), nullable=False),
    sa.Column('old_value', sa.String(length=60), nullable=True),
    sa.Column('new_value', sa.String(length=60), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.ForeignKeyConstraint(['offer_id'], ['offer.id'], name=op.f('fk_offer_change_offer_id_offer'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['run_id'], ['feed_run.id'], name=op.f('fk_offer_change_run_id_feed_run')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_offer_change'))
    )
    op.create_index(op.f('ix_offer_change_created_at'), 'offer_change', ['created_at'], unique=False)
    op.create_index(op.f('ix_offer_change_offer_id'), 'offer_change', ['offer_id'], unique=False)
    op.create_index(op.f('ix_offer_change_run_id'), 'offer_change', ['run_id'], unique=False)
    op.create_table('ops_case',
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('details', sa.String(length=1000), nullable=False),
    sa.Column('order_id', sa.Uuid(), nullable=True),
    sa.Column('merchant_id', sa.Uuid(), nullable=True),
    sa.Column('product_id', sa.Uuid(), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('closing_note', sa.String(length=500), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint("status in ('open','closed')", name=op.f('ck_ops_case_status')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'], name=op.f('fk_ops_case_merchant_id_merchant')),
    sa.ForeignKeyConstraint(['order_id'], ['customer_order.id'], name=op.f('fk_ops_case_order_id_customer_order')),
    sa.ForeignKeyConstraint(['product_id'], ['product.id'], name=op.f('fk_ops_case_product_id_product')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ops_case'))
    )
    op.create_index(op.f('ix_ops_case_created_at'), 'ops_case', ['created_at'], unique=False)
    op.create_index(op.f('ix_ops_case_merchant_id'), 'ops_case', ['merchant_id'], unique=False)
    op.create_index(op.f('ix_ops_case_order_id'), 'ops_case', ['order_id'], unique=False)
    op.create_index(op.f('ix_ops_case_product_id'), 'ops_case', ['product_id'], unique=False)
    op.create_table('shipment',
    sa.Column('order_id', sa.Uuid(), nullable=False),
    sa.Column('carrier', sa.String(length=60), nullable=False),
    sa.Column('tracking_no', sa.String(length=60), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False),
    sa.CheckConstraint("status in ('shipped','delivered')", name=op.f('ck_shipment_status')),
    sa.ForeignKeyConstraint(['order_id'], ['customer_order.id'], name=op.f('fk_shipment_order_id_customer_order'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_shipment')),
    sa.UniqueConstraint('tracking_no', name=op.f('uq_shipment_tracking_no'))
    )
    op.create_index(op.f('ix_shipment_created_at'), 'shipment', ['created_at'], unique=False)
    op.create_index(op.f('ix_shipment_order_id'), 'shipment', ['order_id'], unique=False)
    op.create_table('return_line',
    sa.Column('return_id', sa.Uuid(), nullable=False),
    sa.Column('order_line_id', sa.Uuid(), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_return_line_quantity')),
    sa.ForeignKeyConstraint(['order_line_id'], ['order_line.id'], name=op.f('fk_return_line_order_line_id_order_line')),
    sa.ForeignKeyConstraint(['return_id'], ['return_request.id'], name=op.f('fk_return_line_return_id_return_request'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_return_line'))
    )
    op.create_index(op.f('ix_return_line_order_line_id'), 'return_line', ['order_line_id'], unique=False)
    op.create_index(op.f('ix_return_line_return_id'), 'return_line', ['return_id'], unique=False)
    op.drop_index(op.f('ix_refresh_token_created_at'), table_name='refresh_token')
    op.drop_index(op.f('ix_refresh_token_user_id'), table_name='refresh_token')
    op.add_column('agent_app', sa.Column('redirect_uri', sa.String(length=300), server_default='', nullable=False))
    op.add_column('agent_app', sa.Column('privacy_url', sa.String(length=300), server_default='', nullable=False))
    op.add_column('agent_app', sa.Column('status_note', sa.String(length=300), nullable=True))
    op.add_column('agent_app', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('agent_call', sa.Column('purpose', sa.String(length=200), server_default='', nullable=False))
    op.add_column('agent_call', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('agent_profile', sa.Column('refresh_token_hash', sa.String(length=64), nullable=True))
    op.add_column('agent_profile', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.drop_constraint(op.f('uq_agent_profile_connection_key_hash'), 'agent_profile', type_='unique')
    op.create_unique_constraint(op.f('uq_agent_profile_refresh_token_hash'), 'agent_profile', ['refresh_token_hash'])
    op.add_column('agent_profile_version', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('agent_spend', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('agent_token', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('app_user', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('approval', sa.Column('address_id', sa.Uuid(), nullable=True))
    op.add_column('approval', sa.Column('payment_method', sa.String(length=20), nullable=True))
    op.add_column('approval', sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False))
    op.add_column('approval', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.create_index(op.f('ix_approval_address_id'), 'approval', ['address_id'], unique=False)
    op.create_foreign_key(op.f('fk_approval_address_id_address'), 'approval', 'address', ['address_id'], ['id'], ondelete='SET NULL')
    op.add_column('audit_event', sa.Column('before', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('audit_event', sa.Column('after', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('audit_event', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('award', sa.Column('comparison', sa.Text(), server_default='', nullable=False))
    op.add_column('award', sa.Column('question', sa.String(length=500), nullable=True))
    op.add_column('award', sa.Column('question_answer', sa.String(length=500), nullable=True))
    op.add_column('award', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('category', sa.Column('parent_slug', sa.String(length=60), nullable=True))
    op.create_index(op.f('ix_category_parent_slug'), 'category', ['parent_slug'], unique=False)
    op.add_column('customer_order', sa.Column('address_encrypted', sa.String(length=1500), nullable=True))
    op.add_column('customer_order', sa.Column('accept_by', sa.DateTime(timezone=True), nullable=True))
    op.add_column('customer_order', sa.Column('discount_paise', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('customer_order', sa.Column('gst_added_paise', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('customer_order', sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False))
    op.add_column('customer_order', sa.Column('cancelled_by', sa.String(length=10), nullable=True))
    op.add_column('customer_order', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('delivery_rule', sa.Column('pin_from', sa.BigInteger(), nullable=True))
    op.add_column('delivery_rule', sa.Column('pin_to', sa.BigInteger(), nullable=True))
    op.drop_constraint(op.f('uq_delivery_rule_merchant_id_pin_prefix'), 'delivery_rule', type_='unique')
    op.create_unique_constraint(op.f('uq_delivery_rule_merchant_id_pin_from_pin_to'), 'delivery_rule', ['merchant_id', 'pin_from', 'pin_to'])
    op.add_column('feed', sa.Column('state', sa.String(length=10), server_default='draft', nullable=False))
    op.add_column('feed', sa.Column('kind', sa.String(length=10), server_default='full', nullable=False))
    op.add_column('feed', sa.Column('source_url', sa.String(length=500), nullable=True))
    op.add_column('feed', sa.Column('every_hours', sa.BigInteger(), nullable=True))
    op.add_column('feed', sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('feed', sa.Column('failures', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('feed', sa.Column('last_message', sa.String(length=300), server_default='', nullable=False))
    op.add_column('feed', sa.Column('examples', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False))
    op.add_column('feed', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.create_index(op.f('ix_feed_next_run_at'), 'feed', ['next_run_at'], unique=False)
    op.add_column('feed_mapping', sa.Column('version', sa.BigInteger(), server_default='1', nullable=False))
    op.add_column('feed_mapping', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('feed_row_error', sa.Column('raw', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False))
    op.add_column('feed_run', sa.Column('changed_offers', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('feed_run', sa.Column('held_rows', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('feed_run', sa.Column('waiting_rows', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('feed_run', sa.Column('missing_offers', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('feed_run', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('goods_receipt', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('idempotency_key', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('merchant', sa.Column('legal_name', sa.String(length=160), server_default='', nullable=False))
    op.add_column('merchant', sa.Column('support_phone_encrypted', sa.String(length=300), nullable=True))
    op.add_column('merchant', sa.Column('address_encrypted', sa.String(length=1500), nullable=True))
    op.add_column('merchant', sa.Column('gstin_encrypted', sa.String(length=300), nullable=True))
    op.add_column('merchant', sa.Column('gstin_index', sa.String(length=64), nullable=True))
    op.add_column('merchant', sa.Column('pincode', sa.String(length=6), nullable=True))
    op.add_column('merchant', sa.Column('review_flags', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('merchant', sa.Column('review_note', sa.String(length=500), nullable=True))
    op.add_column('merchant', sa.Column('packing_days', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('merchant', sa.Column('history_orders', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('merchant', sa.Column('history_cancelled', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('merchant', sa.Column('history_late', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('merchant', sa.Column('api_secret_encrypted', sa.String(length=300), nullable=True))
    op.add_column('merchant', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.drop_constraint(op.f('uq_merchant_feed_api_key_hash'), 'merchant', type_='unique')
    op.create_index(op.f('ix_merchant_gstin_index'), 'merchant', ['gstin_index'], unique=False)
    op.add_column('offer', sa.Column('feed_id', sa.Uuid(), nullable=True))
    op.add_column('offer', sa.Column('title', sa.String(length=200), server_default='', nullable=False))
    op.add_column('offer', sa.Column('area_from', sa.BigInteger(), nullable=True))
    op.add_column('offer', sa.Column('area_to', sa.BigInteger(), nullable=True))
    op.add_column('offer', sa.Column('mrp_paise', sa.BigInteger(), nullable=True))
    op.add_column('offer', sa.Column('held_price_paise', sa.BigInteger(), nullable=True))
    op.add_column('offer', sa.Column('missing_runs', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('offer', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.create_index(op.f('ix_offer_feed_id'), 'offer', ['feed_id'], unique=False)
    op.create_foreign_key(op.f('fk_offer_feed_id_feed'), 'offer', 'feed', ['feed_id'], ['id'], ondelete='SET NULL')
    op.add_column('organization', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('payment_event', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('payment_intent', sa.Column('refunded_paise', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('payment_intent', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('price_history', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('product', sa.Column('model', sa.String(length=60), server_default='', nullable=False))
    op.add_column('product', sa.Column('country_of_origin', sa.String(length=60), server_default='India', nullable=False))
    op.add_column('product', sa.Column('image_file_id', sa.Uuid(), nullable=True))
    op.add_column('product', sa.Column('image_reported', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('product', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.drop_constraint(op.f('uq_product_category_id_brand_name'), 'product', type_='unique')
    op.create_index(op.f('ix_product_image_file_id'), 'product', ['image_file_id'], unique=False)
    op.create_index('ix_product_match', 'product', ['category_id', 'model'], unique=False)
    op.create_foreign_key(op.f('fk_product_image_file_id_stored_file'), 'product', 'stored_file', ['image_file_id'], ['id'])
    op.add_column('product_attribute', sa.Column('source', sa.String(length=12), server_default='merchant', nullable=False))
    op.add_column('product_attribute', sa.Column('status', sa.String(length=10), server_default='confirmed', nullable=False))
    op.add_column('purchase_order', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('quote', sa.Column('quote_no', sa.String(length=20), nullable=True))
    op.add_column('quote', sa.Column('coupon_code', sa.String(length=30), nullable=True))
    op.add_column('quote', sa.Column('content_hash', sa.String(length=64), server_default='', nullable=False))
    op.add_column('quote', sa.Column('discount_paise', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('quote', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.create_unique_constraint(op.f('uq_quote_quote_no'), 'quote', ['quote_no'])
    op.add_column('refund', sa.Column('status', sa.String(length=20), server_default='completed', nullable=False))
    op.add_column('refund', sa.Column('attempts', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('refund', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.alter_column('refund', 'provider_ref',
               existing_type=sa.VARCHAR(length=80),
               nullable=True)
    op.drop_index(op.f('ix_refund_payment_intent_id'), table_name='refund')
    op.create_index(op.f('ix_refund_payment_intent_id'), 'refund', ['payment_intent_id'], unique=False)
    op.add_column('return_request', sa.Column('reason_code', sa.String(length=30), nullable=True))
    op.add_column('return_request', sa.Column('solution', sa.String(length=10), nullable=True))
    op.add_column('return_request', sa.Column('photo_file_id', sa.Uuid(), nullable=True))
    op.add_column('return_request', sa.Column('refund_paise', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('return_request', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.drop_index(op.f('ix_return_request_order_id'), table_name='return_request')
    op.create_index(op.f('ix_return_request_order_id'), 'return_request', ['order_id'], unique=False)
    op.create_index(op.f('ix_return_request_photo_file_id'), 'return_request', ['photo_file_id'], unique=False)
    op.create_foreign_key(op.f('fk_return_request_photo_file_id_stored_file'), 'return_request', 'stored_file', ['photo_file_id'], ['id'])
    op.add_column('return_rule', sa.Column('return_cost_paise', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('rfq', sa.Column('required_by', sa.Date(), nullable=True))
    op.add_column('rfq', sa.Column('round_no', sa.BigInteger(), server_default='1', nullable=False))
    op.add_column('rfq', sa.Column('min_warranty_months', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('rfq', sa.Column('budget_category', sa.String(length=60), nullable=True))
    op.add_column('rfq', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('rfq_supplier', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('search_result', sa.Column('parts', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False))
    op.add_column('search_session', sa.Column('mode', sa.String(length=12), server_default='filters', nullable=False))
    op.add_column('search_session', sa.Column('ranking_version', sa.String(length=20), server_default='', nullable=False))
    op.add_column('search_session', sa.Column('chosen_offer_id', sa.Uuid(), nullable=True))
    op.add_column('search_session', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.drop_index(op.f('ix_search_session_user_id'), table_name='search_session')
    op.create_index(op.f('ix_search_session_chosen_offer_id'), 'search_session', ['chosen_offer_id'], unique=False)
    op.drop_constraint(op.f('fk_search_session_user_id_app_user'), 'search_session', type_='foreignkey')
    op.create_foreign_key(op.f('fk_search_session_chosen_offer_id_offer'), 'search_session', 'offer', ['chosen_offer_id'], ['id'], ondelete='SET NULL')
    op.add_column('shipment_event', sa.Column('shipment_id', sa.Uuid(), nullable=True))
    op.add_column('shipment_event', sa.Column('provider_event_id', sa.String(length=80), nullable=True))
    op.add_column('shipment_event', sa.Column('event_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('shipment_event', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.create_index(op.f('ix_shipment_event_shipment_id'), 'shipment_event', ['shipment_id'], unique=False)
    op.create_unique_constraint(op.f('uq_shipment_event_provider_event_id'), 'shipment_event', ['provider_event_id'])
    op.create_foreign_key(op.f('fk_shipment_event_shipment_id_shipment'), 'shipment_event', 'shipment', ['shipment_id'], ['id'], ondelete='CASCADE')
    op.add_column('stock_reservation', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.create_index('ix_reservation_offer_expiry', 'stock_reservation', ['offer_id', 'expires_at'], unique=False)
    op.add_column('supplier_invoice', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('supplier_quote', sa.Column('late_accepted', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('supplier_quote', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('supplier_quote_version', sa.Column('offered_quantity', sa.BigInteger(), nullable=True))
    op.add_column('supplier_quote_version', sa.Column('pack_size', sa.BigInteger(), server_default='1', nullable=False))
    op.add_column('supplier_quote_version', sa.Column('pack_price_paise', sa.BigInteger(), nullable=True))
    op.add_column('supplier_quote_version', sa.Column('warranty_months', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('supplier_quote_version', sa.Column('valid_until', sa.Date(), nullable=True))
    op.add_column('supplier_quote_version', sa.Column('round_no', sa.BigInteger(), server_default='1', nullable=False))
    op.add_column('supplier_quote_version', sa.Column('is_late', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('supplier_quote_version', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('clock_timestamp()'), nullable=False))
    op.add_column('variant', sa.Column('gtin', sa.String(length=14), nullable=True))
    op.add_column('variant', sa.Column('colour', sa.String(length=30), server_default='', nullable=False))
    op.create_unique_constraint(op.f('uq_variant_gtin'), 'variant', ['gtin'])

    # ---- Move the existing data into the new shape ----
    for statement in DATA:
        op.execute(statement)
    op.alter_column('delivery_rule', 'pin_from', nullable=False)
    op.alter_column('delivery_rule', 'pin_to', nullable=False)
    op.alter_column('quote', 'quote_no', nullable=False)
    op.alter_column('return_request', 'reason_code', nullable=False)
    op.alter_column('return_request', 'solution', nullable=False)
    op.alter_column('rfq', 'required_by', nullable=False)
    op.alter_column('shipment_event', 'event_at', nullable=False)
    op.alter_column('supplier_quote_version', 'offered_quantity', nullable=False)
    op.alter_column('supplier_quote_version', 'pack_price_paise', nullable=False)
    op.alter_column('supplier_quote_version', 'valid_until', nullable=False)
    op.drop_table('refresh_token')
    op.drop_column('agent_profile', 'connection_key_hash')
    op.drop_column('delivery_rule', 'pin_prefix')
    op.drop_column('merchant', 'feed_api_key_hash')
    op.drop_column('merchant', 'reliability_pct')
    op.drop_column('search_session', 'user_id')
    for table, name, definition in NEW_CHECKS:
        op.execute(f'ALTER TABLE {table} ADD CONSTRAINT "{name}" {definition}')
    op.execute("CREATE SEQUENCE order_no_seq")
    op.execute("CREATE SEQUENCE po_no_seq")
    op.execute("CREATE SEQUENCE rfq_no_seq")
    op.execute("CREATE SEQUENCE quote_no_seq START 1001")
    # Fast search for a part of a word in 30,000 products and more.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE INDEX ix_product_words ON product USING gin "
               "((brand || ' ' || name || ' ' || model) gin_trgm_ops)")
    op.execute("CREATE INDEX ix_variant_words ON variant USING gin (name gin_trgm_ops)")
    _row_level_security()


def _row_level_security() -> None:
    """The application works as the role shopsherpa_app. It owns nothing, so the policies apply to it."""
    user, admin, exists = op.get_bind().execute(sa.text(
        "SELECT rolname, rolsuper OR rolcreaterole, EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'shopsherpa_app') "
        "FROM pg_roles WHERE rolname = current_user")).one()
    member = exists and op.get_bind().scalar(sa.text("SELECT pg_has_role(current_user, 'shopsherpa_app', 'MEMBER')"))
    if not admin and not member:
        raise RuntimeError(f"The database user {user} may not create the restricted role. Run once as database "
                           f"administrator: CREATE ROLE shopsherpa_app; GRANT shopsherpa_app TO {user}; "
                           "(see docs/LOCAL_SETUP.md, section 6)")
    if not exists:
        op.execute("CREATE ROLE shopsherpa_app NOLOGIN")
    if not member:
        op.execute(f'GRANT shopsherpa_app TO "{user}"')
    op.execute("GRANT USAGE ON SCHEMA public TO shopsherpa_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO shopsherpa_app")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO shopsherpa_app")
    op.execute("REVOKE UPDATE, DELETE ON audit_event FROM shopsherpa_app")
    for table, rules in POLICIES.items():
        condition = " OR ".join([SYSTEM, *rules])
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_scope ON {table} USING ({condition}) WITH CHECK ({condition})")
    # Everybody may add to the audit history; reading it is limited.
    op.execute("ALTER TABLE audit_event ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY audit_event_read ON audit_event FOR SELECT USING ({SYSTEM} OR {ORG})")
    op.execute("CREATE POLICY audit_event_add ON audit_event FOR INSERT WITH CHECK (true)")
    op.execute("ALTER TABLE supplier_quote_version ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY sealed_prices ON supplier_quote_version USING ({SEALED}) WITH CHECK ({SEALED})")


def downgrade() -> None:
    raise NotImplementedError("This migration changes data. To go back, restore a database backup")

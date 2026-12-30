// Made by backend/scripts/make_types.py from app/schemas/catalogue.py. Do not edit.
import type { OfferResult } from './search'

export interface Category {
  id: string
  slug: string
  parent_slug: string | null
  name: string
  attribute_schema: Record<string, any>
}

export interface VariantIn {
  sku: string
  name: string
  gtin?: string | null
  attributes?: Record<string, string | number>
}

export interface Fact {
  name: string
  value: string | number
  source: string
  status: string
}

export interface Variant {
  id: string
  sku: string
  name: string
  gtin: string | null
  facts: Fact[]
  attributes: Record<string, any>
}

export interface ProductCreate {
  category_slug: string
  name: string
  brand: string
  model?: string
  country_of_origin?: string
  description?: string
  variants: VariantIn[]
}

export interface ProductUpdate {
  name?: string | null
  brand?: string | null
  model?: string | null
  description?: string | null
  status?: 'active' | 'archived' | null
  version: number
}

export interface Product {
  id: string
  name: string
  brand: string
  model: string
  description: string
  country_of_origin: string
  image_file_id: string | null
  category: string
  category_name: string
  status: string
  quality_score: number
  quality_issues: string[]
  is_demo: boolean
  version: number
  can_edit: boolean
  offer_count: number
  from_price_paise: number | null
  variants: Variant[]
}

export interface ProductDetail {
  id: string
  name: string
  brand: string
  model: string
  description: string
  country_of_origin: string
  image_file_id: string | null
  category: string
  category_name: string
  status: string
  quality_score: number
  quality_issues: string[]
  is_demo: boolean
  version: number
  can_edit: boolean
  offer_count: number
  from_price_paise: number | null
  variants: Variant[]
  offers: OfferResult[]
}

export interface ImageIn {
  file_id: string
}

export interface CorrectionIn {
  field: string
  new_value: string
  reason: string
}

export interface Correction {
  id: string
  product_id: string
  product_name: string
  merchant_name: string
  field: string
  old_value: string
  new_value: string
  reason: string
  status: string
  created_at: string
}

export interface JoinSide {
  title: string
  brand: string
  model: string
  variant: string
  attributes: Record<string, any>
}

export interface Join {
  id: string
  merchant_name: string
  product_id: string
  points: number
  parts: Record<string, number>
  status: string
  row: JoinSide
  known: JoinSide
  created_at: string
}

export interface JoinDecision {
  decision: 'join' | 'separate'
  note?: string
}

export interface NoteIn {
  note: string
}

export interface PriceStepIn {
  min_qty: number
  unit_price_paise: number
}

export interface OfferFields {
  price_paise: number
  mrp_paise?: number | null
  stock_qty: number
  moq?: number
  gst_rate_bp?: number
  price_includes_gst?: boolean
  status?: 'active' | 'paused'
  price_steps?: PriceStepIn[]
}

export interface OfferCreate {
  price_paise: number
  mrp_paise?: number | null
  stock_qty: number
  moq?: number
  gst_rate_bp?: number
  price_includes_gst?: boolean
  status?: 'active' | 'paused'
  price_steps?: PriceStepIn[]
  variant_id: string
  merchant_sku: string
}

export interface MyOffer {
  id: string
  variant_id: string
  product_id: string
  title: string
  merchant_sku: string
  price_paise: number
  mrp_paise: number | null
  held_price_paise: number | null
  stock_qty: number
  reserved_qty: number
  moq: number
  gst_rate_bp: number
  price_includes_gst: boolean
  status: string
  price_steps: PriceStepIn[]
  stock_updated_at: string
  stock_freshness: string
}

export interface PricePoint {
  price_paise: number
  created_at: string
}

export interface PriceCheck {
  unit_price_paise: number
  quantity: number
  goods_paise: number
  delivery_paise: number
  before_gst_paise: number
  gst_added_paise: number
  gst_included_paise: number
  total_paise: number
  cheaper_quantity: number | null
  cheaper_goods_paise: number | null
}

export interface DeliveryRuleIn {
  pin_from: number
  pin_to: number
  charge_paise: number
  free_above_paise?: number | null
  days: number
}

export interface MerchantUpdate {
  display_name: string
  description?: string
  support_email: string
  support_phone: string
  packing_days?: number
  return_window_days?: number
  return_cost_paise?: number
  return_notes?: string
  delivery_rules: DeliveryRuleIn[]
}

export interface MerchantDetails {
  legal_name: string
  trade_name: string
  gstin?: string | null
  address: string
  city: string
  pincode: string
  support_phone: string
}

export interface Reliability {
  score: number | null
  is_new: boolean
  orders: number
  cancelled_pct: number
  late_pct: number
  cancelled_effect: number
  late_effect: number
}

export interface Document {
  title: string
  file_id: string
}

export interface Merchant {
  id: string
  status: string
  review_note: string | null
  supplies_b2b: boolean
  display_name: string
  legal_name: string
  description: string
  support_email: string | null
  support_phone: string | null
  address: string | null
  city: string | null
  pincode: string | null
  gstin: string | null
  packing_days: number
  return_window_days: number
  return_cost_paise: number
  return_notes: string
  delivery_rules: DeliveryRuleIn[]
  documents: Document[]
  reliability: Reliability
}

export interface BankAccountIn {
  account_number: string
  ifsc: string
  code: string
}

export interface BankAccount {
  last_digits: string
  usable_from: string
  in_use: boolean
}

export interface CouponIn {
  code: string
  amount_paise: number
  minimum_paise?: number
  valid_until: string
}

export interface Coupon {
  id: string
  code: string
  amount_paise: number
  minimum_paise: number
  valid_until: string
}

export interface Task {
  title: string
  link: string
  urgent: boolean
}

export interface MerchantDashboard {
  merchant_status: string
  tasks: Task[]
  reliability: Reliability
  active_offers: number
  hidden_offers: number
  average_quality: number
  sales_30_days_paise: number
  orders_30_days: number
}

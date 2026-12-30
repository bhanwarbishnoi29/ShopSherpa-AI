// Made by backend/scripts/make_types.py from app/schemas/b2b.py. Do not edit.

export interface DeliveryPlace {
  label: string
  pincode: string
  quantity: number
}

export interface RfqFields {
  title: string
  description: string
  specifications: string[]
  quantity: number
  deliveries: DeliveryPlace[]
  required_by: string
  deadline_at: string
  min_warranty_months?: number
  budget_category?: string | null
  weight_price?: number
  weight_delivery?: number
  weight_reliability?: number
}

export interface RfqCreate {
  title: string
  description: string
  specifications: string[]
  quantity: number
  deliveries: DeliveryPlace[]
  required_by: string
  deadline_at: string
  min_warranty_months?: number
  budget_category?: string | null
  weight_price?: number
  weight_delivery?: number
  weight_reliability?: number
  supplier_ids?: string[]
  send_now?: boolean
}

export interface RfqUpdate {
  title: string
  description: string
  specifications: string[]
  quantity: number
  deliveries: DeliveryPlace[]
  required_by: string
  deadline_at: string
  min_warranty_months?: number
  budget_category?: string | null
  weight_price?: number
  weight_delivery?: number
  weight_reliability?: number
  supplier_ids?: string[]
}

export interface SentenceIn {
  text: string
}

export interface RfqDraftText {
  title: string
  description: string
  specifications: string[]
  quantity: number | null
  open_questions: string[]
}

export interface ReopenRequest {
  deadline_at: string
}

export interface Supplier {
  id: string
  display_name: string
  city: string | null
  description: string
  on_time_pct: number
  is_new: boolean
}

export interface RfqSupplier {
  merchant_id: string
  name: string
  status: string
  is_late: boolean
  late_accepted: boolean
}

export interface SupplierQuestion {
  id: string
  question: string
  answer: string | null
  created_at: string
}

export interface QuestionIn {
  text: string
}

export interface Check {
  ok: boolean
  title: string
  text: string
}

export interface Award {
  merchant_id: string
  supplier_name: string
  score: number
  reason: string
  comparison: string
  status: string
  landed_paise: number
  gst_paise: number
  total_paise: number
  delivery_days: number
  valid_until: string
  recommended_by: string
  decided_by: string | null
  decision_note: string | null
  decided_at: string | null
  question: string | null
  question_answer: string | null
  checks: Check[]
}

export interface Rfq {
  id: string
  rfq_no: string
  title: string
  status: string
  description: string
  specifications: string[]
  quantity: number
  deliveries: DeliveryPlace[]
  required_by: string
  required_days: number
  deadline_at: string
  round_no: number
  min_warranty_months: number
  budget_category: string | null
  weights: Record<string, number>
  created_by: string
  drafted_by_agent: boolean
  is_demo: boolean
  created_at: string
  suppliers: RfqSupplier[]
  questions: SupplierQuestion[]
  quotes_received: number
  sealed: boolean
  award: Award | null
  purchase_order_id: string | null
}

export interface SupplierRfq {
  id: string
  rfq_no: string
  title: string
  buyer_company: string
  status: string
  description: string
  specifications: string[]
  quantity: number
  deliveries: DeliveryPlace[]
  required_by: string
  required_days: number
  deadline_at: string
  round_no: number
  min_warranty_months: number
  my_status: string
  accepts_quotes: boolean
  late_only: boolean
  questions: SupplierQuestion[]
  result: string | null
}

export interface SupplierQuoteCreate {
  pack_price_paise: number
  pack_size?: number
  offered_quantity: number
  freight_paise?: number
  gst_rate_bp?: number
  delivery_days: number
  warranty_months?: number
  valid_until: string
  notes?: string
}

export interface SupplierQuoteVersion {
  version: number
  unit_price_paise: number
  pack_size: number
  pack_price_paise: number
  offered_quantity: number
  goods_paise: number
  freight_paise: number
  landed_paise: number
  gst_rate_bp: number
  gst_paise: number
  total_paise: number
  delivery_days: number
  warranty_months: number
  valid_until: string
  is_late: boolean
  notes: string
  created_at: string
}

export interface SupplierQuote {
  rfq_id: string
  rfq_no: string
  title: string
  current_version: number
  versions: SupplierQuoteVersion[]
}

export interface ComparisonRow {
  merchant_id: string
  supplier_name: string
  unit_price_paise: number
  pack_size: number
  offered_quantity: number
  partial_quantity: boolean
  goods_paise: number
  freight_paise: number
  landed_paise: number
  per_unit_paise: number
  gst_paise: number
  total_paise: number
  delivery_days: number
  meets_date: boolean
  warranty_months: number
  valid_until: string
  on_time_pct: number
  unmet: string[]
  price_points: number
  speed_points: number
  reliability_points: number
  points: number
  notes: string
}

export interface Comparison {
  rfq_id: string
  rfq_no: string
  title: string
  quantity: number
  required_days: number
  required_by: string
  weights: Record<string, number>
  rows: ComparisonRow[]
  best: Record<string, string | null>
  warnings: string[]
  explanation: string[]
}

export interface RecommendRequest {
  merchant_id: string
  reason: string
  extra_reason?: string
}

export interface AwardDecision {
  decision: 'approve' | 'reject' | 'ask'
  note?: string
}

export interface AnswerIn {
  answer: string
}

export interface BudgetIn {
  category: string
  amount_paise: number
}

export interface Budget {
  category: string
  amount_paise: number
  used_paise: number
  left_paise: number
}

export interface ReceiptCreate {
  quantity_accepted: number
  quantity_rejected?: number
  notes?: string
}

export interface Receipt {
  id: string
  quantity_accepted: number
  quantity_rejected: number
  notes: string
  created_at: string
}

export interface InvoiceCreate {
  invoice_no: string
  quantity: number
  unit_price_paise: number
  freight_paise?: number
  gst_paise: number
}

export interface Invoice {
  id: string
  invoice_no: string
  quantity: number
  unit_price_paise: number
  freight_paise: number
  gst_paise: number
  total_paise: number
  created_at: string
}

export interface MatchRow {
  check: string
  purchase_order: string
  goods_received: string
  invoice: string
  ok: boolean
  difference: string | null
}

export interface Match {
  status: 'waiting' | 'matched' | 'differences'
  message: string
  rows: MatchRow[]
  payable_goods_paise: number | null
  payable_total_paise: number | null
}

export interface PurchaseOrder {
  id: string
  po_no: string
  rfq_id: string
  status: string
  buyer_company: string
  supplier_name: string
  description: string
  deliveries: DeliveryPlace[]
  deliver_by: string
  quantity: number
  unit_price_paise: number
  goods_paise: number
  freight_paise: number
  gst_rate_bp: number
  gst_paise: number
  total_paise: number
  created_at: string
  receipts: Receipt[]
  invoices: Invoice[]
  match: Match
}

export interface SourcingReport {
  start: string
  end: string
  orders: number
  spend_paise: number
  average_days_to_order: number | null
  by_supplier: Record<string, any>[]
}

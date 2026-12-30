// Made by backend/scripts/make_types.py from app/schemas/checkout.py. Do not edit.

export interface QuoteItem {
  offer_id: string
  quantity?: number
}

export interface QuoteCreate {
  items: QuoteItem[]
  deliver_to: string
  coupon?: string | null
  search_id?: string | null
}

export interface QuoteLine {
  offer_id: string
  title: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
}

export interface OrderLine {
  offer_id: string
  title: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
  id: string
}

export interface Change {
  field: string
  label: string
  old: string
  new: string
}

export interface AgentUse {
  profile_id: string
  name: string
  note: string | null
  used_paise: number
  monthly_limit_paise: number
}

export interface Quote {
  id: string
  quote_no: string
  status: string
  merchant_id: string
  merchant_name: string
  merchant_city: string | null
  product_id: string
  agent: AgentUse | null
  deliver_to: string
  promised_date: string
  goods_paise: number
  discount_paise: number
  coupon_code: string | null
  delivery_paise: number
  gst_added_paise: number
  gst_included_paise: number
  total_paise: number
  returns: string
  stock_age_hours: number
  expires_at: string
  created_at: string
  lines: QuoteLine[]
  changes: Change[]
  previous_total_paise: number | null
  previous_at: string | null
  payment_id: string | null
  payment_failed: string | null
  order_id: string | null
}

export interface ApproveRequest {
  approved_total_paise: number
  address_id: string
  payment_method?: 'upi' | 'card' | 'netbanking'
}

export interface Payment {
  id: string
  quote_id: string
  status: string
  amount_paise: number
  provider: string
  redirect_url: string
  failure_reason: string | null
  message: string | null
  order_id: string | null
  order_no: string | null
}

export interface PartnerSimulation {
  outcome?: 'paid' | 'failed' | 'wrong_amount'
  send_twice?: boolean
}

export interface PaymentMessage {
  event_id: string
  payment_id: string
  status: 'paid' | 'failed'
  amount: string
}

export interface DeliveryMessage {
  event_id: string
  tracking_no: string
  status: string
  place?: string
  at: string
}

export interface CartItemIn {
  offer_id: string
  quantity?: number
}

export interface CartGroup {
  merchant_id: string
  merchant_name: string
  items: Record<string, any>[]
  goods_paise: number
  delivery_paise: number | null
  total_paise: number
}

export interface CartCheckout {
  deliver_to: string
}

export interface ShipmentEvent {
  status: string
  note: string
  tracking_ref: string | null
  event_at: string
}

export interface Shipment {
  carrier: string
  tracking_no: string
  status: string
}

export interface Refund {
  amount_paise: number
  status: string
  reason: string
  created_at: string
}

export interface Return {
  id: string
  order_id: string
  order_no: string
  reason_code: string
  solution: string
  reason: string
  photo_file_id: string | null
  refund_paise: number
  refund_status: string | null
  status: string
  merchant_note: string | null
  items: string[]
  created_at: string
}

export interface Order {
  id: string
  order_no: string
  status: string
  merchant_id: string
  merchant_name: string
  buyer_name: string
  placed_by_agent: boolean
  deliver_to: string
  address: string | null
  promised_date: string
  goods_paise: number
  discount_paise: number
  delivery_paise: number
  gst_added_paise: number
  total_paise: number
  payment_status: string
  created_at: string
  delivered_at: string | null
  accept_by: string | null
  lines: OrderLine[]
  events: ShipmentEvent[]
  shipments: Shipment[]
  refunds: Refund[]
  returns: Return[]
  can_cancel: boolean
  return_until: string | null
  return_rule: string
  upi_fee_paise: number | null
}

export interface ShipRequest {
  carrier: string
  tracking_no: string
  last_parcel?: boolean
}

export interface CancelRequest {
  reason: string
}

export interface HelpRequest {
  kind: 'not_received' | 'refund' | 'other'
  text: string
}

export interface ReturnItem {
  order_line_id: string
  quantity: number
}

export interface ReturnCreate {
  items?: ReturnItem[]
  reason_code: 'damaged' | 'wrong_item' | 'not_as_described' | 'changed_mind' | 'other'
  solution: 'replace' | 'refund' | 'repair'
  reason: string
  photo_file_id?: string | null
}

export interface ReturnDecision {
  decision: 'approve' | 'reject' | 'complete'
  note?: string
}

export interface ReturnReport {
  reason_code: string
  count: number
}

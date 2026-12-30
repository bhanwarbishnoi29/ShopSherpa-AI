// Made by backend/scripts/make_types.py from app/schemas/operations.py. Do not edit.
import type { Document } from './catalogue'

export interface MerchantReview {
  id: string
  display_name: string
  legal_name: string
  gstin: string | null
  address: string | null
  status: string
  review_flags: string[]
  review_note: string | null
  supplies_b2b: boolean
  city: string | null
  documents: Document[]
  created_at: string
}

export interface StatusUpdate {
  status: 'active' | 'send_back' | 'closed'
  note?: string
}

export interface AgentReview {
  id: string
  name: string
  developer: string
  contact_email: string
  description: string
  privacy_url: string
  redirect_uri: string
  status: string
  status_note: string | null
  created_at: string
}

export interface AgentStatusUpdate {
  status: 'approved' | 'paused' | 'stopped'
  note?: string
}

export interface AgentActivity {
  app_id: string
  agent_name: string
  status: string
  buyers: number
  calls: number
  refused_pct: number
  quotes: number
  orders: number
  quotes_to_orders_pct: number | null
  top_reasons: Record<string, number>
  flags: string[]
  last_call_at: string
}

export interface Case {
  id: string
  kind: string
  title: string
  details: string
  order_id: string | null
  merchant_id: string | null
  product_id: string | null
  status: string
  closing_note: string | null
  created_at: string
}

export interface OperationsSummary {
  merchants_waiting: number
  agents_waiting: number
  joins_waiting: number
  corrections_waiting: number
  open_cases: number
  agent_calls_24h: number
  agent_refusals_24h: number
  orders_24h: number
  failed_feeds_24h: number
  ai_cost_today_paise: number
}

export interface Audit {
  id: string
  created_at: string
  actor_type: string
  actor_name: string
  organization: string | null
  action: string
  entity_type: string
  entity_id: string | null
  details: Record<string, any>
  before: Record<string, any> | null
  after: Record<string, any> | null
}

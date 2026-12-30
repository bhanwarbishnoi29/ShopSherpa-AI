// Made by backend/scripts/make_types.py from app/schemas/agents.py. Do not edit.
import type { SearchFilters } from './search'

export interface AgentAppCreate {
  name: string
  developer: string
  contact_email: string
  privacy_url: string
  redirect_uri: string
  description?: string
}

export interface AgentApp {
  id: string
  name: string
  developer: string
  description: string
  privacy_url: string
  status: string
}

export interface AgentAppCredentials {
  id: string
  name: string
  developer: string
  description: string
  privacy_url: string
  status: string
  client_id: string
  client_secret: string
}

export interface ConnectRequest {
  id: string
  name: string
  developer: string
  description: string
  privacy_url: string
  status: string
  client_id: string
  redirect_uri: string
}

export interface Permissions {
  scopes: ('catalogue.read' | 'quote.create' | 'order.request' | 'order.read_own' | 'rfq.draft')[]
  category_slugs: string[]
  per_order_limit_paise: number
  monthly_limit_paise: number
  approval_mode?: 'every' | 'above_amount'
  code?: string | null
}

export interface ProfileCreate {
  scopes: ('catalogue.read' | 'quote.create' | 'order.request' | 'order.read_own' | 'rfq.draft')[]
  category_slugs: string[]
  per_order_limit_paise: number
  monthly_limit_paise: number
  approval_mode?: 'every' | 'above_amount'
  code?: string | null
  client_id: string
  valid_days?: number
  consent: true
  adult: true
  code_challenge?: string | null
}

export interface Profile {
  id: string
  agent_app_id: string
  agent_name: string
  developer: string
  agent_status: string
  agent_status_note: string | null
  status: string
  version: number
  scopes: string[]
  category_slugs: string[]
  per_order_limit_paise: number
  monthly_limit_paise: number
  spent_this_month_paise: number
  approval_mode: string
  expires_at: string
  created_at: string
  last_call_at: string | null
}

export interface ProfileCreated {
  id: string
  agent_app_id: string
  agent_name: string
  developer: string
  agent_status: string
  agent_status_note: string | null
  status: string
  version: number
  scopes: string[]
  category_slugs: string[]
  per_order_limit_paise: number
  monthly_limit_paise: number
  spent_this_month_paise: number
  approval_mode: string
  expires_at: string
  created_at: string
  last_call_at: string | null
  authorization_code: string
  redirect_uri: string
}

export interface Revoke {
  status: string
  revoked_at: string
  cancelled_requests: number
  released_reservations: number
}

export interface AgentCall {
  id: string
  tool: string
  purpose: string
  outcome: string
  refusal_code: string | null
  refusal_reason: string | null
  arguments: Record<string, any>
  duration_ms: number
  created_at: string
}

export interface TokenRequest {
  grant_type: 'authorization_code' | 'refresh_token'
  client_id: string
  client_secret: string
  code?: string | null
  code_verifier?: string | null
  refresh_token?: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  refresh_token: string | null
  scopes: string[]
}

export interface ToolCall {
  request_id?: string | null
  purpose: string
  arguments?: Record<string, any>
}

export interface SearchOffersArgs {
  filters: SearchFilters
  limit?: number
}

export interface GetOfferArgs {
  offer_id: string
  quantity?: number
  deliver_to?: string | null
}

export interface CreateQuoteArgs {
  offer_id: string
  quantity?: number
  deliver_to?: string | null
  address_label?: string | null
}

export interface RequestApprovalArgs {
  quote_id: string
}

export interface OrderStatusArgs {
  order_id: string
}

export interface DraftRfqArgs {
  title: string
  description: string
  specifications?: string[]
  quantity: number
  deliver_to: string
  required_by: string
}

export interface Rupees {
  currency: 'INR'
}

export interface AgentOffer {
  currency: 'INR'
  offer_id: string
  category: string
  attributes: Record<string, any>
  not_confirmed_by_seller: string[]
  merchant_content: Record<string, any>
  quantity: number
  unit_price: string
  delivery: string | null
  landed_cost: string
  arrives: string | null
  available: boolean
  stock_age_min: number
  can_quote: boolean
  score: number | null
  why: Record<string, string> | null
}

export interface AgentSearchResult {
  offers: AgentOffer[]
  left_out: Record<string, any>[]
  ranking_version: string
  message: string
}

export interface AgentQuote {
  currency: 'INR'
  quote_id: string
  quote_no: string
  lines: Record<string, any>[]
  total: string
  arrives: string
  stock_confirmed: boolean
  expires_at: string
  next_step: string
}

export interface AgentApproval {
  status: string
  approval_url: string
  expires_at: string
  month: Record<string, string>
  order_id: string | null
}

export interface AgentOrder {
  currency: 'INR'
  order_id: string
  order_no: string
  status: string
  total: string
  arrives: string
}

export interface AgentRfqDraft {
  rfq_id: string
  rfq_no: string
  status: string
  message: string
}

export interface ToolInfo {
  name: string
  description: string
  required_scope: string
  changes_something: boolean
  input_schema: Record<string, any>
  allowed: boolean
}

// Made by backend/scripts/make_types.py from app/schemas/search.py. Do not edit.

export interface AttributeFilter {
  name: string
  op?: '=' | '>=' | '<='
  value: number | string
}

export interface SearchFilters {
  category?: string | null
  keywords?: string[]
  attributes?: AttributeFilter[]
  max_landed_cost?: number | null
  quantity?: number
  sellers?: string[]
  deliver_to?: string | null
  deliver_by?: string | null
  unclear?: string[]
}

export interface ParseRequest {
  text: string
}

export interface Question {
  text: string
  field: string
  choices: Record<string, string>[]
}

export interface ParseResponse {
  filters: SearchFilters
  mode: 'patterns' | 'assistant' | 'words'
  note: string | null
  question: Question | null
}

export interface SearchRequest {
  query?: string | null
  filters?: SearchFilters | null
  deliver_to?: string | null
}

export interface OfferResult {
  offer_id: string
  product_id: string
  variant_id: string
  title: string
  brand: string
  variant_name: string
  category: string
  attributes: Record<string, any>
  merchant_id: string
  merchant_name: string
  reliability: number | null
  is_demo: boolean
  image_file_id: string | null
  returns: string
  unconfirmed: string[]
  unit_price_paise: number
  list_price_paise: number
  mrp_paise: number | null
  quantity: number
  goods_paise: number
  delivery_paise: number | null
  gst_added_paise: number
  landed_cost_paise: number
  delivery_known: boolean
  promised_date: string | null
  delivery_days: number | null
  available_qty: number
  moq: number
  stock_age_hours: number
  stock_freshness: 'fresh' | 'aging' | 'old' | 'too_old'
  can_quote: boolean
  score: number
  parts: Record<string, number>
  why_for: string
  why_against: string
}

export interface Left {
  offer_id: string
  product_id: string
  title: string
  merchant_name: string
  landed_cost_paise: number | null
  promised_date: string | null
  reasons: string[]
}

export interface SearchResponse {
  session_id: string
  filters: SearchFilters
  mode: string
  ranking_version: string
  note: string | null
  question: Question | null
  results: OfferResult[]
  left_out: Left[]
  left_out_count: number
  lowest_price_paise: number | null
  message: string
}

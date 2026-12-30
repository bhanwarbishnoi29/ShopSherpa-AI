// Made by backend/scripts/make_types.py from app/schemas/feeds.py. Do not edit.

export interface FieldInfo {
  name: string
  label: string
  required: boolean
}

export interface Feed {
  id: string
  name: string
  state: string
  kind: string
  file_name: string
  file_format: string
  columns: string[]
  examples: Record<string, string>
  data_as_of: string
  mapping: Record<string, string>
  mapping_version: number
  mapping_saved: boolean
  already_published: boolean
  source_url: string | null
  every_hours: number | null
  next_run_at: string | null
  last_message: string
  created_at: string
}

export interface MappingIn {
  mapping: Record<string, string>
}

export interface RunRequest {
  confirm_fewer_rows?: boolean
}

export interface ScheduleIn {
  source_url: string
  every_hours?: number
}

export interface RowError {
  row_number: number
  field: string
  reason: string
  sku: string
}

export interface FeedRun {
  id: string
  feed_id: string
  mode: string
  status: string
  file_name: string
  total_rows: number
  accepted_rows: number
  rejected_rows: number
  changed_offers: number
  held_rows: number
  waiting_rows: number
  missing_offers: number
  stale_stock_rows: number
  message: string
  created_at: string
}

export interface FeedRunDetail {
  id: string
  feed_id: string
  mode: string
  status: string
  file_name: string
  total_rows: number
  accepted_rows: number
  rejected_rows: number
  changed_offers: number
  held_rows: number
  waiting_rows: number
  missing_offers: number
  stale_stock_rows: number
  message: string
  created_at: string
  errors: RowError[]
}

export interface HeldPrice {
  offer_id: string
  title: string
  merchant_sku: string
  price_paise: number
  held_price_paise: number
}

export interface HeldDecision {
  decision: 'accept' | 'reject'
}

export interface ApiFeedPush {
  kind?: 'full' | 'changes'
  rows: Record<string, any>[]
}

export interface StockItem {
  sku: string
  stock: number
  updated_at: string
}

export interface StockPatch {
  items: StockItem[]
}

export interface StockPatchResult {
  updated: number
  ignored_older: number
  unknown_sku: string[]
}

export interface Job {
  id: string
  status: string
  error: string | null
  result: Record<string, any> | null
}

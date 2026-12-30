// Made by backend/scripts/make_types.py from app/schemas/identity.py. Do not edit.

export interface RegisterRequest {
  email: string
  password: string
  full_name: string
  account_type?: 'consumer' | 'merchant' | 'business'
  organization_name?: string | null
  pincode?: string | null
  supplies_b2b?: boolean
}

export interface LoginRequest {
  email: string
  password: string
}

export interface User {
  id: string
  email: string
  full_name: string
  role: 'consumer' | 'merchant' | 'catalogue_manager' | 'supplier' | 'requester' | 'approver' | 'operator'
  org_id: string
  organization_name: string
  pincode: string | null
  spending_limit_paise: number
}

export interface Session {
  user: User
  expires_at: string
}

export interface AddressIn {
  label: string
  text: string
  pincode: string
}

export interface Address {
  label: string
  text: string
  pincode: string
  id: string
}

export interface Notification {
  id: string
  kind: string
  title: string
  body: string
  link: string | null
  read_at: string | null
  created_at: string
}

export interface NotificationList {
  items: Notification[]
  unread: number
}

export interface CodeRequest {
  purpose?: 'agent' | 'bank'
}

export interface CodeSent {
  simulated_sms: string
  minutes: number
}

export interface ColleagueCreate {
  email: string
  password: string
  full_name: string
  role: 'requester' | 'approver' | 'catalogue_manager'
  spending_limit_paise?: number
}

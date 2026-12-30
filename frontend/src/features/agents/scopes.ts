import type { Permissions, Role } from '../../types'
import { day, inDays, money, words } from '../../utils/format'
import type { Rights } from './PermissionsForm'

export type Scope = Permissions['scopes'][number]
export interface ScopeInfo {
  id: Scope
  label: string
  hint: string
  roles: Role[]
}
export const SCOPES: ScopeInfo[] = [
  {
    id: 'catalogue.read',
    label: 'Search and read offers',
    hint: 'Only in the categories you allow',
    roles: ['consumer', 'requester'],
  },
  {
    id: 'quote.create',
    label: 'Prepare quotes',
    hint: 'Holds a price and stock for 15 minutes',
    roles: ['consumer'],
  },
  {
    id: 'order.request',
    label: 'Ask you to approve a purchase',
    hint: 'You still decide every time',
    roles: ['consumer'],
  },
  {
    id: 'order.read_own',
    label: 'See the status of orders it prepared',
    hint: 'Not your other orders',
    roles: ['consumer'],
  },
  {
    id: 'rfq.draft',
    label: 'Draft requests for quotation',
    hint: 'You choose the suppliers and send it',
    roles: ['requester'],
  },
]
export const scopeLabel = (id: string) => SCOPES.find((s) => s.id === id)?.label ?? id

export const CONSENT_DAYS = 90

/** One plain sentence instead of small print. */
export function consentText(name: string, r: Rights): string {
  const buys = r.scopes.includes('order.request')
  const where = r.category_slugs.length ? r.category_slugs.map((c) => words(c)).join(', ') : 'no category yet'
  return buys
    ? `${name} may prepare purchases up to ${money(r.per_order_limit_paise)} at a time and ${money(r.monthly_limit_paise)} a month in: ${where}. Nothing is bought before I say yes. This ends on ${day(inDays(CONSENT_DAYS).toISOString())}, and I can stop it at any time.`
    : `${name} may look at offers in: ${where}. It cannot ask me to buy anything. This ends on ${day(inDays(CONSENT_DAYS).toISOString())}, and I can stop it at any time.`
}

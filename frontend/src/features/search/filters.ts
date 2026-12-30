import type { Category, SearchFilters } from '../../types'
import { day, money } from '../../utils/format'

/** All filters with a value. The API accepts fewer; the screen always works with all of them. */
export type Filters = Required<SearchFilters>

export const EMPTY: Filters = {
  category: null,
  keywords: [],
  attributes: [],
  max_landed_cost: null,
  quantity: 1,
  deliver_to: null,
  deliver_by: null,
  sellers: [],
  unclear: [],
}

export interface Chip {
  key: string
  label: string
  remove: (f: Filters) => Filters
}

/** The filters as small labels that can each be removed. */
export function chipsFor(f: Filters, categories: Category[]): Chip[] {
  const category = categories.find((c) => c.slug === f.category)
  const chips: Chip[] = []
  if (f.category)
    chips.push({
      key: 'category',
      label: category?.name ?? f.category,
      remove: (x) => ({ ...x, category: null, attributes: [] }),
    })
  f.keywords.forEach((word) =>
    chips.push({
      key: `word-${word}`,
      label: word,
      remove: (x) => ({ ...x, keywords: x.keywords.filter((k) => k !== word) }),
    }),
  )
  f.attributes.forEach((a) => {
    const spec = category?.attribute_schema[a.name]
    const sign = !a.op || a.op === '=' ? '' : a.op === '>=' ? 'at least ' : 'at most '
    chips.push({
      key: `attribute-${a.name}`,
      label: `${spec?.label ?? a.name}: ${sign}${a.value}${spec?.unit ? ` ${spec.unit}` : ''}`,
      remove: (x) => ({ ...x, attributes: x.attributes.filter((o) => o.name !== a.name) }),
    })
  })
  if (f.max_landed_cost)
    chips.push({
      key: 'budget',
      label: `Up to ${money(f.max_landed_cost * 100)} delivered`,
      remove: (x) => ({ ...x, max_landed_cost: null }),
    })
  if (f.quantity > 1)
    chips.push({ key: 'quantity', label: `${f.quantity} units`, remove: (x) => ({ ...x, quantity: 1 }) })
  if (f.deliver_to)
    chips.push({ key: 'pin', label: `To ${f.deliver_to}`, remove: (x) => ({ ...x, deliver_to: null }) })
  if (f.sellers.length)
    chips.push({
      key: 'sellers',
      label: f.sellers.length === 1 ? 'One seller' : `${f.sellers.length} sellers`,
      remove: (x) => ({ ...x, sellers: [] }),
    })
  if (f.deliver_by)
    chips.push({ key: 'date', label: `By ${day(f.deliver_by)}`, remove: (x) => ({ ...x, deliver_by: null }) })
  return chips
}

/** Filters travel in the address, so a search can be reloaded or shared. */
export const toQuery = (f: Filters, text = '') =>
  new URLSearchParams({ f: JSON.stringify(f), ...(text ? { q: text } : {}) }).toString()

export function fromQuery(params: URLSearchParams): Filters {
  try {
    return { ...EMPTY, ...JSON.parse(params.get('f') ?? '{}') }
  } catch {
    return EMPTY
  }
}

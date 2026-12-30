import { expect, it } from 'vitest'
import type { Category } from '../../types'
import { chipsFor, EMPTY, fromQuery, toQuery } from './filters'

const mixer: Category = {
  id: '1',
  slug: 'mixer_grinder',
  name: 'Mixer grinder',
  parent_slug: 'kitchen',
  attribute_schema: { power_w: { label: 'Power', type: 'number', unit: 'W' } },
}
const filters = {
  ...EMPTY,
  category: 'mixer_grinder',
  attributes: [{ name: 'power_w', op: '=' as const, value: 750 }],
  max_landed_cost: 4000,
  deliver_to: '411038',
}

it('shows every filter as a removable chip', () => {
  const chips = chipsFor(filters, [mixer])
  expect(chips.map((c) => c.label)).toEqual([
    'Mixer grinder',
    'Power: 750 W',
    'Up to ₹4,000 delivered',
    'To 411038',
  ])
  expect(chips[1].remove(filters).attributes).toEqual([])
  expect(chips[0].remove(filters)).toMatchObject({ category: null, attributes: [], max_landed_cost: 4000 })
})

it('keeps filters in the address and survives a broken one', () => {
  expect(fromQuery(new URLSearchParams(toQuery(filters, 'mixer')))).toEqual(filters)
  expect(fromQuery(new URLSearchParams('f={broken'))).toEqual(EMPTY)
})

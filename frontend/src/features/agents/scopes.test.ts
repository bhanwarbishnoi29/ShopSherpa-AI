import { expect, it } from 'vitest'
import { consentText } from './scopes'

const rights = {
  scopes: ['catalogue.read' as const],
  category_slugs: ['kitchen'],
  per_order_limit_paise: 400_000,
  monthly_limit_paise: 1_000_000,
}

it('says in plain words what the agent may do', () => {
  expect(consentText('Mitra', rights)).toMatch(
    /^Mitra may look at offers in: Kitchen\. It cannot ask me to buy/,
  )
  const text = consentText('Mitra', { ...rights, scopes: ['catalogue.read', 'order.request'] })
  expect(text).toContain('up to ₹4,000 at a time and ₹10,000 a month')
  expect(text).toContain('Nothing is bought before I say yes')
})

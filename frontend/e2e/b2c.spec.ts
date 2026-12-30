import { expect, test } from '@playwright/test'
import { approveAndPay, choose, searchFor, signIn } from './helpers'

test('workflow B: plain words, reasons, compare, approve, pay, deliver, return', async ({ browser }) => {
  const buyer = await signIn(browser, 'consumer')
  await buyer.getByLabel('What do you want to buy?').fill('750W mixer grinder under ₹4,000 to 411038')
  await buyer.getByRole('button', { name: 'Find offers' }).click()
  await expect(buyer.getByText('Power: 750 W')).toBeVisible()
  await expect(buyer.getByRole('heading', { name: /matching offers/ })).toBeVisible()
  await expect(buyer.getByText('For it').first()).toBeVisible()
  await expect(buyer.getByText('Against it').first()).toBeVisible()

  await buyer.getByLabel('Compare').nth(0).check()
  await buyer.getByLabel('Compare').nth(1).check()
  await buyer.getByRole('button', { name: 'Compare side by side' }).click()
  await expect(buyer.getByRole('rowheader', { name: 'Full cost' })).toBeVisible()
  await buyer.getByRole('dialog').getByRole('button', { name: 'Close' }).click()

  // Removing a chip really widens the search.
  await buyer.getByRole('button', { name: 'Remove filter Power: 750 W' }).click()
  await expect(buyer.getByText('Sahyadri Compact 500 Mixer Grinder').first()).toBeVisible()

  await choose(buyer, { category: 'mixer_grinder', keywords: ['Vayu'] }, 'Sahyadri Home Store')
  await buyer.getByRole('button', { name: /^Approve and pay/ }).click()
  await buyer.getByRole('button', { name: 'Let the bank decline it' }).click()
  await expect(buyer.getByText('Nothing was charged')).toBeVisible()
  await buyer.getByRole('link', { name: 'Try again' }).click()
  await expect(buyer.getByText('The payment did not work')).toBeVisible()
  const orderNo = await approveAndPay(buyer)

  const seller = await signIn(browser, 'merchant')
  await expect(seller.getByRole('link', { name: /order(s)? to accept/ })).toBeVisible()
  await seller.getByRole('link', { name: 'Orders', exact: true }).click()
  const row = seller.getByRole('row').filter({ hasText: orderNo })
  await row.getByRole('button', { name: 'Accept' }).click()
  await row.getByRole('button', { name: 'Mark packed' }).click()
  await row.getByRole('button', { name: 'Hand to courier' }).click()
  await seller.getByLabel('Courier').fill('BlueDart')
  await seller.getByLabel('Tracking number').fill(`E2E-${Date.now()}`)
  await seller.getByRole('button', { name: 'Mark as sent' }).click()
  await row.getByRole('button', { name: 'Mark delivered' }).click()
  await expect(row.getByText('Delivered', { exact: true })).toBeVisible()

  await buyer.reload() // the session survives a reload
  await buyer.getByRole('button', { name: 'Request a return' }).click()
  await buyer.getByLabel('Reason').selectOption('not_as_described')
  await buyer.getByLabel('What is wrong?').fill('It is much louder than described')
  await buyer.getByRole('dialog').getByRole('button', { name: 'Request return' }).click()
  await seller.getByRole('link', { name: 'Returns' }).click()
  await seller.getByRole('row').filter({ hasText: orderNo }).getByRole('button', { name: 'Approve' }).click()
  await expect(buyer.getByText(/Return completed/)).toBeVisible({ timeout: 20_000 })
})

test('a changed price needs a new approval', async ({ browser }) => {
  const buyer = await signIn(browser, 'consumer2')
  await choose(buyer, { category: 'electric_kettle', keywords: ['QuickBoil'] }, 'Deccan Appliances')

  const seller = await signIn(browser, 'merchant2')
  await seller.getByRole('link', { name: 'Offers and stock' }).click()
  const row = seller.getByRole('row').filter({ hasText: 'NIL-QB15' })
  const old = Number((await row.getByText(/^₹/).first().innerText()).replace(/[₹,]/g, ''))
  await row.getByRole('button', { name: 'Edit' }).click()
  await seller.getByLabel('Price for one unit (₹)').fill(String(old + 10))
  await seller.getByRole('button', { name: 'Save offer' }).click()
  await expect(seller.getByText('Offer saved')).toBeVisible()

  await expect(buyer.getByText('The seller changed this offer after the quote')).toBeVisible({
    timeout: 20_000,
  })
  await expect(buyer.getByRole('button', { name: /^Approve and pay/ })).toHaveCount(0)
  await buyer.getByRole('button', { name: 'Show me the new total' }).click()
  await expect(buyer.getByText('Different from your earlier quote')).toBeVisible()
  await approveAndPay(buyer)
})

test('cart with two sellers, "not now", and a search without results', async ({ browser }) => {
  const buyer = await signIn(browser, 'consumer2')
  await buyer.goto(searchFor({ category: 'backpack', deliver_to: '411038' }))
  for (const seller of ['Sahyadri Home Store', 'Deccan Appliances'])
    await buyer
      .getByRole('listitem')
      .filter({ hasText: `Navy, sold by ${seller}` })
      .getByRole('button', { name: 'Add to cart' })
      .click()
  await expect(buyer.getByText('Added to the cart').first()).toBeVisible()
  await buyer.getByRole('link', { name: 'Cart' }).click()
  await expect(buyer.getByRole('heading', { name: 'Deccan Appliances' })).toBeVisible()
  await buyer.getByRole('button', { name: 'Check price and stock with 2 sellers' }).click()
  await expect(buyer.getByRole('link', { name: 'Decide' })).toHaveCount(2)
  for (let i = 0; i < 2; i++) {
    await buyer.goto('/quotes')
    await buyer.getByRole('link', { name: 'Decide' }).first().click()
    await buyer.getByRole('button', { name: 'Not now' }).click()
    await expect(buyer.getByRole('heading', { name: 'What do you want to buy?' })).toBeVisible()
  }
  await buyer.goto(searchFor({ category: 'mixer_grinder', max_landed_cost: 100, deliver_to: '411038' }))
  await expect(buyer.getByText(/Without the price limit there are/)).toBeVisible()
})

test('a role cannot open the screens of another role', async ({ browser }) => {
  const buyer = await signIn(browser, 'consumer')
  for (const path of ['/merchant', '/operations/audit', '/business/rfqs']) {
    await buyer.goto(path)
    await expect(buyer.getByRole('heading', { name: 'What do you want to buy?' })).toBeVisible()
  }
})

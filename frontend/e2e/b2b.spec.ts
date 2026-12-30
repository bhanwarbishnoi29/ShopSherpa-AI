import { expect, test } from '@playwright/test'
import { signIn } from './helpers'

test('workflow D: the example of the PRD from comparison to payment check', async ({ browser }) => {
  const requester = await signIn(browser, 'requester')
  await requester.getByRole('link', { name: '500 LED battens for three warehouses' }).click()
  const table = requester.getByRole('region', { name: 'Quotation comparison' })
  await expect(table.getByRole('row', { name: /Landed cost/ })).toContainText(
    /₹1,12,000.*₹1,06,500.*₹1,08,500/s,
  )
  await expect(table.getByRole('row', { name: /^Points/ })).toContainText(/96\.5.*92\.4.*83\.6/s)
  await expect(table.getByRole('row', { name: /Conditions/ })).toContainText('14 days, required 12')
  await expect(
    requester.getByText('Nova Lumen costs ₹5,500 less than Prakash Lighting and arrives 2 days later.'),
  ).toBeVisible()
  await requester.getByLabel('Supplier', { exact: true }).selectOption({ label: 'Nova Lumen, ₹1,06,500' })
  await requester.getByLabel('Reason').fill('9 days is enough. Saves ₹5,500.')
  await requester.getByRole('button', { name: 'Recommend Nova Lumen' }).click()
  await expect(requester.getByRole('heading', { name: 'Waiting for approval' })).toBeVisible()
  await expect(requester.getByRole('button', { name: 'Create purchase order' })).toHaveCount(0)

  const approver = await signIn(browser, 'approver')
  await approver.getByRole('link', { name: '500 LED battens for three warehouses' }).click()
  await expect(approver.getByText('₹1,25,670 of ₹3,00,000 left for lighting')).toBeVisible()
  await approver.getByRole('button', { name: 'Ask a question' }).click()
  await approver.getByRole('textbox', { name: 'Question' }).fill('Is the warranty two years?')
  await approver.getByRole('button', { name: 'Send question' }).click()
  await requester.reload()
  await requester.getByLabel('Your answer').fill('Yes, 24 months like the others')
  await requester.getByRole('button', { name: 'Answer' }).click()
  await approver.reload()
  await expect(approver.getByText('Answer: Yes, 24 months like the others')).toBeVisible()
  await approver.getByRole('button', { name: 'Approve ₹1,25,670' }).click()
  await expect(approver.getByText('Approved by Shalini Nair')).toBeVisible()

  await requester.reload()
  await requester.getByRole('button', { name: 'Create purchase order' }).click()
  await expect(requester.getByRole('heading', { name: /^Purchase order PO-/ })).toBeVisible()
  await requester.getByLabel('Accepted pieces').fill('496')
  await requester.getByLabel('Rejected pieces').fill('4')
  await requester.getByRole('button', { name: 'Save goods receipt' }).click()

  const supplier = await signIn(browser, 'supplier3')
  await supplier.getByRole('link', { name: 'Purchase orders' }).click()
  await supplier.getByRole('button', { name: 'Send invoice' }).first().click()
  await supplier.getByLabel('Invoice number').fill(`NL-${Date.now()}`)
  await supplier.getByRole('dialog').getByRole('button', { name: 'Send invoice' }).click()
  await expect(supplier.getByText('Invoice sent')).toBeVisible()
  await requester.reload()
  await expect(requester.getByText('Difference of 4 pieces, ₹820', { exact: true })).toBeVisible()
})

test('new request from one sentence, a question, and sealed prices', async ({ browser }) => {
  const requester = await signIn(browser, 'requester')
  await requester.getByRole('link', { name: 'New request for quotation' }).click()
  await requester.getByLabel('What does your company need?').fill('60 LED battens 20W for our shops')
  await requester.getByRole('button', { name: 'Fill in the form' }).click()
  await expect(requester.getByLabel('Quantity')).toHaveValue('60')
  const title = `60 battens ${Date.now()}`
  await requester.getByLabel('Title').fill(title)
  await requester.getByLabel('Facts, one on each line').fill('20 W\n4 ft\n6500 K')
  await requester.getByLabel('Place').fill('Shop Pune')
  await requester.getByLabel('PIN code').fill('411001')
  await requester.getByLabel(/^Prakash Lighting/).check()
  await expect(requester.getByText('Invite at least 2 suppliers')).toBeVisible()
  await requester.getByLabel(/^Ujjwal Electricals/).check()
  await requester.getByRole('button', { name: 'Send to 2 suppliers' }).click()
  await expect(requester.getByText(/^Quotations open at/)).toBeVisible()

  const supplier = await signIn(browser, 'supplier1')
  await supplier.getByRole('link', { name: title }).click()
  await supplier.getByLabel(/^Ask the buyer/).fill('With or without clips?')
  await supplier.getByRole('button', { name: 'Ask' }).click()
  await supplier.getByLabel('Price per piece before GST (₹)').fill('223')
  await supplier.getByLabel('Delivery (days after the order)').fill('5')
  await supplier.getByRole('button', { name: 'Send sealed quotation' }).click()
  await expect(supplier.getByRole('heading', { name: 'Quotation history' })).toBeVisible()

  await requester.reload()
  await expect(requester.getByText(/1 of 2 suppliers answered/)).toBeVisible()
  await expect(requester.getByText(/₹13,380/)).toHaveCount(0) // 60 x 223 stays secret
  await requester.getByLabel('Your answer to all suppliers').fill('With clips, please')
  await requester.getByRole('button', { name: 'Answer' }).click()
  const other = await signIn(browser, 'supplier2')
  await other.getByRole('link', { name: title }).click()
  await expect(other.getByText('With clips, please')).toBeVisible()
  await expect(other.getByText('Prakash')).toHaveCount(0)
})

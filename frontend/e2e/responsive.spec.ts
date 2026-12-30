import { mkdirSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { choose, searchFor, signIn } from './helpers'

const SIZES = [
  [390, 844],
  [768, 1024],
  [1440, 900],
]
const PAGES: Record<string, string[]> = {
  consumer: [
    '/',
    searchFor({ category: 'mixer_grinder', deliver_to: '411038' }),
    'APPROVAL',
    '/cart',
    '/orders',
    '/agents',
    '/connect?client_id=mitra-demo',
    '/account',
    '/notifications',
    'PRODUCT',
  ],
  merchant: [
    '/merchant',
    '/merchant/orders',
    '/merchant/returns',
    '/merchant/products',
    '/merchant/offers',
    '/merchant/feeds',
    '/merchant/profile',
    '/team',
  ],
  requester: [
    '/business',
    '/business/rfqs',
    '/business/rfqs/new',
    'RFQ',
    '/business/orders',
    '/business/reports',
  ],
  supplier3: ['/supplier', '/supplier/orders'],
  operator: [
    '/operations',
    '/operations/merchants',
    '/operations/joins',
    '/operations/agents',
    '/operations/cases',
    '/operations/audit',
  ],
}
const SHOTS = process.env.SHOTS // a folder: also save a picture of every screen

for (const [who, paths] of Object.entries(PAGES)) {
  test(`no screen of ${who} is wider than the window at 390, 768 and 1440 px`, async ({ browser }) => {
    test.setTimeout(180_000)
    const page = await signIn(browser, who)
    const problems: string[] = []
    page.on('console', (m) => m.type() === 'error' && problems.push(`console: ${m.text()}`))
    page.on('pageerror', (e) => problems.push(`error: ${e.message}`))
    for (const [i, path] of paths.entries()) {
      if (path === 'APPROVAL') await choose(page, { category: 'mixer_grinder' }, 'Sahyadri Home Store')
      else if (path === 'PRODUCT') {
        await page.goto(paths[1])
        await page.getByRole('heading', { level: 3 }).getByRole('link').first().click()
        await expect(page.getByRole('heading', { name: /Facts/ })).toBeVisible()
      } else if (path === 'RFQ') {
        await page.goto('/business/rfqs')
        await page.getByRole('link', { name: '500 LED battens for three warehouses' }).click()
        await expect(page.getByRole('region', { name: 'Quotation comparison' })).toBeVisible()
      } else await page.goto(path)
      for (const [width, height] of SIZES) {
        await page.setViewportSize({ width, height })
        await page.waitForTimeout(400)
        const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        if (extra > 0) problems.push(`${path} at ${width} px is ${extra} px too wide`)
        if (SHOTS) {
          mkdirSync(SHOTS, { recursive: true })
          await page.screenshot({ path: `${SHOTS}/${who}-${i}-${width}.png`, fullPage: true })
        }
      }
    }
    expect(problems).toEqual([])
  })
}

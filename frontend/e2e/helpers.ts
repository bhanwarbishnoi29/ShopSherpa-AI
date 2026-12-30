import { type Browser, expect, type Page } from '@playwright/test'

export async function signIn(browser: Browser, name: string): Promise<Page> {
  const page = await (await browser.newContext({ locale: 'en-IN', timezoneId: 'Asia/Kolkata' })).newPage()
  await page.goto('/login')
  await page.getByLabel('E-mail').fill(`${name}@shopsherpa.demo`)
  await page.getByLabel('Password').fill('ShopSherpa@123')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Sign out' }).waitFor()
  return page
}

export const searchFor = (filters: object) => `/search?f=${encodeURIComponent(JSON.stringify(filters))}`

/** Choose the first offer of a search and stop on the approval page. */
export async function choose(page: Page, filters: object, seller: string) {
  await page.goto(searchFor({ deliver_to: '411038', ...filters }))
  await page
    .getByRole('listitem')
    .filter({ hasText: `sold by ${seller}` })
    .getByRole('button', { name: 'Choose' })
    .first()
    .click()
  await expect(page.getByRole('timer')).toBeVisible()
}

/** Approve, then let the pretend payment partner answer. Returns the order number. */
export async function approveAndPay(page: Page): Promise<string> {
  await page.getByRole('button', { name: /^Approve and pay/ }).click()
  await page.getByRole('button', { name: /^Pay ₹/ }).click()
  const title = page.getByRole('heading', { name: /^Order ORD-/ })
  await expect(title).toBeVisible()
  return (await title.innerText()).replace('Order ', '')
}

import { type ChildProcess, spawn } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'
import { approveAndPay, signIn } from './helpers'

const PYTHON = process.env.PYTHON ?? '.venv/bin/python'
const HOME = mkdtempSync(join(tmpdir(), 'mitra-')) // Mitra keeps its connection here between two starts

/** Starts the real agent program. It only knows the public addresses, like an agent of another company. */
function mitra(story: string) {
  let output = ''
  const program: ChildProcess = spawn(PYTHON, ['-u', 'scripts/mitra_agent.py', story, '--wait', '90'], {
    cwd: '../backend',
    env: { ...process.env, HOME, BROWSER: 'true' }, // "true" is a program that does nothing: the test opens the page
  })
  program.stdout!.on('data', (d) => (output += d))
  program.stderr!.on('data', (d) => (output += d))
  return {
    says: (text: string | RegExp) => expect.poll(() => output, { timeout: 40_000 }).toMatch(text),
    output: () => output,
    stop: () => program.kill(),
    press: () => program.stdin!.write('\n'),
  }
}

test('workflow C: connect, search, ask, approve, pay, and stop', async ({ browser }) => {
  const buyer = await signIn(browser, 'consumer')
  const agent = mitra('good')
  await agent.says(/http\S+\/connect\?\S+/)
  await buyer.goto(agent.output().match(/http\S+\/connect\?\S+/)![0])
  await buyer.getByLabel(/Prepare quotes/).check()
  await buyer.getByLabel(/Ask you to approve/).check()
  await buyer.getByLabel(/See the status/).check()
  await buyer.getByLabel('Kitchen').check()
  await expect(buyer.getByTestId('consent')).toContainText('up to ₹4,000 at a time and ₹10,000 a month')
  await buyer.getByRole('button', { name: 'Send me a code' }).click()
  const code = (await buyer.getByTestId('sms').innerText()).slice(0, 6)
  await buyer.getByLabel('One-time code').fill(code)
  await buyer.getByLabel('I am 18 or older').check()
  await buyer.getByRole('button', { name: 'Yes, connect Mitra' }).click()
  await expect(buyer.getByText('Mitra has your answer')).toBeVisible()

  await agent.says('approval_required')
  await buyer.goto('/notifications')
  await buyer
    .getByRole('link', { name: /Mitra asks for your approval/ })
    .first()
    .click()
  await expect(buyer.getByText('prepared by your agent Mitra')).toBeVisible()
  await expect(buyer.getByText(/of ₹10,000 with this purchase/)).toBeVisible()
  await approveAndPay(buyer)
  await expect(buyer.getByText(/prepared by your AI agent and approved by you/)).toBeVisible()
  await agent.says(/get_order_status: ORD-\S+ is ordered/)

  const greedy = mitra('greedy')
  await greedy.says(/refused \(403\).*ORDER_LIMIT/)
  const late = mitra('late')
  await late.says('press Stop')
  await buyer.goto('/agents')
  await buyer.getByRole('link', { name: 'See activity' }).first().click()
  await expect(buyer.getByRole('row').filter({ hasText: 'Refused' }).first()).toContainText('above the limit')
  await buyer.goto('/agents')
  await buyer.getByRole('button', { name: 'Stop Mitra' }).click()
  await expect(buyer.getByText(/Mitra was stopped at/)).toBeVisible()
  late.press()
  await late.says(/refused \(401\).*PROFILE_INACTIVE/)
})

test('the operator sees agent activity and pauses an agent with a note', async ({ browser }) => {
  const operator = await signIn(browser, 'operator')
  await operator.getByRole('link', { name: 'Agents', exact: true }).click()
  await expect(operator.getByRole('region', { name: 'Agent activity' })).toContainText('Mitra')
  const row = operator
    .getByRole('region', { name: 'Agents' })
    .getByRole('row')
    .filter({ hasText: 'QuickBuy Bot' })
  await row.getByRole('button', { name: 'Approve' }).click()
  await row.getByRole('button', { name: 'Pause' }).click()
  await operator.getByLabel('Note for the buyers').fill('Too many refused calls')
  await operator.getByRole('button', { name: 'Pause agent' }).click()
  await expect(row).toContainText('Too many refused calls')
})

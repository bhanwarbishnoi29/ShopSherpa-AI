import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import { accountApi } from '../../api/auth'
import { checkoutApi } from '../../api/checkout'
import type { Payment, Quote } from '../../types'
import { ApprovalPage } from './ApprovalPage'

const quote = {
  id: 'q1',
  quote_no: 'Q-7784',
  status: 'open',
  merchant_name: 'Sahyadri Home Store',
  deliver_to: '411038',
  promised_date: '2026-12-17',
  goods_paise: 359_900,
  discount_paise: 0,
  delivery_paise: 0,
  gst_added_paise: 0,
  gst_included_paise: 0,
  total_paise: 359_900,
  returns: '7 day returns if unused.',
  stock_age_hours: 0.2,
  expires_at: new Date(Date.now() + 600_000).toISOString(),
  lines: [
    {
      offer_id: 'o1',
      title: 'Vayu 750 W Mixer Grinder',
      quantity: 1,
      unit_price_paise: 359_900,
      line_total_paise: 359_900,
    },
  ],
  changes: [],
  previous_total_paise: null,
  agent: null,
} as unknown as Quote

function show(changes: Partial<Quote> = {}) {
  vi.spyOn(checkoutApi, 'quote').mockResolvedValue({ ...quote, ...changes })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/approve/q1']}>
        <Routes>
          <Route path="/approve/:id" element={<ApprovalPage />} />
          <Route path="/pay/:id" element={<p>Payment page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(checkoutApi, 'changes').mockResolvedValue([])
  vi.spyOn(accountApi, 'addresses').mockResolvedValue([
    { id: 'a1', label: 'Home', text: 'Kothrud, Pune', pincode: '411038' },
    { id: 'a2', label: 'Office', text: 'Mumbai', pincode: '400001' },
  ])
})

it('sends exactly the total that the buyer saw, then opens the payment page', async () => {
  const approve = vi.spyOn(checkoutApi, 'approve').mockResolvedValue({ redirect_url: '/pay/p1' } as Payment)
  show()
  await userEvent.click(await screen.findByRole('button', { name: 'Approve and pay ₹3,599' }))
  expect(await screen.findByText('Payment page')).toBeInTheDocument()
  expect(approve.mock.calls[0].slice(0, 2)).toEqual([
    'q1',
    { approved_total_paise: 359_900, address_id: 'a1', payment_method: 'upi' },
  ])
  expect(screen.queryByText(/Mumbai/)).toBeNull() // an address with another PIN code is not offered
})

it('hides the approve button when the price has changed', async () => {
  vi.spyOn(checkoutApi, 'changes').mockResolvedValue([
    { field: 'unit_price', label: 'Price', old: '₹3,499', new: '₹3,599' },
  ])
  show()
  expect(await screen.findByText(/was ₹3,499, now/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Approve/ })).toBeNull()
  expect(screen.getByRole('button', { name: 'Show me the new total' })).toBeInTheDocument()
})

it('offers to stop the agent that prepared the purchase', async () => {
  show({
    agent: {
      profile_id: 'p',
      name: 'Mitra',
      note: 'Best offer',
      used_paise: 574_900,
      monthly_limit_paise: 1_000_000,
    },
  })
  expect(await screen.findByRole('button', { name: 'Stop this agent' })).toBeInTheDocument()
  expect(screen.getByText('₹5,749 of ₹10,000 with this purchase')).toBeInTheDocument()
})

it('says so when the request was already answered', async () => {
  show({ status: 'rejected' })
  expect(await screen.findByText('This request was already answered')).toBeInTheDocument()
})

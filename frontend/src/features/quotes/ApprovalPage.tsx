import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { agentsApi } from '../../api/agents'
import { accountApi } from '../../api/auth'
import { checkoutApi } from '../../api/checkout'
import { problemOf } from '../../api/client'
import { CostTable } from '../../components/LandedCost'
import { ago } from '../../components/StatusBadge'
import { Button, Failure, LinkButton, Loading, Notice, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Change, Quote } from '../../types'
import { dateTime, day, money } from '../../utils/format'
import { newKey } from '../../utils/id'
import { AddressForm } from '../account/AddressForm'
import { clock, useCountdown } from './useCountdown'

/** The calmest page of all, because it asks for money. One narrow column, one purchase, one decision. */
export function ApprovalPage() {
  const { id = '' } = useParams()
  const quote = useQuery({
    queryKey: ['quote', id],
    queryFn: () => checkoutApi.quote(id),
    refetchInterval: 10_000,
  })
  return (
    <div className="mx-auto max-w-xl">
      {quote.isPending ? (
        <Loading label="Confirming price and stock with the seller" />
      ) : quote.isError ? (
        <Failure error={quote.error} retry={() => quote.refetch()} />
      ) : (
        <Approval key={quote.data.id} quote={quote.data} reload={quote.refetch} />
      )}
    </div>
  )
}

function Approval({ quote, reload }: { quote: Quote; reload: () => unknown }) {
  const live = quote.status === 'open' || quote.status === 'approved'
  const changes = useQuery({
    queryKey: ['quote-changes', quote.id],
    queryFn: () => checkoutApi.changes(quote.id),
    enabled: live,
    refetchInterval: 10_000,
  })
  const seconds = useCountdown(quote.expires_at)
  const over = live && seconds === 0
  useEffect(() => {
    if (over) reload()
  }, [over, reload]) // the server ends the quote
  return (
    <div className="space-y-5">
      <header>
        <h1>{live ? 'Approve this purchase' : 'Purchase request'}</h1>
        <p className="text-muted">
          {quote.quote_no}
          {quote.agent && `, prepared by your agent ${quote.agent.name}`}
        </p>
      </header>
      {live && !!changes.data?.length && <ChangedPrice quote={quote} changes={changes.data} />}
      {live && !changes.data?.length && quote.previous_total_paise != null && quote.changes.length > 0 && (
        <Notice tone="warn" title="Different from your earlier quote">
          <ChangeList changes={quote.changes} />
          {quote.previous_at && <p className="mt-1">Your old approval is not valid any more.</p>}
        </Notice>
      )}
      <Purchase quote={quote} />
      {live && !changes.data?.length && <Decision quote={quote} seconds={seconds} />}
      {!live && <Finished quote={quote} />}
    </div>
  )
}

function Purchase({ quote }: { quote: Quote }) {
  const rows: [string, number][] = [
    ...quote.lines.map((l): [string, number] => [`${l.quantity} × ${l.title}`, l.line_total_paise]),
    ...(quote.discount_paise
      ? [[`Discount ${quote.coupon_code}`, -quote.discount_paise] as [string, number]]
      : []),
    ['Delivery', quote.delivery_paise],
    ...(quote.gst_added_paise ? [['GST added', quote.gst_added_paise] as [string, number]] : []),
  ]
  return (
    <section className="rounded border border-line bg-white p-5">
      <CostTable rows={rows} total={quote.total_paise} />
      {quote.gst_included_paise > 0 && (
        <p className="amount text-sm text-muted">Includes {money(quote.gst_included_paise)} GST</p>
      )}
      <dl className="mt-5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-1.5">
        <dt className="text-muted">Seller</dt>
        <dd>
          {quote.merchant_name}
          {quote.merchant_city && `, ${quote.merchant_city}`}
        </dd>
        <dt className="text-muted">Arrives</dt>
        <dd>
          {day(quote.promised_date)} at PIN code {quote.deliver_to}
        </dd>
        <dt className="text-muted">Stock</dt>
        <dd>Held for you. The seller updated it {ago(quote.stock_age_hours)}</dd>
        <dt className="text-muted">Returns</dt>
        <dd>{quote.returns}</dd>
        {quote.agent && (
          <>
            <dt className="text-muted">{quote.agent.name} says</dt>
            <dd>“{quote.agent.note}”</dd>
            <dt className="text-muted">Its month</dt>
            <dd className="amount">
              {money(quote.agent.used_paise)} of {money(quote.agent.monthly_limit_paise)} with this purchase
            </dd>
          </>
        )}
      </dl>
    </section>
  )
}

function Decision({ quote, seconds }: { quote: Quote; seconds: number }) {
  const navigate = useNavigate()
  const addresses = useQuery({ queryKey: ['addresses'], queryFn: accountApi.addresses })
  const fitting = addresses.data?.filter((a) => a.pincode === quote.deliver_to) ?? []
  const [chosen, setChosen] = useState('')
  const [method, setMethod] = useState<'upi' | 'card' | 'netbanking'>('upi')
  const key = useRef(newKey()) // a double click must not start two payments
  const address = fitting.find((a) => a.id === chosen) ?? fitting[0]
  const approve = useAction(
    () =>
      checkoutApi.approve(
        quote.id,
        { approved_total_paise: quote.total_paise, address_id: address.id, payment_method: method },
        key.current,
      ),
    { quiet: true, onSuccess: (p) => navigate(p.redirect_url) },
  )
  const notNow = useAction(() => checkoutApi.decline(quote.id), {
    success: quote.agent ? `${quote.agent.name} was told "declined"` : 'Not bought. The stock is free again',
    onSuccess: () => navigate('/'),
  })
  const stop = useAction(() => agentsApi.revoke(quote.agent!.profile_id), {
    success: (r) => `${quote.agent!.name} was stopped. ${r.cancelled_requests} open request was cancelled`,
    onSuccess: () => navigate('/agents'),
  })
  const problem = approve.error ? problemOf(approve.error) : null
  return (
    <section className="space-y-4">
      {quote.payment_failed && (
        <Notice tone="bad" title="The payment did not work">
          {quote.payment_failed}. Nothing was charged. The price and stock are still held, so you can try
          again.
        </Notice>
      )}
      {problem && (
        <Notice
          tone="bad"
          title={problem.code === 'OUT_OF_STOCK' ? 'The last piece was sold' : problem.message}
        >
          You have not paid anything.
        </Notice>
      )}
      {addresses.data && !fitting.length ? (
        <div className="rounded border border-line bg-white p-5">
          <h2 className="mb-3">Where should it go?</h2>
          <AddressForm pin={quote.deliver_to} onSaved={(a) => setChosen(a.id)} />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Select label="Deliver to" value={address?.id ?? ''} onChange={(e) => setChosen(e.target.value)}>
            {fitting.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}: {a.text}
              </option>
            ))}
          </Select>
          <Select
            label="Pay with"
            value={method}
            onChange={(e) => setMethod(e.target.value as typeof method)}
          >
            <option value="upi">UPI</option>
            <option value="card">Card</option>
            <option value="netbanking">Net banking</option>
          </Select>
        </div>
      )}
      <p>
        Price and stock are held for{' '}
        <b className="amount font-display text-xl" role="timer">
          {clock(seconds)}
        </b>
      </p>
      <Button
        className="w-full text-lg"
        disabled={!address || notNow.isPending}
        busy={approve.isPending}
        onClick={() => approve.mutate()}
      >
        Approve and pay {money(quote.total_paise)}
      </Button>
      <div className="flex flex-wrap justify-between gap-3">
        <Button look="secondary" busy={notNow.isPending} onClick={() => notNow.mutate()}>
          Not now
        </Button>
        {quote.agent && (
          <Button look="danger" busy={stop.isPending} onClick={() => stop.mutate()}>
            Stop this agent
          </Button>
        )}
      </div>
      <p className="text-sm text-muted">
        Your approval counts only for this seller, these items and exactly this amount. If anything changes,
        you are asked again.
      </p>
    </section>
  )
}

const ChangeList = ({ changes }: { changes: Change[] }) => (
  <ul>
    {changes.map((c) => (
      <li key={c.field + c.label} className="amount">
        {c.label}: was {c.old}, now <b>{c.new}</b>
      </li>
    ))}
  </ul>
)

function ChangedPrice({ quote, changes }: { quote: Quote; changes: Change[] }) {
  const navigate = useNavigate()
  const refresh = useAction(() => checkoutApi.refresh(quote.id), {
    onSuccess: (q) => navigate(`/approve/${q.id}`, { replace: true }),
  })
  return (
    <Notice tone="warn" title="The seller changed this offer after the quote">
      <ChangeList changes={changes} />
      <Button className="mt-3" busy={refresh.isPending} onClick={() => refresh.mutate()}>
        Show me the new total
      </Button>
      {refresh.isError && problemOf(refresh.error).code === 'OUT_OF_STOCK' && (
        <p className="mt-2">The last piece was sold. You have not paid anything.</p>
      )}
    </Notice>
  )
}

function Finished({ quote }: { quote: Quote }) {
  const navigate = useNavigate()
  const refresh = useAction(() => checkoutApi.refresh(quote.id), {
    onSuccess: (q) => navigate(`/approve/${q.id}`, { replace: true }),
  })
  const similar = (
    <LinkButton look="secondary" to={`/products/${quote.product_id}`}>
      See similar offers
    </LinkButton>
  )
  if (quote.status === 'ordered')
    return (
      <Notice tone="good" title={`Paid. Arrives ${day(quote.promised_date)}`}>
        <LinkButton className="mt-3" to={`/orders/${quote.order_id}`}>
          See the order
        </LinkButton>
      </Notice>
    )
  if (quote.status === 'payment_pending')
    return (
      <Notice tone="warn" title="We are checking your payment">
        <LinkButton className="mt-3" to={`/pay/${quote.payment_id}`}>
          Go to the payment page
        </LinkButton>
      </Notice>
    )
  if (quote.status === 'expired')
    return (
      <Notice tone="warn" title={`This quote ended at ${dateTime(quote.expires_at)}`}>
        <p>You have not paid anything. A new quote uses the price and stock of now.</p>
        <div className="mt-3 flex flex-wrap gap-3">
          <Button busy={refresh.isPending} onClick={() => refresh.mutate()}>
            Get a new quote
          </Button>
          {similar}
        </div>
      </Notice>
    )
  return (
    <Notice title="This request was already answered">
      <p>
        {quote.status === 'replaced'
          ? 'A newer quote has taken its place.'
          : 'Nothing was bought or charged.'}
      </p>
      <div className="mt-3">{similar}</div>
    </Notice>
  )
}

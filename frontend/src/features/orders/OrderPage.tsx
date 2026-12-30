import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router'
import { checkoutApi } from '../../api/checkout'
import { CostTable } from '../../components/LandedCost'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { Button, Notice, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Order, Return } from '../../types'
import { dateTime, day, money, words } from '../../utils/format'
import { ReturnDialog } from './ReturnDialog'
import { Tracking } from './Tracking'

export function OrderPage() {
  const { id = '' } = useParams()
  const query = useQuery({
    queryKey: ['order', id],
    queryFn: () => checkoutApi.order(id),
    refetchInterval: 10_000,
  })
  return <Query query={query}>{(o) => <OrderView order={o} />}</Query>
}

function OrderView({ order: o }: { order: Order }) {
  const [asking, setAsking] = useState<'cancel' | 'return' | 'help' | null>(null)
  const close = () => setAsking(null)
  const print = useAction(() => checkoutApi.confirmation(o))
  const cancel = useAction((reason: string) => checkoutApi.cancel(o.id, reason), {
    success: 'Order cancelled. Your money is on its way back',
    onSuccess: close,
  })
  const help = useAction(
    (text: string) =>
      checkoutApi.help(o.id, { kind: o.status === 'delivered' ? 'not_received' : 'other', text }),
    { success: (r) => r.message, onSuccess: close },
  )
  const rows: [string, number][] = [
    ...o.lines.map((l): [string, number] => [`${l.quantity} × ${l.title}`, l.line_total_paise]),
    ...(o.discount_paise ? [['Discount', -o.discount_paise] as [string, number]] : []),
    ['Delivery', o.delivery_paise],
    ...(o.gst_added_paise ? [['GST added', o.gst_added_paise] as [string, number]] : []),
  ]
  return (
    <>
      <PageHeader
        title={`Order ${o.order_no}`}
        actions={
          <>
            <StatusBadge status={o.status} />
            <Button look="secondary" busy={print.isPending} onClick={() => print.mutate()}>
              Download confirmation
            </Button>
          </>
        }
      >
        From {o.merchant_name}, placed {dateTime(o.created_at)}
        {o.placed_by_agent && ', prepared by your AI agent and approved by you'}
      </PageHeader>
      <div className="mb-8 grid gap-6 lg:grid-cols-2">
        <Panel>
          <h2 className="mb-1">Delivery</h2>
          <p className="mb-5">
            {o.address ?? 'Address'}, {o.deliver_to}
            {!['delivered', 'cancelled', 'returned'].includes(o.status) && (
              <span className="block font-medium">Arrives {day(o.promised_date)}</span>
            )}
          </p>
          <Tracking order={o} />
        </Panel>
        <Panel>
          <h2 className="mb-2">Payment</h2>
          <CostTable totalLabel="Total" total={o.total_paise} rows={rows} />
          <p className="mt-3">
            Simulated payment: <StatusBadge status={o.payment_status} />
          </p>
          {o.refunds.map((r, i) => (
            <p key={i} className="amount mt-2">
              Refund {money(r.amount_paise)}: <StatusBadge status={r.status} />
              <span className="block text-sm text-muted">{r.reason}</span>
            </p>
          ))}
        </Panel>
      </div>
      {o.returns.length > 0 && (
        <Section title="Returns">
          <div className="space-y-3">
            {o.returns.map((r) => (
              <ReturnNotice key={r.id} r={r} />
            ))}
          </div>
        </Section>
      )}
      <div className="flex flex-wrap items-center gap-3">
        {o.can_cancel && (
          <Button look="danger" onClick={() => setAsking('cancel')}>
            Cancel order
          </Button>
        )}
        {o.status === 'delivered' && (
          <Button look="secondary" onClick={() => setAsking('return')}>
            Request a return
          </Button>
        )}
        <Button look="plain" onClick={() => setAsking('help')}>
          {o.status === 'delivered' ? 'I did not receive it' : 'Get help'}
        </Button>
        {o.return_until && <span className="text-muted">Return period until {day(o.return_until)}</span>}
      </div>
      {asking === 'cancel' && (
        <ReasonDialog
          title="Cancel this order?"
          text={`${money(o.total_paise)} will be refunded. This cannot be undone.`}
          label="Reason"
          confirm="Cancel order"
          minimum={3}
          busy={cancel.isPending}
          onConfirm={cancel.mutate}
          onClose={close}
        />
      )}
      {asking === 'return' && <ReturnDialog order={o} onClose={close} />}
      {asking === 'help' && (
        <ReasonDialog
          title="Ask ShopSherpa for help"
          text="A person reads your message. The answer comes to your messages."
          label="What happened?"
          confirm="Send"
          busy={help.isPending}
          onConfirm={help.mutate}
          onClose={close}
        />
      )}
    </>
  )
}

function ReturnNotice({ r }: { r: Return }) {
  const tone = r.status === 'completed' ? 'good' : r.status === 'rejected' ? 'bad' : 'warn'
  return (
    <Notice tone={tone} title={`Return ${r.status}: ${r.items.join(', ')}`}>
      <p>
        {words(r.reason_code)}. {r.reason}
      </p>
      {r.refund_paise > 0 && (
        <p className="amount">
          Refund {money(r.refund_paise)}
          {r.refund_status && `, ${words(r.refund_status).toLowerCase()}`}
        </p>
      )}
      {r.merchant_note && <p>Seller: {r.merchant_note}</p>}
    </Notice>
  )
}

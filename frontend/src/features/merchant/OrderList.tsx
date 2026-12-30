import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { merchantApi, type OrderFilters } from '../../api/merchant'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Badge, Button, Checkbox, Empty, Input, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Order, ShipRequest } from '../../types'
import { dateTime, day, money } from '../../utils/format'

type Open = { kind: 'ship' | 'cancel'; order: Order } | null

export function OrderList({ title, filters = {} }: { title?: string; filters?: OrderFilters }) {
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<Open>(null)
  const query = useQuery({
    queryKey: ['merchant-orders', filters, page],
    queryFn: () => merchantApi.orders(page, filters),
    refetchInterval: 15_000,
  })
  const cancel = useAction((reason: string) => merchantApi.cancelOrder(open!.order.id, reason), {
    success: (o) => `${o.order_no} cancelled. The buyer gets the money back`,
    onSuccess: () => setOpen(null),
  })
  return (
    <Section title={title}>
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Orders"
                rows={data.items}
                rowKey={(o) => o.id}
                columns={[
                  {
                    header: 'Order',
                    cell: (o) => (
                      <>
                        <b className="whitespace-nowrap">{o.order_no}</b>
                        <p>{o.buyer_name}</p>
                        <p className="text-sm text-muted">
                          {o.address}, {o.deliver_to}
                        </p>
                        {o.placed_by_agent && <Badge tone="info">Prepared by an AI agent</Badge>}
                      </>
                    ),
                  },
                  {
                    header: 'Items',
                    cell: (o) =>
                      o.lines.map((l) => (
                        <p key={l.id}>
                          {l.quantity} × {l.title}
                        </p>
                      )),
                  },
                  {
                    header: 'Total',
                    number: true,
                    cell: (o) => (
                      <>
                        {money(o.total_paise)}
                        <p className="text-sm text-muted">Payment fee {money(o.upi_fee_paise)}</p>
                      </>
                    ),
                  },
                  {
                    header: 'Promised',
                    cell: (o) => <span className="whitespace-nowrap">{day(o.promised_date)}</span>,
                  },
                  {
                    header: 'Status',
                    cell: (o) => (
                      <>
                        <StatusBadge status={o.status} />
                        {o.status === 'ordered' && o.accept_by && (
                          <p className="whitespace-nowrap text-sm text-brick">
                            Accept by {dateTime(o.accept_by)}
                          </p>
                        )}
                        {o.shipments.map((s) => (
                          <p key={s.tracking_no} className="text-sm text-muted">
                            {s.carrier} {s.tracking_no}: {s.status}
                          </p>
                        ))}
                      </>
                    ),
                  },
                  { header: 'Next step', cell: (o) => <NextStep order={o} open={setOpen} /> },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No orders here">New orders appear as soon as a buyer has paid.</Empty>
          )
        }
      </Query>
      {open?.kind === 'ship' && <ShipDialog order={open.order} onClose={() => setOpen(null)} />}
      {open?.kind === 'cancel' && (
        <ReasonDialog
          title={`Cancel ${open.order.order_no}?`}
          text={`The buyer is refunded ${money(open.order.total_paise)}. A cancellation by you lowers your reliability score.`}
          label="Reason for the buyer"
          confirm="Cancel order"
          minimum={3}
          busy={cancel.isPending}
          onConfirm={cancel.mutate}
          onClose={() => setOpen(null)}
        />
      )}
    </Section>
  )
}

const DONE = { accept: 'accepted. Pack it next', pack: 'packed', delivered: 'delivered' }

function NextStep({ order: o, open }: { order: Order; open: (o: Open) => void }) {
  const step = useAction(
    (s: keyof typeof DONE) => merchantApi.step(o.id, s).then((r) => [r.order_no, s] as const),
    {
      success: ([no, s]) => `Order ${no} ${DONE[s]}`,
    },
  )
  const slip = useAction(() => merchantApi.packingSlip(o))
  return (
    <div className="flex flex-col items-start gap-2">
      {o.status === 'ordered' && (
        <Button busy={step.isPending} onClick={() => step.mutate('accept')}>
          Accept
        </Button>
      )}
      {o.status === 'accepted' && (
        <>
          <Button busy={step.isPending} onClick={() => step.mutate('pack')}>
            Mark packed
          </Button>
          <Button look="plain" onClick={() => slip.mutate()}>
            Packing slip
          </Button>
        </>
      )}
      {(o.status === 'packed' || o.status === 'part_shipped') && (
        <Button onClick={() => open({ kind: 'ship', order: o })}>Hand to courier</Button>
      )}
      {o.status === 'shipped' && (
        <Button look="secondary" busy={step.isPending} onClick={() => step.mutate('delivered')}>
          Mark delivered
        </Button>
      )}
      {o.can_cancel && (
        <Button look="plain" onClick={() => open({ kind: 'cancel', order: o })}>
          Cancel
        </Button>
      )}
    </div>
  )
}

function ShipDialog({ order, onClose }: { order: Order; onClose: () => void }) {
  const [carrier, setCarrier] = useState('')
  const [tracking, setTracking] = useState('')
  const [last, setLast] = useState(true)
  const ship = useAction((input: ShipRequest) => merchantApi.ship(order.id, input), {
    success: (o) => `Order ${o.order_no} is on the way`,
    onSuccess: onClose,
  })
  return (
    <Dialog title={`Send ${order.order_no}`} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          ship.mutate({ carrier, tracking_no: tracking, last_parcel: last })
        }}
      >
        <Input
          label="Courier"
          required
          minLength={2}
          value={carrier}
          onChange={(e) => setCarrier(e.target.value)}
        />
        <Input
          label="Tracking number"
          required
          minLength={3}
          pattern="[A-Za-z0-9\-]+"
          hint="The buyer sees it. Without a number the order cannot be marked as sent"
          value={tracking}
          onChange={(e) => setTracking(e.target.value)}
        />
        <Checkbox
          label="This is the last parcel"
          hint="Remove the tick if more parcels follow"
          checked={last}
          onChange={setLast}
        />
        <Button type="submit" busy={ship.isPending}>
          Mark as sent
        </Button>
      </form>
    </Dialog>
  )
}

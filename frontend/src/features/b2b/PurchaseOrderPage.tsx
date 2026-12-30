import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router'
import { z } from 'zod'
import { buyingApi } from '../../api/b2b'
import { CostTable } from '../../components/LandedCost'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Badge, Button, Input, Notice, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { PurchaseOrder } from '../../types'
import { dateTime, day, money } from '../../utils/format'
import { wholeNumber } from '../../utils/validation'
import { useAuth } from '../auth/AuthContext'

export function PurchaseOrderPage() {
  const { id = '' } = useParams()
  const role = useAuth().user?.role
  const query = useQuery({
    queryKey: ['po', id],
    queryFn: () => buyingApi.order(id),
    refetchInterval: 20_000,
  })
  return (
    <Query query={query}>
      {(po) => (
        <>
          <PageHeader
            title={`Purchase order ${po.po_no}`}
            actions={
              <>
                <StatusBadge status={po.status} />
                <PrintButton po={po} />
              </>
            }
          >
            {po.supplier_name}, due {day(po.deliver_by)}:{' '}
            {po.deliveries.map((d) => `${d.quantity} to ${d.label} (${d.pincode})`).join(', ')}
          </PageHeader>
          <div className="mb-8 grid items-start gap-6 lg:grid-cols-2">
            <Panel>
              <OrderCost po={po} />
            </Panel>
            <Panel>
              <h2 className="mb-3">Goods received</h2>
              {po.receipts.length ? (
                <ul className="mb-4 space-y-2">
                  {po.receipts.map((r) => (
                    <li key={r.id}>
                      {dateTime(r.created_at)}: <b>{r.quantity_accepted} accepted</b>
                      {r.quantity_rejected > 0 && `, ${r.quantity_rejected} rejected`}
                      {r.notes && `. ${r.notes}`}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mb-4 text-muted">Nothing recorded yet.</p>
              )}
              {role === 'requester' && po.status !== 'received' && (
                <ReceiptForm key={po.receipts.length} po={po} />
              )}
            </Panel>
          </div>
          <Section title="Three-way match">
            <div className="mb-4">
              <Notice
                tone={{ waiting: 'info', matched: 'good', differences: 'bad' }[po.match.status] as 'info'}
                title={po.match.message}
              >
                {po.match.status === 'waiting' &&
                  'Order, goods received and invoice are compared before you pay.'}
              </Notice>
            </div>
            {po.match.rows.length > 0 && (
              <Table
                label="Three-way match"
                rows={po.match.rows}
                rowKey={(r) => r.check}
                columns={[
                  { header: 'Check', cell: (r) => r.check },
                  { header: 'Purchase order', number: true, cell: (r) => r.purchase_order },
                  { header: 'For goods received', number: true, cell: (r) => r.goods_received },
                  { header: 'Invoice', number: true, cell: (r) => r.invoice },
                  {
                    header: 'Result',
                    cell: (r) =>
                      r.ok ? (
                        <Badge tone="good">Agrees</Badge>
                      ) : (
                        <span className="text-brick">{r.difference}</span>
                      ),
                  },
                ]}
              />
            )}
          </Section>
        </>
      )}
    </Query>
  )
}

function PrintButton({ po }: { po: PurchaseOrder }) {
  const print = useAction(() => buyingApi.printOrder(po))
  return (
    <Button look="secondary" busy={print.isPending} onClick={() => print.mutate()}>
      Download to print
    </Button>
  )
}

function OrderCost({ po }: { po: PurchaseOrder }) {
  return (
    <CostTable
      totalLabel="Total with GST"
      total={po.total_paise}
      rows={[
        [`${po.quantity} × ${po.description} at ${money(po.unit_price_paise)}`, po.goods_paise],
        ['Freight', po.freight_paise],
        ['Total before GST', po.goods_paise + po.freight_paise],
        [`GST at ${po.gst_rate_bp / 100}%`, po.gst_paise],
      ]}
    />
  )
}

const schema = z.object({ accepted: wholeNumber(0), rejected: wholeNumber(0), notes: z.string().max(500) })

function ReceiptForm({ po }: { po: PurchaseOrder }) {
  const left = po.quantity - po.receipts.reduce((sum, r) => sum + r.quantity_accepted, 0)
  const form = useForm(schema, { accepted: String(left), rejected: '0', notes: '' })
  const save = useAction(
    (d: z.output<typeof schema>) =>
      buyingApi.receive(po.id, {
        quantity_accepted: d.accepted,
        quantity_rejected: d.rejected,
        notes: d.notes,
      }),
    { success: 'Goods receipt saved' },
  )
  return (
    <form
      noValidate
      className="space-y-3 border-t border-line pt-4"
      onSubmit={form.submit((d) => save.mutate(d))}
    >
      <div className="grid grid-cols-2 gap-3">
        <Input
          label="Accepted pieces"
          inputMode="numeric"
          hint={`${left} still expected`}
          {...form.field('accepted')}
        />
        <Input label="Rejected pieces" inputMode="numeric" {...form.field('rejected')} />
      </div>
      <Input label="Notes" {...form.field('notes')} />
      <Button type="submit" busy={save.isPending}>
        Save goods receipt
      </Button>
    </form>
  )
}

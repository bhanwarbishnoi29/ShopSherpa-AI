import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { supplyingApi } from '../../api/b2b'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Button, Empty, Input, PageHeader } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { InvoiceCreate, PurchaseOrder } from '../../types'
import { day, money } from '../../utils/format'
import { rupees, text, wholeNumber } from '../../utils/validation'

export function SupplierOrdersPage() {
  const [page, setPage] = useState(1)
  const [billing, setBilling] = useState<PurchaseOrder | null>(null)
  const query = useQuery({ queryKey: ['supplier-pos', page], queryFn: () => supplyingApi.orders(page) })
  return (
    <>
      <PageHeader title="Purchase orders">
        Orders from companies. Send your invoice here; the buyer compares it with the order and the goods
        received.
      </PageHeader>
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Purchase orders"
                rows={data.items}
                rowKey={(p) => p.id}
                columns={[
                  { header: 'Number', cell: (p) => <b>{p.po_no}</b> },
                  { header: 'Buyer', cell: (p) => p.buyer_company },
                  { header: 'Item', cell: (p) => `${p.quantity} × ${p.description}` },
                  { header: 'Total with GST', number: true, cell: (p) => money(p.total_paise) },
                  {
                    header: 'Deliver',
                    cell: (p) => (
                      <>
                        by {day(p.deliver_by)}
                        {p.deliveries.map((d) => (
                          <p key={d.label} className="text-sm text-muted">
                            {d.quantity} to {d.label}, {d.pincode}
                          </p>
                        ))}
                      </>
                    ),
                  },
                  { header: 'Goods', cell: (p) => <StatusBadge status={p.status} /> },
                  {
                    header: 'Invoices',
                    cell: (p) =>
                      p.invoices.length
                        ? p.invoices.map((i) => (
                            <p key={i.id}>
                              {i.invoice_no}: {money(i.total_paise)}
                            </p>
                          ))
                        : 'None',
                  },
                  {
                    header: 'Action',
                    cell: (p) => (
                      <Button look="secondary" onClick={() => setBilling(p)}>
                        Send invoice
                      </Button>
                    ),
                  },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No purchase orders yet">You get one when a company accepts your quotation.</Empty>
          )
        }
      </Query>
      {billing && <InvoiceDialog po={billing} onClose={() => setBilling(null)} />}
    </>
  )
}

const schema = z.object({
  number: text(1, 60, 'Enter the invoice number'),
  quantity: wholeNumber(1),
  unit: rupees(0.01),
  freight: rupees(),
  gst: rupees(),
})

function InvoiceDialog({ po, onClose }: { po: PurchaseOrder; onClose: () => void }) {
  const form = useForm(schema, {
    number: '',
    quantity: String(po.quantity),
    unit: String(po.unit_price_paise / 100),
    freight: String(po.freight_paise / 100),
    gst: String(po.gst_paise / 100),
  })
  const send = useAction((input: InvoiceCreate) => supplyingApi.invoice(po.id, input), {
    success: 'Invoice sent',
    onSuccess: onClose,
  })
  return (
    <Dialog title={`Invoice for ${po.po_no}`} onClose={onClose}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={form.submit((d) =>
          send.mutate({
            invoice_no: d.number,
            quantity: d.quantity,
            unit_price_paise: d.unit,
            freight_paise: d.freight,
            gst_paise: d.gst,
          }),
        )}
      >
        <Input label="Invoice number" {...form.field('number')} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Pieces billed" inputMode="numeric" {...form.field('quantity')} />
          <Input label="Unit price (₹)" inputMode="decimal" {...form.field('unit')} />
          <Input label="Freight (₹)" inputMode="decimal" {...form.field('freight')} />
          <Input label="GST amount (₹)" inputMode="decimal" {...form.field('gst')} />
        </div>
        <Button type="submit" busy={send.isPending}>
          Send invoice
        </Button>
      </form>
    </Dialog>
  )
}

import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router'
import { z } from 'zod'
import { supplyingApi } from '../../api/b2b'
import { merchantApi } from '../../api/merchant'
import { CostTable } from '../../components/LandedCost'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Button, Empty, Input, Notice, PageHeader, Panel, Section, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { SupplierQuoteCreate, SupplierQuoteVersion, SupplierRfq } from '../../types'
import { dateTime, day, days, localTime, money } from '../../utils/format'
import { rupees, wholeNumber } from '../../utils/validation'
import { Questions } from './Questions'

export function SupplierRfqPage() {
  const { id = '' } = useParams()
  const rfq = useQuery({
    queryKey: ['inbox'],
    queryFn: supplyingApi.inbox,
    select: (list) => list.find((r) => r.id === id) ?? null,
  })
  const quote = useQuery({
    queryKey: ['my-quote', id],
    queryFn: () => supplyingApi.myQuote(id),
    refetchOnWindowFocus: false,
  })
  const ask = useAction((text: string) => supplyingApi.ask(id, text), { success: 'Question sent' })
  const decline = useAction(() => supplyingApi.decline(id), { success: 'Declined' })
  return (
    <Query query={rfq}>
      {(r) =>
        !r ? (
          <Empty title="Request not found" />
        ) : (
          <>
            <PageHeader
              title={r.title}
              actions={
                <>
                  <StatusBadge status={r.status} />
                  <StatusBadge status={r.my_status} />
                </>
              }
            >
              {r.buyer_company}, {r.rfq_no}. Answer until {dateTime(r.deadline_at)}.
              {r.round_no > 1 && ' You may revise your offer once.'}
            </PageHeader>
            <Section>
              <Panel>
                <h2>
                  {r.quantity.toLocaleString('en-IN')} × {r.description}
                </h2>
                <ul className="list-disc pl-5">
                  {r.specifications.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                  {r.min_warranty_months > 0 && <li>Warranty of at least {r.min_warranty_months} months</li>}
                </ul>
                <p className="mt-2">
                  Needed by {day(r.required_by)}, {days(r.required_days)} after the deadline:{' '}
                  {r.deliveries.map((d) => `${d.quantity} to ${d.label} (${d.pincode})`).join(', ')}
                </p>
              </Panel>
            </Section>
            {r.result && (
              <div className="mb-6">
                <Notice
                  tone={r.result === 'won' ? 'good' : 'info'}
                  title={r.result === 'won' ? 'You won this request' : 'Another supplier was selected'}
                />
              </div>
            )}
            {r.late_only && (
              <div className="mb-6">
                <Notice tone="warn" title="The deadline has passed">
                  You can still send a quotation. It is marked as late, and an approver decides if it counts.
                </Notice>
              </div>
            )}
            <Query query={quote}>
              {(q) => (
                <>
                  {r.accepts_quotes && r.my_status !== 'declined' && (
                    <Section
                      title={q ? 'Send a better quotation' : 'Your quotation'}
                      actions={
                        !q && (
                          <Button look="plain" onClick={() => decline.mutate()}>
                            Decline to quote
                          </Button>
                        )
                      }
                    >
                      <QuoteForm key={q?.current_version ?? 0} rfq={r} last={q?.versions.at(-1)} />
                    </Section>
                  )}
                  {!r.accepts_quotes && !q && (
                    <Notice>Quoting is closed. You did not send a quotation.</Notice>
                  )}
                  {q && (
                    <Section title="Quotation history">
                      <Table
                        label="Quotation versions"
                        rows={[...q.versions].reverse()}
                        rowKey={(v) => String(v.version)}
                        columns={[
                          { header: 'Version', number: true, cell: (v) => v.version },
                          { header: 'Sent', cell: (v) => dateTime(v.created_at) },
                          { header: 'Unit price', number: true, cell: (v) => money(v.unit_price_paise) },
                          { header: 'Freight', number: true, cell: (v) => money(v.freight_paise) },
                          { header: 'Before GST', number: true, cell: (v) => money(v.landed_paise) },
                          { header: 'With GST', number: true, cell: (v) => money(v.total_paise) },
                          { header: 'Delivery', cell: (v) => days(v.delivery_days) },
                          { header: 'Valid until', cell: (v) => day(v.valid_until) },
                          { header: '', cell: (v) => (v.is_late ? 'Late' : '') },
                        ]}
                      />
                    </Section>
                  )}
                </>
              )}
            </Query>
            <Questions
              questions={r.questions}
              busy={ask.isPending}
              onAsk={r.status === 'open' ? (text) => ask.mutate(text) : undefined}
            />
          </>
        )
      }
    </Query>
  )
}

const schema = z.object({
  pack: wholeNumber(1, 10_000),
  price: rupees(0.01),
  quantity: wholeNumber(1),
  freight: rupees(),
  gst: z.string(),
  days: wholeNumber(1, 365),
  warranty: wholeNumber(0, 240),
  valid: z.string().min(1, 'Choose a date'),
  notes: z.string().max(500),
})

function QuoteForm({ rfq, last }: { rfq: SupplierRfq; last?: SupplierQuoteVersion }) {
  const profile = useQuery({ queryKey: ['merchant-profile'], queryFn: merchantApi.profile })
  const form = useForm(schema, {
    pack: String(last?.pack_size ?? 1),
    price: last ? String(last.pack_price_paise / 100) : '',
    quantity: String(last?.offered_quantity ?? rfq.quantity),
    freight: last ? String(last.freight_paise / 100) : '0',
    gst: String(last?.gst_rate_bp ?? 1800),
    days: last ? String(last.delivery_days) : '',
    warranty: String(last?.warranty_months ?? rfq.min_warranty_months),
    valid:
      last?.valid_until ?? localTime(new Date(Date.parse(rfq.deadline_at) + 30 * 86_400_000)).slice(0, 10),
    notes: last?.notes ?? '',
  })
  const send = useAction(
    (input: SupplierQuoteCreate) => supplyingApi.submit(rfq.id, profile.data!.id, input),
    {
      success: 'Quotation sent. It stays sealed until the deadline',
    },
  )
  const v = schema.safeParse(form.values)
  const goods = v.success ? (v.data.quantity / v.data.pack) * v.data.price : 0
  const landed = v.success ? goods + v.data.freight : 0
  const gst = v.success ? Math.round((landed * Number(v.data.gst)) / 10_000) : 0
  const problems = v.success
    ? [
        v.data.quantity % v.data.pack !== 0 && 'The quantity must be whole boxes',
        v.data.quantity > rfq.quantity && `The buyer asks for ${rfq.quantity} pieces`,
        v.data.quantity < rfq.quantity &&
          `This is a partial offer: ${v.data.quantity} of ${rfq.quantity} pieces`,
        v.data.days > rfq.required_days && `The buyer needs the goods within ${days(rfq.required_days)}`,
        v.data.warranty < rfq.min_warranty_months &&
          `The buyer asks for ${rfq.min_warranty_months} months of warranty`,
      ].filter(Boolean)
    : []
  return (
    <form
      noValidate
      onSubmit={form.submit((d) =>
        send.mutate({
          pack_size: d.pack,
          pack_price_paise: d.price,
          offered_quantity: d.quantity,
          freight_paise: d.freight,
          gst_rate_bp: Number(d.gst),
          delivery_days: d.days,
          warranty_months: d.warranty,
          valid_until: d.valid,
          notes: d.notes,
        }),
      )}
      className="grid items-start gap-6 lg:grid-cols-2"
    >
      <Panel className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Pieces in one box"
          inputMode="numeric"
          hint="1 = price per piece"
          {...form.field('pack')}
        />
        <Input
          label={form.values.pack === '1' ? 'Price per piece before GST (₹)' : 'Price per box before GST (₹)'}
          inputMode="decimal"
          {...form.field('price')}
        />
        <Input label="Pieces you can deliver" inputMode="numeric" {...form.field('quantity')} />
        <Input label="Freight, all places (₹)" inputMode="decimal" {...form.field('freight')} />
        <Select label="GST rate" {...form.field('gst')}>
          {[0, 500, 1200, 1800, 2800].map((r) => (
            <option key={r} value={r}>
              {r / 100}%
            </option>
          ))}
        </Select>
        <Input label="Delivery (days after the order)" inputMode="numeric" {...form.field('days')} />
        <Input label="Warranty (months)" inputMode="numeric" {...form.field('warranty')} />
        <Input label="Valid until" type="date" {...form.field('valid')} />
        <div className="sm:col-span-2">
          <Input label="Notes" {...form.field('notes')} />
        </div>
      </Panel>
      <Panel>
        {v.success ? (
          <CostTable
            totalLabel="Total with GST"
            total={landed + gst}
            rows={[
              [
                v.data.pack === 1
                  ? `${v.data.quantity} × ${money(v.data.price)}`
                  : `${v.data.quantity / v.data.pack} boxes × ${money(v.data.price)}`,
                goods,
              ],
              ['Freight', v.data.freight],
              ['Total before GST', landed],
              ['GST', gst],
            ]}
          />
        ) : (
          <p className="text-muted">Fill in price and delivery to see your total.</p>
        )}
        {problems.length > 0 && (
          <div className="mt-4">
            <Notice tone="warn">{problems.join('. ')}.</Notice>
          </div>
        )}
        <Button type="submit" className="mt-5 w-full" busy={send.isPending} disabled={!profile.data}>
          Send sealed quotation
        </Button>
      </Panel>
    </form>
  )
}

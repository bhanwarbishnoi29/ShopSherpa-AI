import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { buyingApi } from '../../api/b2b'
import { CostLegend, LandedCostBar } from '../../components/LandedCost'
import { Query } from '../../components/Query'
import { Badge, Button, Checkbox, Empty, Notice, Panel, Section, Select, TextArea } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Comparison, ComparisonRow, RecommendRequest, Rfq } from '../../types'
import { day, days, money } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'

export function ComparisonSection({ rfq }: { rfq: Rfq }) {
  const requester = useAuth().user?.role === 'requester'
  const query = useQuery({
    queryKey: ['comparison', rfq.id, rfq.round_no],
    queryFn: () => buyingApi.comparison(rfq.id),
  })
  const save = useAction((type: 'pdf' | 'xlsx') => buyingApi.exportComparison(rfq, type))
  const canChoose = requester && (rfq.status === 'closed' || rfq.status === 'rejected')
  return (
    <Query query={query}>
      {(c) => (
        <Section
          title="Compare quotations"
          actions={
            c.rows.length > 0 && (
              <>
                <Button look="secondary" disabled={save.isPending} onClick={() => save.mutate('pdf')}>
                  Download PDF
                </Button>
                <Button look="secondary" disabled={save.isPending} onClick={() => save.mutate('xlsx')}>
                  Download Excel
                </Button>
              </>
            )
          }
        >
          {c.warnings.map((w) => (
            <div key={w} className="mb-3">
              <Notice tone="warn">{w}</Notice>
            </div>
          ))}
          {c.rows.length ? (
            <>
              <ComparisonTable c={c} />
              <ul className="my-5 max-w-[75ch] space-y-1">
                {c.explanation.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              {canChoose && <Recommend rfq={rfq} c={c} />}
            </>
          ) : (
            <Empty title="No quotation received">You can give the suppliers more time below.</Empty>
          )}
        </Section>
      )}
    </Query>
  )
}

/** Suppliers as columns, facts as rows. A mark shows the best value in each row. */
function ComparisonTable({ c }: { c: Comparison }) {
  const [onlyValid, setOnlyValid] = useState(false)
  const [withoutFreight, setWithoutFreight] = useState(false)
  const rows = c.rows.filter((r) => !onlyValid || !r.unmet.length)
  const max = Math.max(...c.rows.map((r) => r.total_paise), 1)
  const best = (key: string, r: ComparisonRow) =>
    c.best[key] === r.merchant_id && (
      <span className="block">
        <Badge tone="good">Best</Badge>
      </span>
    )
  const perPiece = (r: ComparisonRow) =>
    withoutFreight ? Math.round(r.goods_paise / r.offered_quantity) : r.per_unit_paise
  const facts: [string, (r: ComparisonRow) => ReactNode][] = [
    [
      'Unit price',
      (r) => (
        <>
          {money(r.unit_price_paise)}
          {r.pack_size > 1 && (
            <span className="block text-sm">
              Quoted per box of {r.pack_size}. Please check the conversion
            </span>
          )}
          {best('unit_price', r)}
        </>
      ),
    ],
    [
      'Pieces offered',
      (r) => (
        <>
          {r.offered_quantity}
          {r.partial_quantity && <span className="block text-brick">of {c.quantity}</span>}
        </>
      ),
    ],
    [
      'Freight',
      (r) =>
        withoutFreight ? (
          'left out'
        ) : (
          <>
            {money(r.freight_paise)}
            {best('freight', r)}
          </>
        ),
    ],
    [
      withoutFreight ? 'Goods before GST' : 'Landed cost before GST',
      (r) => (
        <>
          <b className="font-display text-xl">{money(withoutFreight ? r.goods_paise : r.landed_paise)}</b>
          {!withoutFreight && best('landed', r)}
          <span className="block text-sm text-muted">{money(perPiece(r))} for one piece</span>
        </>
      ),
    ],
    [
      'With GST',
      (r) => (
        <>
          {money(r.total_paise)}
          <span className="mt-1 block max-w-40">
            <LandedCostBar
              max={max}
              parts={{ goods: r.goods_paise, delivery: r.freight_paise, gst: r.gst_paise }}
            />
          </span>
        </>
      ),
    ],
    [
      'Delivery',
      (r) => (
        <>
          <span className={r.meets_date ? '' : 'text-brick'}>{days(r.delivery_days)}</span>
          {!r.meets_date && <span className="block text-sm text-brick">required {c.required_days}</span>}
          {best('delivery', r)}
        </>
      ),
    ],
    [
      'Delivered on time',
      (r) => (
        <>
          {r.on_time_pct}%{best('on_time', r)}
        </>
      ),
    ],
    [
      'Warranty',
      (r) => (
        <>
          {r.warranty_months ? `${r.warranty_months} months` : 'None'}
          {best('warranty', r)}
        </>
      ),
    ],
    ['Quotation valid until', (r) => day(r.valid_until)],
    [
      'Points',
      (r) => (
        <>
          <b className="font-display text-2xl">{r.points.toFixed(1)}</b>
          {best('points', r)}
          <span className="block text-sm text-muted">
            price {r.price_points}, speed {r.speed_points}, on time {r.reliability_points}
          </span>
        </>
      ),
    ],
    [
      'Conditions not met',
      (r) => (r.unmet.length ? <span className="text-brick">{r.unmet.join(', ')}</span> : 'None'),
    ],
    ['Notes', (r) => r.notes],
  ]
  return (
    <>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-x-8">
        <div className="flex flex-wrap gap-x-6">
          <Checkbox
            label="Only offers that meet all conditions"
            checked={onlyValid}
            onChange={setOnlyValid}
          />
          <Checkbox label="Without freight" checked={withoutFreight} onChange={setWithoutFreight} />
        </div>
        <CostLegend gst />
      </div>
      {rows.length ? (
        <div
          className="overflow-x-auto rounded border border-line bg-white"
          tabIndex={0}
          role="region"
          aria-label="Quotation comparison"
        >
          <table
            className="w-full table-fixed border-collapse text-left"
            style={{ minWidth: `${9 + rows.length * 12}rem` }}
          >
            <thead>
              <tr className="border-b-2 border-indigo align-bottom">
                <th className="w-36 px-4 py-3" />
                {rows.map((r) => (
                  <th
                    key={r.merchant_id}
                    scope="col"
                    className="px-4 py-3 font-display text-lg font-semibold"
                  >
                    {r.supplier_name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {facts.map(([label, cell]) => (
                <tr key={label} className="border-b border-line align-top last:border-0">
                  <th scope="row" className="px-4 py-2.5 font-normal text-muted">
                    {label}
                  </th>
                  {rows.map((r) => (
                    <td key={r.merchant_id} className="amount px-4 py-2.5">
                      {cell(r)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No offer meets all conditions" />
      )}
      <p className="mt-2 max-w-[75ch] text-sm text-muted">
        Points: price {c.weights.price}, speed {c.weights.speed}, on time {c.weights.reliability}. The best
        value gets all points, the others a share. GST is left out, because a company can usually claim it
        back. The points help you to think. You decide.
      </p>
    </>
  )
}

function Recommend({ rfq, c }: { rfq: Rfq; c: Comparison }) {
  const [supplier, setSupplier] = useState('')
  const [reason, setReason] = useState('')
  const [extra, setExtra] = useState('')
  const row = c.rows.find((r) => r.merchant_id === supplier)
  const problems = row ? [...row.unmet, ...(c.rows.length < 2 ? ['only one quotation'] : [])] : []
  const send = useAction((v: RecommendRequest) => buyingApi.recommend(rfq.id, v), {
    success: (r) =>
      r.status === 'approved' ? 'Within your own limit. You can order now' : 'Sent for approval',
    onSuccess: () => window.scrollTo({ top: 0 }),
  })
  return (
    <Panel>
      <h3 className="mb-3">Your recommendation</h3>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          send.mutate({ merchant_id: supplier, reason, extra_reason: extra })
        }}
      >
        <div className="max-w-sm">
          <Select label="Supplier" required value={supplier} onChange={(e) => setSupplier(e.target.value)}>
            <option value="">Choose</option>
            {c.rows.map((r) => (
              <option key={r.merchant_id} value={r.merchant_id}>
                {r.supplier_name}, {money(r.landed_paise)}
              </option>
            ))}
          </Select>
        </div>
        <TextArea
          label="Reason"
          required
          minLength={10}
          maxLength={500}
          hint="At least 10 characters. The approver and the history show it"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        {problems.length > 0 && (
          <TextArea
            label={`Why is this acceptable: ${problems.join(', ')}?`}
            required
            minLength={10}
            maxLength={500}
            value={extra}
            onChange={(e) => setExtra(e.target.value)}
          />
        )}
        <Button type="submit" busy={send.isPending} disabled={!supplier}>
          Recommend {row?.supplier_name ?? 'supplier'}
        </Button>
      </form>
    </Panel>
  )
}

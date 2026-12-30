import { money } from '../utils/format'

export interface CostParts {
  goods: number
  delivery: number | null
  gst: number
}

/** Goods, delivery and added GST on one shared scale, so a cheap price with costly delivery is easy to see. */
export function LandedCostBar({
  parts,
  max,
  limit,
}: {
  parts: CostParts
  max: number
  limit?: number | null
}) {
  const width = (paise: number) => `${(paise / max) * 100}%`
  const total = parts.goods + (parts.delivery ?? 0) + parts.gst
  return (
    <div
      className="relative"
      role="img"
      aria-label={`Goods ${money(parts.goods)}, delivery ${parts.delivery == null ? 'not known' : money(parts.delivery)}${parts.gst ? `, GST ${money(parts.gst)}` : ''}, total ${money(total)}`}
    >
      <div className="flex h-3 gap-px bg-paper">
        <span className="bg-indigo" style={{ width: width(parts.goods) }} />
        {!!parts.delivery && (
          <span className="min-w-1 bg-marigold" style={{ width: width(parts.delivery) }} />
        )}
        {!!parts.gst && <span className="bg-gst" style={{ width: width(parts.gst) }} />}
      </div>
      {!!limit && limit <= max && (
        <span
          className="absolute -top-1 h-5 w-0.5 bg-brick"
          style={{ left: width(limit) }}
          title={`Your budget: ${money(limit)}`}
        />
      )}
    </div>
  )
}

export function CostLegend({ gst, budget }: { gst?: boolean; budget?: boolean }) {
  const item = (color: string, label: string) => (
    <span className="flex items-center gap-1.5">
      <span className={`inline-block size-3 ${color}`} />
      {label}
    </span>
  )
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
      {item('bg-indigo', 'Goods')}
      {item('bg-marigold', 'Delivery')}
      {gst && item('bg-gst', 'GST added')}
      {budget && item('bg-brick !w-0.5', 'Your budget')}
    </div>
  )
}

/** The itemised version, used wherever someone is about to agree to pay. */
export function CostTable({
  rows,
  total,
  totalLabel = 'Total to pay',
}: {
  rows: [string, number][]
  total: number
  totalLabel?: string
}) {
  return (
    <dl className="amount">
      {rows.map(([label, paise]) => (
        <div key={label} className="flex justify-between gap-6 border-b border-line py-2">
          <dt>{label}</dt>
          <dd className="text-right">{money(paise)}</dd>
        </div>
      ))}
      <div className="flex justify-between gap-6 pt-3 text-xl font-semibold">
        <dt>{totalLabel}</dt>
        <dd>{money(total)}</dd>
      </div>
    </dl>
  )
}

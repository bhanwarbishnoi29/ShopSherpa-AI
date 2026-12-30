import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { LandedCostBar } from '../../components/LandedCost'
import { StockBadge } from '../../components/StatusBadge'
import { Badge } from '../../components/ui'
import type { OfferResult } from '../../types'
import { day, money } from '../../utils/format'

const PARTS: Record<string, [string, number]> = {
  match: ['Fits your request', 40],
  price: ['Full cost', 25],
  freshness: ['Fresh stock', 15],
  reliability: ['Reliable seller', 10],
  date: ['Arrives in time', 10],
}

/** One offer with its full cost, arrival, freshness and the reasons for its place in the list. */
export function OfferRow({
  offer,
  max,
  budget,
  showProduct = true,
  action,
}: {
  offer: OfferResult
  max: number
  budget?: number | null
  showProduct?: boolean
  action: ReactNode
}) {
  return (
    <li className="grid gap-x-6 gap-y-3 border-b border-line bg-white p-5 last:border-0 md:grid-cols-[minmax(0,1fr)_minmax(0,17rem)_auto]">
      <div className="min-w-0">
        {showProduct && (
          <h3>
            <Link
              to={`/products/${offer.product_id}?variant=${offer.variant_id}`}
              className="hover:underline"
            >
              {offer.title}
            </Link>
          </h3>
        )}
        <p>
          {showProduct ? (
            `${offer.variant_name}, sold by ${offer.merchant_name}`
          ) : (
            <>
              <span className="font-medium">{offer.merchant_name}</span>, {offer.variant_name}
            </>
          )}
          {', '}
          <span className="text-muted">
            {offer.reliability == null ? 'new seller' : `reliability ${offer.reliability}`}
          </span>
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
          <StockBadge freshness={offer.stock_freshness} hours={offer.stock_age_hours} />
          {offer.available_qty <= 5 && <span className="text-sm">Only {offer.available_qty} left</span>}
          {offer.unconfirmed.length > 0 && <Badge tone="warn">Some facts not confirmed by seller</Badge>}
        </p>
        {offer.why_for && (
          <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 text-sm">
            <dt className="font-medium text-leaf">For it</dt>
            <dd>{offer.why_for}</dd>
            <dt className="font-medium text-brick">Against it</dt>
            <dd>{offer.why_against}</dd>
          </dl>
        )}
      </div>
      <div>
        <p className="amount flex items-baseline justify-between gap-3">
          <span className="font-display text-2xl font-semibold">{money(offer.landed_cost_paise)}</span>
          <span className="text-right text-sm text-muted">
            {!offer.delivery_known
              ? 'delivery not included'
              : offer.delivery_paise
                ? `with ${money(offer.delivery_paise)} delivery`
                : 'free delivery'}
          </span>
        </p>
        <div className="my-1.5">
          <LandedCostBar
            parts={{ goods: offer.goods_paise, delivery: offer.delivery_paise, gst: offer.gst_added_paise }}
            max={max}
            limit={budget}
          />
        </div>
        <p>
          {offer.promised_date ? `Arrives ${day(offer.promised_date)}` : 'Add a PIN code for a delivery date'}
        </p>
        <p className="text-sm text-muted">{offer.returns}</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 md:flex-col md:items-stretch md:justify-start">
        <details className="text-sm">
          <summary className="min-h-6 cursor-pointer">
            <b className="amount">{offer.score}</b> of 100 points
          </summary>
          <ul className="mt-1 text-muted">
            {Object.entries(offer.parts).map(([name, points]) => (
              <li key={name} className="amount">
                {PARTS[name][0]}: {points} of {PARTS[name][1]}
              </li>
            ))}
          </ul>
        </details>
        {action}
      </div>
    </li>
  )
}

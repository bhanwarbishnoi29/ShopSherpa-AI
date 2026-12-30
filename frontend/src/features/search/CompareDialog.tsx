import type { ReactNode } from 'react'
import { Dialog } from '../../components/Dialog'
import { ago } from '../../components/StatusBadge'
import type { OfferResult } from '../../types'
import { day, money, words } from '../../utils/format'
import { QuoteButton } from '../quotes/QuoteButton'

/** Up to three offers side by side: offers as columns, facts as rows. */
export function CompareDialog({
  offers,
  pincode,
  onClose,
}: {
  offers: OfferResult[]
  pincode: string | null
  onClose: () => void
}) {
  const facts = [...new Set(offers.flatMap((o) => Object.keys(o.attributes)))]
  const rows: [string, (o: OfferResult) => ReactNode][] = [
    ['Seller', (o) => o.merchant_name],
    ['Full cost', (o) => <b>{money(o.landed_cost_paise)}</b>],
    ['Price', (o) => money(o.goods_paise)],
    ['Delivery', (o) => (o.delivery_known ? money(o.delivery_paise) : 'Not known')],
    ['Arrives', (o) => day(o.promised_date)],
    ['Stock updated', (o) => ago(o.stock_age_hours)],
    ['Reliability', (o) => o.reliability ?? 'New seller'],
    ['Returns', (o) => o.returns],
    ...facts.map((f): [string, (o: OfferResult) => ReactNode] => [
      words(f.replace(/_(w|l|h|ft|in|k)$/, '')),
      (o) => `${o.attributes[f] ?? 'Not given'}${o.unconfirmed.includes(f) ? ' (not confirmed)' : ''}`,
    ]),
    ['Points', (o) => o.score],
  ]
  return (
    <Dialog title={`Compare ${offers.length} offers`} onClose={onClose} wide>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Comparison">
        <table className="w-full min-w-[34rem] table-fixed border-collapse text-left">
          <thead>
            <tr className="border-b-2 border-indigo align-bottom">
              <th className="w-28 py-2 pr-3" />
              {offers.map((o) => (
                <th key={o.offer_id} scope="col" className="py-2 pr-4">
                  {o.title}
                  <span className="block text-sm font-normal text-muted">{o.variant_name}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, cell]) => (
              <tr key={label} className="border-b border-line align-top">
                <th scope="row" className="py-2 pr-3 font-normal text-muted">
                  {label}
                </th>
                {offers.map((o) => (
                  <td key={o.offer_id} className="amount py-2 pr-4">
                    {cell(o)}
                  </td>
                ))}
              </tr>
            ))}
            <tr>
              <td />
              {offers.map((o) => (
                <td key={o.offer_id} className="py-3 pr-4">
                  <QuoteButton offer={o} pincode={pincode} />
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </Dialog>
  )
}

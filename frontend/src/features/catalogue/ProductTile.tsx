import { Link } from 'react-router'
import type { Product } from '../../types'
import { fullTitle, money, plural } from '../../utils/format'

export function ProductTile({ product: p }: { product: Product }) {
  return (
    <Link to={`/products/${p.id}`} className="flex h-full flex-col p-5 hover:bg-indigo-soft/50">
      <span className="text-sm text-muted">{p.category_name}</span>
      <h3>{fullTitle(p)}</h3>
      <p className="amount mt-auto pt-3">
        {p.from_price_paise ? (
          <>
            <b className="font-display text-xl">{money(p.from_price_paise)}</b> from{' '}
            {plural(p.offer_count, 'offer')}
          </>
        ) : (
          <span className="text-muted">No offers now</span>
        )}
      </p>
    </Link>
  )
}

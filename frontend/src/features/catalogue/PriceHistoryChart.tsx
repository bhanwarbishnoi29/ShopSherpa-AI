import type { PricePoint } from '../../types'
import { day, money } from '../../utils/format'

/** Prices stay the same until the next change, so the line moves in steps. */
export function PriceHistoryChart({ points, seller }: { points: PricePoint[]; seller: string }) {
  if (points.length < 2) return <p className="text-muted">The price of {seller} has not changed yet.</p>
  const W = 640,
    H = 150,
    times = points.map((p) => Date.parse(p.created_at)),
    prices = points.map((p) => p.price_paise)
  const start = times[0],
    end = Math.max(Date.now(), times.at(-1)! + 1),
    low = Math.min(...prices),
    high = Math.max(...prices)
  const x = (t: number) => ((t - start) / (end - start)) * W
  const y = (p: number) => 20 + (1 - (p - low) / (high - low || 1)) * (H - 40)
  const path =
    points.map((p, i) => (i ? `H${x(times[i])}V${y(p.price_paise)}` : `M0 ${y(p.price_paise)}`)).join('') +
    `H${W}`
  return (
    <figure>
      <figcaption className="mb-2">
        {seller}: {money(prices.at(-1))} now, lowest {money(low)}, highest {money(high)} since{' '}
        {day(points[0].created_at)}
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        role="img"
        aria-label={points.map((p) => `${day(p.created_at)} ${money(p.price_paise)}`).join(', ')}
      >
        {[low, high].map((p) => (
          <g key={p}>
            <line x1="0" x2={W} y1={y(p)} y2={y(p)} stroke="var(--color-line)" />
            <text x="0" y={y(p) - 5} fontSize="13" fill="var(--color-muted)">
              {money(p)}
            </text>
          </g>
        ))}
        <path d={path} fill="none" stroke="var(--color-indigo)" strokeWidth="2.5" />
        {points.map((p, i) => (
          <circle
            key={p.created_at}
            cx={Math.min(x(times[i]), W - 4) + (i ? 0 : 4)}
            cy={y(p.price_paise)}
            r="4"
            fill="var(--color-indigo)"
          >
            <title>
              {day(p.created_at)}: {money(p.price_paise)}
            </title>
          </circle>
        ))}
      </svg>
    </figure>
  )
}

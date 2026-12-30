import { Link } from 'react-router'

export function Logo({ light }: { light?: boolean }) {
  return (
    <Link
      to="/"
      className={`inline-flex items-center gap-2 font-display text-2xl font-semibold ${light ? 'text-white' : 'text-indigo'}`}
      style={{ fontStretch: '80%' }}
    >
      <svg viewBox="0 0 28 18" className="h-5" aria-hidden="true">
        <path d="M0 18 9 0l6 9 3-4 10 13z" fill="currentColor" />
        <path d="m9 0 4 6-3 2.500L6.500 5z" fill="var(--color-marigold)" />
      </svg>
      ShopSherpa
    </Link>
  )
}

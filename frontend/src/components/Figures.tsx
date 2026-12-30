import type { ReactNode } from 'react'
import { Link } from 'react-router'

export interface Figure {
  label: string
  value: ReactNode
  to?: string
  alert?: boolean
}

/** Numbers in one ruled strip. A number that needs action is a link. */
export function Figures({ items }: { items: Figure[] }) {
  return (
    <dl className="mb-8 grid grid-cols-2 overflow-hidden rounded border border-line bg-white sm:grid-cols-3">
      {items.map((f) => (
        <div
          key={f.label}
          className="flex flex-col-reverse justify-end p-4 shadow-[0_0_0_0.5px_var(--color-line)]"
        >
          <dt>
            {f.to ? (
              <Link className="text-indigo underline underline-offset-4" to={f.to}>
                {f.label}
              </Link>
            ) : (
              <span className="text-muted">{f.label}</span>
            )}
          </dt>
          <dd className={`amount font-display text-3xl font-semibold ${f.alert ? 'text-brick' : ''}`}>
            {f.value}
          </dd>
        </div>
      ))}
    </dl>
  )
}

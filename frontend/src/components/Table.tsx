import type { ReactNode } from 'react'
import type { Page } from '../types/common'
import { Button } from './ui'

export interface Column<T> {
  header: string
  cell: (row: T) => ReactNode
  number?: boolean
}

/** Wide tables scroll inside their own box, never the whole page. */
export function Table<T>({
  columns,
  rows,
  rowKey,
  label,
}: {
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string
  label: string
}) {
  return (
    <div
      className="overflow-x-auto rounded border border-line bg-white"
      tabIndex={0}
      role="region"
      aria-label={label}
    >
      <table className="w-full min-w-[44rem] border-collapse text-left [&_button]:whitespace-nowrap">
        <thead>
          <tr className="border-b-2 border-indigo">
            {columns.map((c) => (
              <th
                key={c.header}
                scope="col"
                className={`whitespace-nowrap px-4 py-2.5 font-semibold ${c.number ? 'text-right' : ''}`}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)} className="border-b border-line align-top last:border-0">
              {columns.map((c) => (
                <td
                  key={c.header}
                  className={`px-4 py-3 ${c.number ? 'amount whitespace-nowrap text-right' : ''}`}
                >
                  {c.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pager({ data, onPage }: { data: Page<unknown>; onPage: (page: number) => void }) {
  const last = Math.max(1, Math.ceil(data.total / data.page_size))
  if (last === 1) return null
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center gap-3">
      <Button look="secondary" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}>
        Previous
      </Button>
      <span>
        Page {data.page} of {last}
      </span>
      <Button look="secondary" disabled={data.page >= last} onClick={() => onPage(data.page + 1)}>
        Next
      </Button>
    </nav>
  )
}

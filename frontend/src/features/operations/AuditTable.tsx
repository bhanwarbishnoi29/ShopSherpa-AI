import { Table } from '../../components/Table'
import type { Audit } from '../../types'
import { dateTime, money, words } from '../../utils/format'

const show = (key: string, value: unknown): string =>
  key.endsWith('_paise')
    ? `${words(key.slice(0, -6))}: ${money(Number(value))}`
    : `${words(key)}: ${Array.isArray(value) ? value.join(', ') : String(value)}`

function detail(e: Audit): string {
  const facts = Object.entries(e.details)
    .filter(([, v]) => v !== null && v !== '')
    .slice(0, 4)
    .map(([k, v]) => show(k, v))
  const changes = Object.keys(e.after ?? {})
    .filter((k) => String(e.before?.[k]) !== String(e.after?.[k]))
    .map((k) => `${show(k, e.before?.[k])} now ${show(k, e.after?.[k]).split(': ')[1]}`)
  return [...facts, ...changes].join('; ')
}

export function AuditTable({ events, organizations }: { events: Audit[]; organizations?: boolean }) {
  return (
    <Table
      label="Audit history"
      rows={events}
      rowKey={(e) => e.id}
      columns={[
        { header: 'Time', cell: (e) => <span className="whitespace-nowrap">{dateTime(e.created_at)}</span> },
        {
          header: 'Who',
          cell: (e) => (e.actor_type === 'agent' ? `${e.actor_name} (AI agent)` : e.actor_name),
        },
        ...(organizations
          ? [{ header: 'Organization', cell: (e: Audit) => e.organization ?? 'Platform' }]
          : []),
        { header: 'What', cell: (e) => words(e.action) },
        { header: 'Details', cell: (e) => <span className="text-muted">{detail(e)}</span> },
      ]}
    />
  )
}

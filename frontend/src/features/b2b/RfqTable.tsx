import { Link } from 'react-router'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Badge, Empty } from '../../components/ui'
import type { Rfq } from '../../types'
import { dateTime } from '../../utils/format'

export function RfqTable({ rfqs, empty }: { rfqs: Rfq[]; empty: string }) {
  if (!rfqs.length) return <Empty title={empty} />
  return (
    <Table
      label="Requests for quotation"
      rows={rfqs}
      rowKey={(r) => r.id}
      columns={[
        {
          header: 'Request',
          cell: (r) => (
            <>
              <Link className="font-medium text-indigo underline" to={`/business/rfqs/${r.id}`}>
                {r.title}
              </Link>
              <p className="text-sm text-muted">
                {r.rfq_no} {r.is_demo && <Badge>Sample data</Badge>}{' '}
                {r.drafted_by_agent && <Badge tone="info">Drafted by AI agent</Badge>}
              </p>
              <p className="text-sm text-muted">Asked by {r.created_by}</p>
            </>
          ),
        },
        { header: 'Quantity', number: true, cell: (r) => r.quantity.toLocaleString('en-IN') },
        { header: 'Quotes', number: true, cell: (r) => `${r.quotes_received} of ${r.suppliers.length}` },
        {
          header: 'Deadline',
          cell: (r) => <span className="whitespace-nowrap">{dateTime(r.deadline_at)}</span>,
        },
        { header: 'Status', cell: (r) => <StatusBadge status={r.status} /> },
      ]}
    />
  )
}

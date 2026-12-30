import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { supplyingApi } from '../../api/b2b'
import { Figures } from '../../components/Figures'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Empty, PageHeader } from '../../components/ui'
import { dateTime, days, words } from '../../utils/format'

export function SupplierInboxPage() {
  const query = useQuery({ queryKey: ['inbox'], queryFn: supplyingApi.inbox, refetchInterval: 30_000 })
  return (
    <>
      <PageHeader title="Quotation requests">
        Your prices stay sealed until the deadline. Other suppliers never see them.
      </PageHeader>
      <Query query={query}>
        {(rows) => (
          <>
            <Figures
              items={[
                {
                  label: 'Waiting for your quote',
                  value: rows.filter((r) => r.accepts_quotes && r.my_status === 'invited').length,
                },
                { label: 'Quoted', value: rows.filter((r) => r.my_status === 'quoted').length },
                { label: 'Won', value: rows.filter((r) => r.result === 'won').length },
              ]}
            />
            {rows.length ? (
              <Table
                label="Requests"
                rows={rows}
                rowKey={(r) => r.id}
                columns={[
                  {
                    header: 'Request',
                    cell: (r) => (
                      <>
                        <Link className="font-medium text-indigo underline" to={`/supplier/rfqs/${r.id}`}>
                          {r.title}
                        </Link>
                        <p className="text-sm text-muted">{r.buyer_company}</p>
                      </>
                    ),
                  },
                  { header: 'Quantity', number: true, cell: (r) => r.quantity.toLocaleString('en-IN') },
                  { header: 'Needed in', cell: (r) => days(r.required_days) },
                  {
                    header: 'Deadline',
                    cell: (r) => <span className="whitespace-nowrap">{dateTime(r.deadline_at)}</span>,
                  },
                  { header: 'State', cell: (r) => <StatusBadge status={r.status} /> },
                  { header: 'You', cell: (r) => <StatusBadge status={r.my_status} /> },
                  { header: 'Result', cell: (r) => (r.result ? words(r.result) : '') },
                ]}
              />
            ) : (
              <Empty title="No requests yet">Companies can invite you when they need a quotation.</Empty>
            )}
          </>
        )}
      </Query>
    </>
  )
}

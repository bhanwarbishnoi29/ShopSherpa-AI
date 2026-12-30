import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { checkoutApi } from '../../api/checkout'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Empty, LinkButton, PageHeader, Section } from '../../components/ui'
import type { Quote } from '../../types'
import { dateTime, money } from '../../utils/format'

const waits = (q: Quote) => ['open', 'approved', 'payment_pending'].includes(q.status)

export function QuotesPage() {
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: ['quotes', page],
    queryFn: () => checkoutApi.quotes(page),
    refetchInterval: 10_000,
  })
  return (
    <>
      <PageHeader title="Approvals">
        Purchases that wait for your decision. The price and the stock are held for 15 minutes.
      </PageHeader>
      <Query query={query}>
        {(data) => {
          const waiting = data.items.filter(waits)
          return (
            <>
              {waiting.length ? (
                <ul className="mb-10 space-y-3">
                  {waiting.map((q) => (
                    <li
                      key={q.id}
                      className="flex flex-wrap items-center justify-between gap-4 rounded border border-line bg-white p-5"
                    >
                      <div>
                        <h3>{q.lines.map((l) => `${l.quantity} × ${l.title}`).join(', ')}</h3>
                        <p className="amount">
                          {money(q.total_paise)} from {q.merchant_name}
                          {q.agent && `, asked by ${q.agent.name}`}
                        </p>
                      </div>
                      <LinkButton to={`/approve/${q.id}`}>Decide</LinkButton>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="mb-10">
                  <Empty title="Nothing is waiting for you">
                    <LinkButton to="/">Find offers</LinkButton>
                  </Empty>
                </div>
              )}
              {data.items.length > waiting.length && (
                <Section title="Earlier">
                  <Table
                    label="Earlier quotes"
                    rows={data.items.filter((q) => !waits(q))}
                    rowKey={(q) => q.id}
                    columns={[
                      {
                        header: 'Quote',
                        cell: (q) => (
                          <Link className="text-indigo underline" to={`/approve/${q.id}`}>
                            {q.quote_no}
                          </Link>
                        ),
                      },
                      { header: 'Item', cell: (q) => q.lines[0].title },
                      { header: 'Prepared by', cell: (q) => q.agent?.name ?? 'You' },
                      { header: 'Total', number: true, cell: (q) => money(q.total_paise) },
                      { header: 'Result', cell: (q) => <StatusBadge status={q.status} /> },
                      { header: 'Created', cell: (q) => dateTime(q.created_at) },
                    ]}
                  />
                </Section>
              )}
              <Pager data={data} onPage={setPage} />
            </>
          )
        }}
      </Query>
    </>
  )
}

import { useQuery } from '@tanstack/react-query'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { Table } from '../../components/Table'
import { Badge, Empty, Section } from '../../components/ui'
import { dateTime, words } from '../../utils/format'

export function ActivityTable() {
  const query = useQuery({
    queryKey: ['agent-activity'],
    queryFn: operationsApi.activity,
    refetchInterval: 15_000,
  })
  return (
    <Section title="Agent calls in the last 24 hours">
      <Query query={query}>
        {(rows) =>
          rows.length ? (
            <Table
              label="Agent activity"
              rows={rows}
              rowKey={(r) => r.app_id}
              columns={[
                {
                  header: 'Agent',
                  cell: (r) => (
                    <>
                      <b>{r.agent_name}</b>
                      <p className="text-sm text-muted">last call {dateTime(r.last_call_at)}</p>
                    </>
                  ),
                },
                { header: 'Buyers', number: true, cell: (r) => r.buyers },
                { header: 'Calls', number: true, cell: (r) => r.calls },
                {
                  header: 'Refused',
                  number: true,
                  cell: (r) => (
                    <span className={r.refused_pct > 50 ? 'text-brick' : ''}>{r.refused_pct}%</span>
                  ),
                },
                {
                  header: 'Quotes to orders',
                  number: true,
                  cell: (r) =>
                    r.quotes_to_orders_pct == null
                      ? 'No quotes'
                      : `${r.quotes_to_orders_pct}% of ${r.quotes}`,
                },
                {
                  header: 'Why refused',
                  cell: (r) =>
                    Object.entries(r.top_reasons)
                      .map(([k, n]) => `${words(k.toLowerCase())} ${n}`)
                      .join(', '),
                },
                {
                  header: 'Warnings',
                  cell: (r) =>
                    r.flags.map((f) => (
                      <p key={f}>
                        <Badge tone="bad">{f}</Badge>
                      </p>
                    )),
                },
              ]}
            />
          ) : (
            <Empty title="No agent calls">Calls from connected agents appear here.</Empty>
          )
        }
      </Query>
    </Section>
  )
}

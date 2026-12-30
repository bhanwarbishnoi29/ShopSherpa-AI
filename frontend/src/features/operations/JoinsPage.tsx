import { useQuery } from '@tanstack/react-query'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { Table } from '../../components/Table'
import { Badge, Button, Empty, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Join, JoinSide } from '../../types'
import { words } from '../../utils/format'

export function JoinsPage() {
  const joins = useQuery({ queryKey: ['joins'], queryFn: operationsApi.joins, refetchInterval: 20_000 })
  const corrections = useQuery({ queryKey: ['corrections'], queryFn: operationsApi.corrections })
  const decide = useAction(
    (v: { id: string; decision: 'accept' | 'reject' }) => operationsApi.decideCorrection(v.id, v.decision),
    { success: (c) => `Correction ${c.status}` },
  )
  return (
    <>
      <PageHeader title="Product joins">
        Two descriptions, maybe one product. 90 points or more are joined automatically, below 70 it is a new
        product. In between, a person decides.
      </PageHeader>
      <Section>
        <Query query={joins}>
          {(rows) =>
            rows.length ? (
              <>
                {rows.map((j) => (
                  <JoinCard key={j.id} join={j} />
                ))}
              </>
            ) : (
              <Empty title="Queue is empty">Rows with 70 to 89 points appear here.</Empty>
            )
          }
        </Query>
      </Section>
      <Section title="Corrections from merchants">
        <Query query={corrections}>
          {(rows) =>
            rows.length ? (
              <Table
                label="Corrections"
                rows={rows}
                rowKey={(c) => c.id}
                columns={[
                  { header: 'Product', cell: (c) => c.product_name },
                  { header: 'Fact', cell: (c) => words(c.field) },
                  { header: 'Now', cell: (c) => c.old_value || 'Not given' },
                  { header: 'Proposed', cell: (c) => <b>{c.new_value}</b> },
                  { header: 'Reason', cell: (c) => `${c.merchant_name}: ${c.reason}` },
                  {
                    header: 'Decision',
                    cell: (c) => (
                      <div className="flex gap-2">
                        <Button onClick={() => decide.mutate({ id: c.id, decision: 'accept' })}>
                          Accept
                        </Button>
                        <Button
                          look="secondary"
                          onClick={() => decide.mutate({ id: c.id, decision: 'reject' })}
                        >
                          Reject
                        </Button>
                      </div>
                    ),
                  },
                ]}
              />
            ) : (
              <Empty title="No corrections" />
            )
          }
        </Query>
      </Section>
    </>
  )
}

function JoinCard({ join: j }: { join: Join }) {
  const decide = useAction((d: 'join' | 'separate') => operationsApi.decideJoin(j.id, d, ''), {
    success: (r) =>
      r.status === 'joined' ? 'Joined: one product, one more offer' : 'Saved as a separate product',
  })
  const names = [...new Set([...Object.keys(j.row.attributes), ...Object.keys(j.known.attributes)])]
  const rows: [string, (s: JoinSide) => string][] = [
    ['Title', (s) => s.title],
    ['Brand', (s) => s.brand],
    ['Model', (s) => s.model],
    ['Variant', (s) => s.variant],
    ...names.map((n): [string, (s: JoinSide) => string] => [
      words(n),
      (s) => String(s.attributes[n] ?? 'not given'),
    ]),
  ]
  return (
    <Panel className="mb-4">
      <p className="mb-3">
        <b className="font-display text-2xl">{j.points} points</b>:{' '}
        {Object.entries(j.parts)
          .map(([k, v]) => `${k} ${v}`)
          .join(', ')}
      </p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[32rem] border-collapse text-left">
          <thead>
            <tr className="border-b-2 border-indigo">
              <th className="w-28 py-2" />
              <th className="py-2 pr-4">New row from {j.merchant_name}</th>
              <th className="py-2 pr-4">In the catalogue</th>
              <th className="w-28 py-2" />
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, value]) => {
              const same = value(j.row).toLowerCase() === value(j.known).toLowerCase()
              return (
                <tr key={label} className="border-b border-line align-top">
                  <th scope="row" className="py-1.5 font-normal text-muted">
                    {label}
                  </th>
                  <td className="py-1.5 pr-4">{value(j.row)}</td>
                  <td className="py-1.5 pr-4">{value(j.known)}</td>
                  <td className="py-1.5">{!same && <Badge tone="warn">Different</Badge>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="mt-4 flex flex-wrap gap-3">
        <Button busy={decide.isPending} onClick={() => decide.mutate('join')}>
          Same product, join
        </Button>
        <Button look="secondary" disabled={decide.isPending} onClick={() => decide.mutate('separate')}>
          Different product
        </Button>
      </div>
    </Panel>
  )
}

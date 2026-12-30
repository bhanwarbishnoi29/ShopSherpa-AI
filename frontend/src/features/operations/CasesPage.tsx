import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { Table } from '../../components/Table'
import { Badge, Button, Empty, PageHeader, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Case } from '../../types'
import { dateTime, words } from '../../utils/format'

export function CasesPage() {
  const [status, setStatus] = useState<'open' | 'closed'>('open')
  const [closing, setClosing] = useState<Case | null>(null)
  const query = useQuery({ queryKey: ['cases', status], queryFn: () => operationsApi.cases(status) })
  const close = useAction((note: string) => operationsApi.closeCase(closing!.id, note), {
    success: 'Case closed',
    onSuccess: () => setClosing(null),
  })
  const image = useAction(
    (v: { id: string; decision: 'keep' | 'remove' }) => operationsApi.decideImage(v.id, v.decision),
    { success: 'Saved' },
  )
  return (
    <>
      <PageHeader title="Disputes">
        Questions from buyers, payments that do not match, repeated GST numbers, reported pictures.
      </PageHeader>
      <div className="mb-4 w-48">
        <Select label="Show" value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
          <option value="open">Open</option>
          <option value="closed">Closed</option>
        </Select>
      </div>
      <Query query={query}>
        {(rows) =>
          rows.length ? (
            <Table
              label="Cases"
              rows={rows}
              rowKey={(c) => c.id}
              columns={[
                {
                  header: 'Case',
                  cell: (c) => (
                    <>
                      <b>{c.title}</b>
                      <p>{c.details}</p>
                      {c.closing_note && <p className="text-muted">Answer: {c.closing_note}</p>}
                    </>
                  ),
                },
                { header: 'Type', cell: (c) => <Badge>{words(c.kind)}</Badge> },
                {
                  header: 'Since',
                  cell: (c) => <span className="whitespace-nowrap">{dateTime(c.created_at)}</span>,
                },
                {
                  header: 'Action',
                  cell: (c) =>
                    c.status === 'closed' ? null : c.kind === 'image_report' ? (
                      <div className="flex gap-2">
                        <Button onClick={() => image.mutate({ id: c.product_id!, decision: 'remove' })}>
                          Remove picture
                        </Button>
                        <Button
                          look="secondary"
                          onClick={() => image.mutate({ id: c.product_id!, decision: 'keep' })}
                        >
                          Keep picture
                        </Button>
                      </div>
                    ) : (
                      <Button onClick={() => setClosing(c)}>
                        {c.order_id ? 'Answer and close' : 'Close'}
                      </Button>
                    ),
                },
              ]}
            />
          ) : (
            <Empty title="Queue is empty" />
          )
        }
      </Query>
      {closing && (
        <ReasonDialog
          title={closing.title}
          text={closing.order_id ? 'The buyer gets this answer as a message.' : 'What did you find and do?'}
          label="Note"
          confirm="Close case"
          minimum={3}
          busy={close.isPending}
          onConfirm={close.mutate}
          onClose={() => setClosing(null)}
        />
      )}
    </>
  )
}

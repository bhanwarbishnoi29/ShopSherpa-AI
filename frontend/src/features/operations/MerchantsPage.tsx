import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { fileUrl } from '../../api/client'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Badge, Button, Empty, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { MerchantReview } from '../../types'
import { day } from '../../utils/format'

type Decision = 'active' | 'send_back' | 'closed'

export function MerchantsPage() {
  const query = useQuery({ queryKey: ['review-merchants'], queryFn: operationsApi.merchants })
  const [asking, setAsking] = useState<{ merchant: MerchantReview; decision: Decision } | null>(null)
  const set = useAction(
    (v: { id: string; decision: Decision; note: string }) =>
      operationsApi.setMerchant(v.id, v.decision, v.note),
    { success: 'Saved. The merchant gets a message', onSuccess: () => setAsking(null) },
  )
  return (
    <>
      <PageHeader title="Merchants">
        Offers are visible to buyers only while the merchant is active.
      </PageHeader>
      <Query query={query}>
        {(rows) => {
          const waiting = rows.filter((m) => m.status === 'under_review')
          return (
            <>
              <Section title="To review">
                {waiting.length ? (
                  waiting.map((m) => (
                    <Panel key={m.id} className="mb-4">
                      <div className="flex flex-wrap items-start justify-between gap-4">
                        <div>
                          <h3>{m.display_name}</h3>
                          <p>
                            {m.legal_name}, GST {m.gstin ?? 'not given'}
                          </p>
                          <p className="text-muted">
                            {m.address}, {m.city}
                          </p>
                          {m.documents.map((d) => (
                            <a
                              key={d.file_id}
                              className="mr-4 text-indigo underline"
                              href={fileUrl(`/files/${d.file_id}`)}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {d.title}
                            </a>
                          ))}
                          <p className="mt-2 flex flex-wrap gap-2">
                            {m.review_flags.map((f) => (
                              <Badge key={f} tone="warn">
                                {f}
                              </Badge>
                            ))}
                          </p>
                        </div>
                        <div className="flex gap-2">
                          <Button
                            busy={set.isPending}
                            onClick={() => set.mutate({ id: m.id, decision: 'active', note: '' })}
                          >
                            Approve
                          </Button>
                          <Button
                            look="secondary"
                            onClick={() => setAsking({ merchant: m, decision: 'send_back' })}
                          >
                            Send back
                          </Button>
                        </div>
                      </div>
                    </Panel>
                  ))
                ) : (
                  <Empty title="Queue is empty" />
                )}
              </Section>
              <Section title="All merchants">
                <Table
                  label="Merchants"
                  rows={rows}
                  rowKey={(m) => m.id}
                  columns={[
                    { header: 'Shop', cell: (m) => m.display_name },
                    { header: 'City', cell: (m) => m.city ?? 'Not given' },
                    { header: 'Sells to companies', cell: (m) => (m.supplies_b2b ? 'Yes' : 'No') },
                    { header: 'Joined', cell: (m) => day(m.created_at) },
                    { header: 'Status', cell: (m) => <StatusBadge status={m.status} /> },
                    {
                      header: 'Action',
                      cell: (m) =>
                        m.status === 'active' || m.status === 'paused' ? (
                          <Button
                            look="danger"
                            onClick={() => setAsking({ merchant: m, decision: 'closed' })}
                          >
                            Close shop
                          </Button>
                        ) : (
                          m.status === 'closed' && (
                            <Button
                              look="secondary"
                              onClick={() => set.mutate({ id: m.id, decision: 'active', note: '' })}
                            >
                              Open again
                            </Button>
                          )
                        ),
                    },
                  ]}
                />
              </Section>
            </>
          )
        }}
      </Query>
      {asking && (
        <ReasonDialog
          title={
            asking.decision === 'closed' ? `Close ${asking.merchant.display_name}?` : 'Send the details back'
          }
          text="The merchant reads this note."
          label="Note"
          confirm={asking.decision === 'closed' ? 'Close shop' : 'Send back'}
          busy={set.isPending}
          onConfirm={(note) => set.mutate({ id: asking.merchant.id, decision: asking.decision, note })}
          onClose={() => setAsking(null)}
        />
      )}
    </>
  )
}

import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Button, PageHeader, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { AgentReview } from '../../types'
import { ActivityTable } from './ActivityTable'

export function AgentsReviewPage() {
  const query = useQuery({ queryKey: ['review-agents'], queryFn: operationsApi.agents })
  const [asking, setAsking] = useState<{ agent: AgentReview; status: 'paused' | 'stopped' } | null>(null)
  const set = useAction(
    (v: { id: string; status: 'approved' | 'paused' | 'stopped'; note: string }) =>
      operationsApi.setAgent(v.id, v.status, v.note),
    {
      success: (a) =>
        a.status === 'approved' ? `${a.name} may be connected` : `${a.name} ${a.status} for all buyers`,
      onSuccess: () => setAsking(null),
    },
  )
  return (
    <>
      <PageHeader title="Agents">
        Pausing blocks every call at once and can be undone. Stopping is final. Buyers see your note.
      </PageHeader>
      <ActivityTable />
      <Section title="Registered agents">
        <Query query={query}>
          {(rows) => (
            <Table
              label="Agents"
              rows={rows}
              rowKey={(a) => a.id}
              columns={[
                {
                  header: 'Agent',
                  cell: (a) => (
                    <>
                      <b>{a.name}</b>
                      <p>{a.description}</p>
                      <p className="break-all text-sm text-muted">
                        Returns to {a.redirect_uri}.{' '}
                        <a className="underline" href={a.privacy_url} target="_blank" rel="noreferrer">
                          Privacy page
                        </a>
                      </p>
                    </>
                  ),
                },
                {
                  header: 'Developer',
                  cell: (a) => (
                    <>
                      {a.developer}
                      <p className="text-sm text-muted">{a.contact_email}</p>
                    </>
                  ),
                },
                {
                  header: 'Status',
                  cell: (a) => (
                    <>
                      <StatusBadge status={a.status} />
                      {a.status_note && <p className="text-sm text-muted">{a.status_note}</p>}
                    </>
                  ),
                },
                {
                  header: 'Action',
                  cell: (a) => (
                    <div className="flex flex-col items-start gap-2">
                      {(a.status === 'pending' || a.status === 'paused') && (
                        <Button
                          disabled={set.isPending}
                          onClick={() => set.mutate({ id: a.id, status: 'approved', note: '' })}
                        >
                          {a.status === 'paused' ? 'Continue' : 'Approve'}
                        </Button>
                      )}
                      {a.status === 'approved' && (
                        <Button look="secondary" onClick={() => setAsking({ agent: a, status: 'paused' })}>
                          Pause
                        </Button>
                      )}
                      {a.status !== 'stopped' && (
                        <Button look="danger" onClick={() => setAsking({ agent: a, status: 'stopped' })}>
                          Stop
                        </Button>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          )}
        </Query>
      </Section>
      {asking && (
        <ReasonDialog
          title={`${asking.status === 'stopped' ? 'Stop' : 'Pause'} ${asking.agent.name} for all buyers?`}
          text={
            asking.status === 'stopped'
              ? 'Its open quotes are cancelled. This cannot be undone.'
              : 'It gets no answers until you let it continue.'
          }
          label="Note for the buyers"
          confirm={asking.status === 'stopped' ? 'Stop agent' : 'Pause agent'}
          busy={set.isPending}
          onConfirm={(note) => set.mutate({ id: asking.agent.id, status: asking.status, note })}
          onClose={() => setAsking(null)}
        />
      )}
    </>
  )
}

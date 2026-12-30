import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router'
import { agentsApi } from '../../api/agents'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Button, Empty, LinkButton, PageHeader } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { dateTime, words } from '../../utils/format'

/** Everything the agent did, also what was refused and why. */
export function AgentPage() {
  const { id = '' } = useParams()
  const [page, setPage] = useState(1)
  const calls = useQuery({
    queryKey: ['agent-calls', id, page],
    queryFn: () => agentsApi.calls(id, page),
    refetchInterval: 5000,
  })
  const save = useAction(() => agentsApi.exportCalls(id))
  return (
    <>
      <PageHeader
        title="Agent activity"
        actions={
          <>
            <LinkButton look="secondary" to="/agents">
              My agents
            </LinkButton>
            <Button look="secondary" busy={save.isPending} onClick={() => save.mutate()}>
              Download as CSV
            </Button>
          </>
        }
      >
        Every call, with the purpose that the agent gave and our answer.
      </PageHeader>
      <Query query={calls}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Agent calls"
                rows={data.items}
                rowKey={(c) => c.id}
                columns={[
                  {
                    header: 'Time',
                    cell: (c) => <span className="whitespace-nowrap">{dateTime(c.created_at)}</span>,
                  },
                  { header: 'Action', cell: (c) => words(c.tool) },
                  { header: 'Purpose', cell: (c) => <span className="break-words">{c.purpose}</span> },
                  { header: 'Result', cell: (c) => <StatusBadge status={c.outcome} /> },
                  { header: 'Reason', cell: (c) => c.refusal_reason ?? '' },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No activity yet">
              Each call appears here, also the refused ones with the reason.
            </Empty>
          )
        }
      </Query>
    </>
  )
}

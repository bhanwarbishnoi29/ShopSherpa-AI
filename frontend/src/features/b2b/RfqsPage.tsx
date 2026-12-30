import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { buyingApi } from '../../api/b2b'
import { Query } from '../../components/Query'
import { Pager } from '../../components/Table'
import { LinkButton, PageHeader, Select } from '../../components/ui'
import { words } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'
import { RfqTable } from './RfqTable'

const STATES = ['draft', 'open', 'closed', 'awaiting_approval', 'approved', 'rejected', 'ordered']

export function RfqsPage() {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const query = useQuery({
    queryKey: ['rfqs', page, status],
    queryFn: () => buyingApi.rfqs(page, status || undefined),
  })
  return (
    <>
      <PageHeader
        title="Requests for quotation"
        actions={user?.role === 'requester' && <LinkButton to="/business/rfqs/new">New request</LinkButton>}
      >
        Describe what you need, invite suppliers, and compare their sealed quotes.
      </PageHeader>
      <div className="mb-4 w-64">
        <Select
          label="Status"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value)
            setPage(1)
          }}
        >
          <option value="">All</option>
          {STATES.map((s) => (
            <option key={s} value={s}>
              {words(s)}
            </option>
          ))}
        </Select>
      </div>
      <Query query={query}>
        {(data) => (
          <>
            <RfqTable rfqs={data.items} empty="No requests yet" />
            <Pager data={data} onPage={setPage} />
          </>
        )}
      </Query>
    </>
  )
}

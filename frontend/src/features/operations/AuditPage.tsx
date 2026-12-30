import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { Pager } from '../../components/Table'
import { Empty, PageHeader, Select } from '../../components/ui'
import { AuditTable } from './AuditTable'

const GROUPS = [
  ['', 'Everything'],
  ['order', 'Orders'],
  ['payment', 'Payments'],
  ['approval', 'Approvals'],
  ['quote', 'Quotes'],
  ['agent', 'Agents'],
  ['rfq', 'RFQs'],
  ['award', 'Awards'],
  ['purchase_order', 'Purchase orders'],
  ['feed', 'Feeds'],
  ['merchant', 'Merchants'],
  ['user', 'Users'],
]

export function AuditPage() {
  const [page, setPage] = useState(1)
  const [action, setAction] = useState('')
  const query = useQuery({
    queryKey: ['audit-all', page, action],
    queryFn: () => operationsApi.audit(page, action),
  })
  return (
    <>
      <PageHeader title="Audit history">
        All organizations. The database refuses changes to this table.
      </PageHeader>
      <div className="mb-4 w-60">
        <Select
          label="Show"
          value={action}
          onChange={(e) => {
            setAction(e.target.value)
            setPage(1)
          }}
        >
          {GROUPS.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </Select>
      </div>
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <AuditTable events={data.items} organizations />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No entries of this kind" />
          )
        }
      </Query>
    </>
  )
}

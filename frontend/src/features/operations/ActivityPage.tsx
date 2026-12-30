import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { operationsApi } from '../../api/operations'
import { Query } from '../../components/Query'
import { Pager } from '../../components/Table'
import { Empty, PageHeader } from '../../components/ui'
import { AuditTable } from './AuditTable'

export function ActivityPage() {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['audit', page], queryFn: () => operationsApi.myAudit(page) })
  return (
    <>
      <PageHeader title="History">
        Every important action in your account. Entries cannot be changed or deleted.
      </PageHeader>
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <AuditTable events={data.items} />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="Nothing yet">Quotes, approvals, payments and changes appear here.</Empty>
          )
        }
      </Query>
    </>
  )
}

import { useQuery } from '@tanstack/react-query'
import { buyingApi } from '../../api/b2b'
import { Figures } from '../../components/Figures'
import { Query } from '../../components/Query'
import { LinkButton, PageHeader, Section } from '../../components/ui'
import { money } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'
import { RfqTable } from './RfqTable'

export function BusinessDashboardPage() {
  const { user } = useAuth()
  const approver = user?.role === 'approver'
  const waiting = useQuery({
    queryKey: ['rfqs', 1, 'awaiting_approval'],
    queryFn: () => buyingApi.rfqs(1, 'awaiting_approval'),
  })
  const open = useQuery({ queryKey: ['rfqs', 1, 'open'], queryFn: () => buyingApi.rfqs(1, 'open') })
  const closed = useQuery({ queryKey: ['rfqs', 1, 'closed'], queryFn: () => buyingApi.rfqs(1, 'closed') })
  const orders = useQuery({ queryKey: ['pos', 1], queryFn: () => buyingApi.orders() })
  return (
    <>
      <PageHeader
        title={user?.organization_name ?? 'Business buying'}
        actions={!approver && <LinkButton to="/business/rfqs/new">New request for quotation</LinkButton>}
      >
        {approver
          ? 'You approve purchases that are above the requester’s own limit.'
          : `You can order up to ${money(user?.spending_limit_paise)} without a second person.`}
      </PageHeader>
      <Figures
        items={[
          {
            label: 'Waiting for approval',
            value: waiting.data?.total ?? '…',
            alert: approver && !!waiting.data?.total,
          },
          { label: 'Waiting for suppliers', value: open.data?.total ?? '…' },
          { label: 'Ready to compare', value: closed.data?.total ?? '…' },
          { label: 'Purchase orders', value: orders.data?.total ?? '…', to: '/business/orders' },
        ]}
      />
      <Section title={approver ? 'Waiting for your approval' : 'Ready to compare'}>
        <Query query={approver ? waiting : closed}>
          {(data) => (
            <RfqTable
              rfqs={data.items}
              empty={approver ? 'No purchase is waiting' : 'No finished requests'}
            />
          )}
        </Query>
      </Section>
      {!approver && (
        <Section title="Waiting for suppliers">
          <Query query={open}>{(data) => <RfqTable rfqs={data.items} empty="No open requests" />}</Query>
        </Section>
      )}
    </>
  )
}

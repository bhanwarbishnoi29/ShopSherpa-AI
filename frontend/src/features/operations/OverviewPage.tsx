import { useQuery } from '@tanstack/react-query'
import { operationsApi } from '../../api/operations'
import { type Figure, Figures } from '../../components/Figures'
import { Query } from '../../components/Query'
import { PageHeader } from '../../components/ui'
import { money } from '../../utils/format'
import { ActivityTable } from './ActivityTable'

const queue = (label: string, value: number, to: string): Figure => ({ label, value, to, alert: value > 0 })

export function OverviewPage() {
  const query = useQuery({
    queryKey: ['operations'],
    queryFn: operationsApi.summary,
    refetchInterval: 15_000,
  })
  return (
    <>
      <PageHeader title="Platform overview" />
      <Query query={query}>
        {(s) => (
          <>
            <Figures
              items={[
                queue('Merchants to review', s.merchants_waiting, '/operations/merchants'),
                queue('Product joins to decide', s.joins_waiting, '/operations/joins'),
                queue('Corrections to decide', s.corrections_waiting, '/operations/joins'),
                queue('Agents to review', s.agents_waiting, '/operations/agents'),
                queue('Open cases', s.open_cases, '/operations/cases'),
                { label: 'Orders, 24 hours', value: s.orders_24h },
                { label: 'Stopped feeds, 24 hours', value: s.failed_feeds_24h },
                { label: 'Agent calls, 24 hours', value: s.agent_calls_24h },
                { label: 'AI cost, 24 hours', value: money(Math.round(s.ai_cost_today_paise)) },
              ]}
            />
            <ActivityTable />
          </>
        )}
      </Query>
    </>
  )
}

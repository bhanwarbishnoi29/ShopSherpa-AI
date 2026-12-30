import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { merchantApi } from '../../api/merchant'
import { Figures } from '../../components/Figures'
import { Query } from '../../components/Query'
import { Empty, LinkButton, Notice, PageHeader, Panel, Section } from '../../components/ui'
import type { Reliability } from '../../types'
import { money, plural } from '../../utils/format'
import { ConfirmStock } from './ConfirmStock'
import { OrderList } from './OrderList'

const WAITING: Record<string, string> = {
  registered: 'Add your business details, so that ShopSherpa can check them',
  details_complete: 'Your details are complete. Send them for the review',
  under_review: 'ShopSherpa is checking your business details',
  paused: 'Your shop is paused. Buyers do not see your offers',
  closed: 'Your shop is closed',
}

/** What to do first, and what happened. */
export function DashboardPage() {
  const query = useQuery({
    queryKey: ['merchant-dashboard'],
    queryFn: merchantApi.dashboard,
    refetchInterval: 15_000,
  })
  return (
    <>
      <PageHeader title="Tasks" actions={<ConfirmStock />} />
      <Query query={query}>
        {(d) => (
          <>
            {d.merchant_status !== 'active' && (
              <div className="mb-6">
                <Notice tone="warn" title={WAITING[d.merchant_status]}>
                  <LinkButton className="mt-3" look="secondary" to="/merchant/profile">
                    Open settings
                  </LinkButton>
                </Notice>
              </div>
            )}
            <Section title="Do this first">
              {d.tasks.length ? (
                <ul className="divide-y divide-line rounded border border-line bg-white">
                  {d.tasks.map((t) => (
                    <li key={t.title}>
                      <Link
                        to={t.link}
                        className={`flex min-h-14 items-center justify-between gap-4 px-5 py-2 font-medium hover:bg-indigo-soft ${t.urgent ? 'text-brick' : 'text-indigo'}`}
                      >
                        <span className="underline underline-offset-4">{t.title}</span>
                        {t.urgent && <span className="text-sm">Urgent</span>}
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title="Everything is done">New orders and returns appear here.</Empty>
              )}
            </Section>
            <OrderList title="New orders" filters={{ status: 'ordered' }} />
            <Figures
              items={[
                {
                  label: `Sales in 30 days, ${plural(d.orders_30_days, 'order')}`,
                  value: money(d.sales_30_days_paise),
                },
                { label: 'Active offers', value: d.active_offers, to: '/merchant/offers' },
                {
                  label: 'Hidden, stock too old',
                  value: d.hidden_offers,
                  to: '/merchant/offers',
                  alert: d.hidden_offers > 0,
                },
                {
                  label: 'Average data quality',
                  value: `${d.average_quality} of 100`,
                  to: '/merchant/products',
                },
              ]}
            />
            <Section title="Reliability">
              <ReliabilityPanel r={d.reliability} />
            </Section>
          </>
        )}
      </Query>
    </>
  )
}

/** The merchant sees how the score was made, not only the number. */
function ReliabilityPanel({ r }: { r: Reliability }) {
  if (r.is_new)
    return (
      <Panel>
        Buyers see “New seller” until you have 20 finished orders. You have {r.orders}. For the ranking you
        count as 80 until then.
      </Panel>
    )
  return (
    <Panel>
      <dl className="amount max-w-md">
        {[
          ['Start', 100],
          [`Cancelled by you, ${r.cancelled_pct}% × 3`, r.cancelled_effect],
          [`Late, ${r.late_pct}% × 2`, r.late_effect],
        ].map(([label, value]) => (
          <div key={label} className="flex justify-between gap-6 border-b border-line py-1.5">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
        <div className="flex justify-between gap-6 pt-2 font-display text-xl font-semibold">
          <dt>Your score</dt>
          <dd>{r.score}</dd>
        </div>
      </dl>
      <p className="mt-2 text-sm text-muted">From {r.orders} orders.</p>
    </Panel>
  )
}

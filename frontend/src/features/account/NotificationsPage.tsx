import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Link } from 'react-router'
import { accountApi } from '../../api/auth'
import { Query } from '../../components/Query'
import { Empty, PageHeader } from '../../components/ui'
import { dateTime } from '../../utils/format'

export function NotificationsPage() {
  const queries = useQueryClient()
  const query = useQuery({ queryKey: ['notifications'], queryFn: accountApi.notifications })
  // They stay marked as new on this visit and count as read from the next one.
  useEffect(
    () => () =>
      void accountApi.readAll().then(() => queries.invalidateQueries({ queryKey: ['notifications'] })),
    [queries],
  )
  return (
    <>
      <PageHeader title="Messages" />
      <Query query={query}>
        {({ items }) =>
          items.length ? (
            <ul className="divide-y divide-line rounded border border-line bg-white">
              {items.map((n) => (
                <li
                  key={n.id}
                  className={`px-5 py-4 ${n.read_at ? '' : 'shadow-[inset_4px_0_0_var(--color-indigo)]'}`}
                >
                  <p className={n.read_at ? '' : 'font-medium'}>
                    {n.link ? (
                      <Link className="text-indigo underline underline-offset-4" to={n.link}>
                        {n.title}
                      </Link>
                    ) : (
                      n.title
                    )}
                  </p>
                  {n.body && <p>{n.body}</p>}
                  <p className="text-sm text-muted">{dateTime(n.created_at)}</p>
                </li>
              ))}
            </ul>
          ) : (
            <Empty title="No messages yet">Approvals, orders, refunds and reports appear here.</Empty>
          )
        }
      </Query>
    </>
  )
}

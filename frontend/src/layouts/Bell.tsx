import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { accountApi } from '../api/auth'

/** Messages: approvals, orders, refunds, feeds. Checked every 15 seconds. */
export function Bell() {
  const { data } = useQuery({
    queryKey: ['notifications'],
    queryFn: accountApi.notifications,
    refetchInterval: 15_000,
  })
  return (
    <Link
      to="/notifications"
      className="flex min-h-11 shrink-0 items-center gap-1.5 whitespace-nowrap text-indigo underline underline-offset-4"
    >
      Messages
      {!!data?.unread && (
        <span className="amount rounded-full bg-brick px-2 text-sm font-medium text-white no-underline">
          {data.unread}
          <span className="sr-only"> unread</span>
        </span>
      )}
    </Link>
  )
}

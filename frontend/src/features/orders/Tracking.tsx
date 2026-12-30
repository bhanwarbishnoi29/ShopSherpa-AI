import type { Order } from '../../types'
import { dateTime, words } from '../../utils/format'

/** The history is sorted by the time when something happened, not by the time when we heard about it. */
export function Tracking({ order }: { order: Order }) {
  const events = [...order.events].sort((a, b) => Date.parse(a.event_at) - Date.parse(b.event_at))
  const ended = ['cancelled', 'returned', 'delivered'].includes(order.status)
  const seen = new Set(events.map((e) => e.status))
  const ahead = ended ? [] : ['accepted', 'packed', 'shipped', 'delivered'].filter((s) => !seen.has(s))
  return (
    <ol>
      {events.map((e, i) => (
        <Step key={i} title={words(e.status)} done last={i === events.length - 1 && !ahead.length}>
          {dateTime(e.event_at)}
          {e.note && `. ${e.note}`}
          {e.tracking_ref && `. Tracking ${e.tracking_ref}`}
        </Step>
      ))}
      {ahead.map((s, i) => (
        <Step key={s} title={words(s)} last={i === ahead.length - 1} />
      ))}
    </ol>
  )
}

function Step({
  title,
  done,
  last,
  children,
}: {
  title: string
  done?: boolean
  last: boolean
  children?: React.ReactNode
}) {
  return (
    <li className="relative flex gap-4 pb-5 last:pb-0">
      {!last && (
        <span className={`absolute left-[7px] top-5 h-full w-0.5 ${done ? 'bg-indigo' : 'bg-line'}`} />
      )}
      <span
        className={`relative mt-1 size-4 shrink-0 rounded-full border-2 ${done ? 'border-indigo bg-indigo' : 'border-[#a9b0cd] bg-white'}`}
      />
      <div>
        <p className={done ? 'font-medium' : 'text-muted'}>{title}</p>
        {children && <p className="text-sm text-muted">{children}</p>}
      </div>
    </li>
  )
}

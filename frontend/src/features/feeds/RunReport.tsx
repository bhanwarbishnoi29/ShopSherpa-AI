import { feedsApi } from '../../api/feeds'
import { Button, Notice } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { FeedRunDetail } from '../../types'
import { plural } from '../../utils/format'

/** Rows as one bar, then the errors grouped by reason. */
export function RunReport({ run }: { run: FeedRunDetail }) {
  const save = useAction(() => feedsApi.errorReport(run.feed_id, run.id))
  const groups = new Map<string, FeedRunDetail['errors']>()
  run.errors.forEach((e) => groups.set(e.reason, [...(groups.get(e.reason) ?? []), e]))
  const tone = run.status === 'blocked' ? 'bad' : run.rejected_rows ? 'warn' : 'good'
  return (
    <div className="space-y-4">
      <Notice tone={tone} title={run.status === 'blocked' ? `Stopped. ${run.message}` : run.message} />
      <RunBar run={run} />
      {groups.size > 0 && (
        <>
          <ul className="divide-y divide-line rounded border border-line bg-white">
            {[...groups]
              .sort((a, b) => b[1].length - a[1].length)
              .map(([reason, rows]) => (
                <li key={reason}>
                  <details className="px-5 py-3" open={groups.size === 1}>
                    <summary className="cursor-pointer">
                      <b>{reason.charAt(0).toUpperCase() + reason.slice(1)}</b> ({plural(rows.length, 'row')})
                    </summary>
                    <ul className="mt-2">
                      {rows.slice(0, 20).map((e) => (
                        <li key={e.row_number + e.field}>
                          Row {e.row_number}
                          {e.sku && `, ${e.sku}`}: {e.reason}
                        </li>
                      ))}
                      {rows.length > 20 && (
                        <li className="text-muted">and {rows.length - 20} more in the file</li>
                      )}
                    </ul>
                  </details>
                </li>
              ))}
          </ul>
          <Button look="secondary" busy={save.isPending} onClick={() => save.mutate()}>
            Download the wrong rows with reasons
          </Button>
        </>
      )}
    </div>
  )
}

export function RunBar({
  run,
}: {
  run: Pick<FeedRunDetail, 'total_rows' | 'accepted_rows' | 'rejected_rows' | 'changed_offers' | 'mode'>
}) {
  const same = Math.max(0, run.accepted_rows - run.changed_offers)
  const parts: [string, string, number][] =
    run.mode === 'test'
      ? [
          ['accepted', 'bg-leaf', run.accepted_rows],
          ['rejected', 'bg-brick', run.rejected_rows],
        ]
      : [
          ['changed', 'bg-indigo', Math.min(run.changed_offers, run.accepted_rows)],
          ['accepted without change', 'bg-gst', same],
          ['rejected', 'bg-brick', run.rejected_rows],
        ]
  const text = parts.map(([label, , n]) => `${n.toLocaleString('en-IN')} ${label}`).join(', ')
  return (
    <div className="min-w-40">
      <div className="flex h-3 gap-px bg-paper" role="img" aria-label={text}>
        {parts.map(([label, color, n]) =>
          n ? (
            <span
              key={label}
              className={`${color} min-w-1`}
              style={{ width: `${(n / run.total_rows) * 100}%` }}
            />
          ) : null,
        )}
      </div>
      <p className="amount mt-1 text-sm text-muted">{text}</p>
    </div>
  )
}

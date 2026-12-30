import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { fileUrl } from '../../api/client'
import { merchantApi } from '../../api/merchant'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Button, Empty, PageHeader } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Return, ReturnDecision } from '../../types'
import { day, money, words } from '../../utils/format'

export function ReturnsPage() {
  const query = useQuery({ queryKey: ['returns'], queryFn: merchantApi.returns })
  const reasons = useQuery({ queryKey: ['return-reasons'], queryFn: merchantApi.returnReasons })
  const [rejecting, setRejecting] = useState<Return | null>(null)
  const decide = useAction(
    (v: { id: string } & ReturnDecision) => {
      const { id, ...input } = v
      return merchantApi.decideReturn(id, input)
    },
    {
      success: (r) => `Return ${r.status}`,
      onSuccess: () => setRejecting(null),
    },
  )
  return (
    <>
      <PageHeader title="Returns">
        The refund is calculated by your return rule. If the goods were damaged or wrong, you pay for the
        return.
      </PageHeader>
      {!!reasons.data?.length && (
        <p className="mb-4">
          Reasons so far:{' '}
          {reasons.data.map((r) => `${words(r.reason_code).toLowerCase()} ${r.count}`).join(', ')}
        </p>
      )}
      <Query query={query}>
        {(rows) =>
          rows.length ? (
            <Table
              label="Returns"
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                {
                  header: 'Order',
                  cell: (r) => (
                    <>
                      <b className="whitespace-nowrap">{r.order_no}</b>
                      <p className="text-sm text-muted">{day(r.created_at)}</p>
                    </>
                  ),
                },
                { header: 'Items', cell: (r) => r.items.join(', ') },
                {
                  header: 'Reason',
                  cell: (r) => (
                    <>
                      <b>{words(r.reason_code)}</b>, wants{' '}
                      {r.solution === 'replace' ? 'a new one' : r.solution}
                      <p>{r.reason}</p>
                      {r.photo_file_id && (
                        <a
                          className="text-indigo underline"
                          href={fileUrl(`/files/${r.photo_file_id}`)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          See the photo
                        </a>
                      )}
                      {r.merchant_note && <p className="text-muted">You: {r.merchant_note}</p>}
                    </>
                  ),
                },
                {
                  header: 'Refund',
                  number: true,
                  cell: (r) => (r.refund_paise ? money(r.refund_paise) : 'None'),
                },
                {
                  header: 'Status',
                  cell: (r) => (
                    <>
                      <StatusBadge status={r.status} />
                      {r.refund_status && (
                        <p className="text-sm text-muted">Refund: {words(r.refund_status)}</p>
                      )}
                    </>
                  ),
                },
                {
                  header: 'Action',
                  cell: (r) => (
                    <div className="flex flex-col items-start gap-2">
                      {r.status === 'requested' && (
                        <>
                          <Button
                            disabled={decide.isPending}
                            onClick={() => decide.mutate({ id: r.id, decision: 'approve' })}
                          >
                            Approve
                          </Button>
                          <Button look="danger" onClick={() => setRejecting(r)}>
                            Reject
                          </Button>
                        </>
                      )}
                      {r.status === 'approved' && (
                        <Button
                          disabled={decide.isPending}
                          onClick={() => decide.mutate({ id: r.id, decision: 'complete' })}
                        >
                          {r.solution === 'refund' ? 'Item is back, refund' : 'Mark as solved'}
                        </Button>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          ) : (
            <Empty title="No return requests">Buyers can ask within the period in your settings.</Empty>
          )
        }
      </Query>
      {rejecting && (
        <ReasonDialog
          title="Reject this return?"
          text="The buyer sees your reason and can ask ShopSherpa for help."
          label="Reason"
          confirm="Reject return"
          busy={decide.isPending}
          onConfirm={(note) => decide.mutate({ id: rejecting.id, decision: 'reject', note })}
          onClose={() => setRejecting(null)}
        />
      )}
    </>
  )
}

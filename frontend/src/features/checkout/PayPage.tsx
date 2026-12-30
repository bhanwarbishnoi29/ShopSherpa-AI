import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { checkoutApi } from '../../api/checkout'
import { Query } from '../../components/Query'
import { Button, Checkbox, LinkButton, Notice, PageHeader, Panel } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { PartnerSimulation, Payment } from '../../types'
import { money } from '../../utils/format'

/**
 * Stands in for the page of a payment partner. It asks for no card, UPI or bank data.
 * The buttons make the pretend partner send a signed message to our server, and only that message creates the order.
 */
export function PayPage() {
  const { id = '' } = useParams()
  const query = useQuery({
    queryKey: ['payment', id],
    queryFn: () => checkoutApi.payment(id),
    refetchInterval: (q) => (q.state.data?.status === 'pending' ? 4000 : false),
  })
  return (
    <div className="mx-auto max-w-xl">
      <Query query={query}>{(p) => <Pay payment={p} />}</Query>
    </div>
  )
}

function Pay({ payment }: { payment: Payment }) {
  const navigate = useNavigate()
  const [twice, setTwice] = useState(false)
  const answer = useAction(
    (outcome: PartnerSimulation['outcome']) =>
      checkoutApi.pretendPartner(payment.id, { outcome, send_twice: twice }),
    { success: (p) => (p.order_no ? `Paid. Order ${p.order_no}` : 'The partner has answered') },
  )
  useEffect(() => {
    if (payment.order_id) navigate(`/orders/${payment.order_id}`, { replace: true })
  }, [payment.order_id, navigate])

  if (payment.status === 'failed')
    return (
      <Notice tone="bad" title="The payment did not work">
        <p>{payment.failure_reason}. Nothing was charged, and your items are still held.</p>
        <LinkButton className="mt-3" to={`/approve/${payment.quote_id}`}>
          Try again
        </LinkButton>
      </Notice>
    )
  if (payment.status !== 'pending')
    return (
      <Notice
        tone={payment.status === 'mismatch' ? 'warn' : 'info'}
        title={payment.message ?? `This payment is ${payment.status}`}
      >
        {payment.status === 'mismatch' && (
          <p>
            The partner reported a different amount, so no order was made. A person at ShopSherpa looks at it.
          </p>
        )}
        <LinkButton className="mt-3" look="secondary" to="/orders">
          Your orders
        </LinkButton>
      </Notice>
    )
  return (
    <>
      <PageHeader title={`Pay ${money(payment.amount_paise)}`}>
        This is a pretend payment page. No money moves, and no card, UPI or bank data is asked for.
      </PageHeader>
      <Panel className="space-y-3">
        <Button className="w-full text-lg" busy={answer.isPending} onClick={() => answer.mutate('paid')}>
          Pay {money(payment.amount_paise)}
        </Button>
        <Button
          className="w-full"
          look="secondary"
          disabled={answer.isPending}
          onClick={() => answer.mutate('failed')}
        >
          Let the bank decline it
        </Button>
        <details>
          <summary className="min-h-11 cursor-pointer text-indigo">More test cases</summary>
          <Checkbox
            label="Send the partner’s message twice"
            hint="There must still be only one order"
            checked={twice}
            onChange={setTwice}
          />
          <Button look="secondary" disabled={answer.isPending} onClick={() => answer.mutate('wrong_amount')}>
            Partner reports a wrong amount
          </Button>
        </details>
      </Panel>
    </>
  )
}

import { useState } from 'react'
import { useNavigate } from 'react-router'
import { buyingApi } from '../../api/b2b'
import { ReasonDialog } from '../../components/ReasonDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { Button, LinkButton, Notice, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Award, AwardDecision, Rfq } from '../../types'
import { day, money, plural } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'
import { OneLine } from './Questions'

/** The approver decides with complete facts: amount, supplier, reason, checks. Never the person who recommended. */
export function DecisionSection({ rfq, award: a }: { rfq: Rfq; award: Award }) {
  const { user } = useAuth()
  const approver = user?.role === 'approver'
  const waiting = rfq.status === 'awaiting_approval'
  const navigate = useNavigate()
  const [asking, setAsking] = useState<'ask' | 'reject' | null>(null)
  const decide = useAction((v: AwardDecision) => buyingApi.decide(rfq.id, v), {
    success: (r) =>
      ({ approved: 'Purchase approved', rejected: 'Purchase rejected' })[r.status] ??
      'Your question was sent',
    onSuccess: () => setAsking(null),
  })
  const answer = useAction((text: string) => buyingApi.answerApprover(rfq.id, text), {
    success: 'Answer sent',
  })
  const order = useAction(() => buyingApi.createOrder(rfq.id), {
    success: (po) => `${po.po_no} was sent to ${po.supplier_name}`,
    onSuccess: (po) => navigate(`/business/orders/${po.id}`),
  })
  return (
    <Section title={waiting ? (approver ? 'Your approval is needed' : 'Waiting for approval') : 'Decision'}>
      <Panel className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-[65ch]">
            <p className="amount font-display text-3xl font-semibold">{money(a.total_paise)}</p>
            <p>
              to <b>{a.supplier_name}</b>, with {money(a.gst_paise)} GST. Delivery in{' '}
              {plural(a.delivery_days, 'day')}. Quotation valid until {day(a.valid_until)}.
            </p>
            <p className="mt-3">
              <b>{a.recommended_by}:</b> {a.reason}
            </p>
            <p className="mt-1 text-muted">{a.comparison}</p>
          </div>
          <StatusBadge status={a.status} />
        </div>
        <ul className="grid gap-x-8 gap-y-2 border-t border-line pt-4 sm:grid-cols-2">
          {a.checks.map((c) => (
            <li key={c.title} className="flex gap-3">
              <span className={`font-bold ${c.ok ? 'text-leaf' : 'text-brick'}`} aria-hidden="true">
                {c.ok ? '✓' : '!'}
              </span>
              <span>
                <b>{c.title}</b>
                {!c.ok && <span className="sr-only"> (please check)</span>}
                <span className="block text-muted">{c.text}</span>
              </span>
            </li>
          ))}
        </ul>
        {a.question && (
          <Notice tone={a.question_answer ? 'info' : 'warn'} title={`Question: ${a.question}`}>
            {a.question_answer ? (
              <p>Answer: {a.question_answer}</p>
            ) : (
              waiting &&
              !approver && (
                <OneLine label="Your answer" button="Answer" busy={answer.isPending} onSend={answer.mutate} />
              )
            )}
          </Notice>
        )}
        {a.decided_at && (
          <p>
            {a.status === 'approved' ? 'Approved' : 'Rejected'}
            {a.decided_by && ` by ${a.decided_by}`}. {a.decision_note}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          {waiting && approver && (
            <>
              <Button
                busy={decide.isPending}
                onClick={() => decide.mutate({ decision: 'approve', note: '' })}
              >
                Approve {money(a.total_paise)}
              </Button>
              <Button look="secondary" onClick={() => setAsking('ask')}>
                Ask a question
              </Button>
              <Button look="danger" onClick={() => setAsking('reject')}>
                Reject
              </Button>
            </>
          )}
          {waiting && !approver && (
            <p className="text-muted">
              The total is above your own limit of {money(user?.spending_limit_paise)}, so another person must
              decide.
            </p>
          )}
          {rfq.status === 'approved' && !approver && (
            <Button busy={order.isPending} onClick={() => order.mutate()}>
              Create purchase order
            </Button>
          )}
          {rfq.purchase_order_id && (
            <LinkButton to={`/business/orders/${rfq.purchase_order_id}`}>Open the purchase order</LinkButton>
          )}
        </div>
      </Panel>
      {asking && (
        <ReasonDialog
          title={asking === 'ask' ? 'Ask a question' : 'Reject this purchase?'}
          text={
            asking === 'ask'
              ? `${a.recommended_by} gets your question and can answer here.`
              : 'The requester reads your comment and can recommend again.'
          }
          label={asking === 'ask' ? 'Question' : 'Comment'}
          confirm={asking === 'ask' ? 'Send question' : 'Reject'}
          busy={decide.isPending}
          onConfirm={(note) => decide.mutate({ decision: asking, note })}
          onClose={() => setAsking(null)}
        />
      )}
    </Section>
  )
}

import { useState } from 'react'
import { accountApi } from '../../api/auth'
import { checkoutApi } from '../../api/checkout'
import { Dialog } from '../../components/Dialog'
import { Button, Input, Select, TextArea } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Order, ReturnCreate } from '../../types'

const REASONS = [
  ['damaged', 'It arrived damaged'],
  ['wrong_item', 'It is the wrong item'],
  ['not_as_described', 'It is not as described'],
  ['changed_mind', 'I changed my mind'],
  ['other', 'Something else'],
]

/** Choose items, reason and solution. The rules, not a person, calculate the refund. */
export function ReturnDialog({ order, onClose }: { order: Order; onClose: () => void }) {
  const [counts, setCounts] = useState<Record<string, string>>(
    Object.fromEntries(order.lines.map((l) => [l.id, String(l.quantity)])),
  )
  const [reason, setReason] = useState<ReturnCreate['reason_code']>('damaged')
  const [solution, setSolution] = useState<ReturnCreate['solution']>('refund')
  const [text, setText] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const send = useAction(
    async () =>
      checkoutApi.requestReturn(order.id, {
        items: order.lines
          .filter((l) => Number(counts[l.id]) > 0)
          .map((l) => ({ order_line_id: l.id, quantity: Number(counts[l.id]) })),
        reason_code: reason,
        solution: reason === 'changed_mind' ? 'refund' : solution,
        reason: text,
        photo_file_id: photo ? await accountApi.upload('return_photo', photo) : null,
      }),
    { success: 'Return requested', onSuccess: onClose },
  )
  return (
    <Dialog title="Request a return" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          send.mutate()
        }}
      >
        {order.lines.map((l) => (
          <Input
            key={l.id}
            label={`Pieces of ${l.title}`}
            type="number"
            min={0}
            max={l.quantity}
            value={counts[l.id]}
            onChange={(e) => setCounts({ ...counts, [l.id]: e.target.value })}
          />
        ))}
        <Select label="Reason" value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
          {REASONS.map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
        {reason !== 'changed_mind' && (
          <Select
            label="What would help?"
            value={solution}
            onChange={(e) => setSolution(e.target.value as typeof solution)}
          >
            <option value="refund">Money back</option>
            <option value="replace">A new one</option>
            <option value="repair">Repair</option>
          </Select>
        )}
        {reason === 'changed_mind' && <p className="text-muted">{order.return_rule}</p>}
        <TextArea
          label="What is wrong?"
          required
          minLength={5}
          maxLength={500}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <Input
          label={reason === 'damaged' ? 'Photo of the damage' : 'Photo (optional)'}
          type="file"
          accept="image/jpeg,image/png"
          required={reason === 'damaged'}
          onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
          hint="JPG or PNG. The place where it was taken is removed from the file"
        />
        <Button type="submit" busy={send.isPending}>
          Request return
        </Button>
      </form>
    </Dialog>
  )
}

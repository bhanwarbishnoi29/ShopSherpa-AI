import { useState } from 'react'
import { accountApi } from '../api/auth'
import { useAction } from '../hooks/useAction'
import { Button, Input, Notice } from './ui'

/** A one-time code for a risky step. SIMULATED: the text message is shown here, because no SMS partner is connected. */
export function CodeField({
  purpose,
  value,
  onChange,
}: {
  purpose: 'agent' | 'bank'
  value: string
  onChange: (code: string) => void
}) {
  const [sms, setSms] = useState('')
  const send = useAction(() => accountApi.sendCode(purpose), { onSuccess: (r) => setSms(r.simulated_sms) })
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <Input
            label="One-time code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={value}
            onChange={(e) => onChange(e.target.value.replace(/\D/g, ''))}
          />
        </div>
        <Button look="secondary" busy={send.isPending} onClick={() => send.mutate()}>
          {sms ? 'Send a new code' : 'Send me a code'}
        </Button>
      </div>
      {sms && (
        <Notice title="Simulated text message">
          <p data-testid="sms">{sms}</p>
        </Notice>
      )}
    </div>
  )
}

import { useState } from 'react'
import { Dialog } from './Dialog'
import { Button, TextArea } from './ui'

/** Ask for a reason before an action that another person will read about. */
export function ReasonDialog({
  title,
  text,
  label,
  confirm,
  minimum = 5,
  busy,
  onConfirm,
  onClose,
}: {
  title: string
  text: string
  label: string
  confirm: string
  minimum?: number
  busy: boolean
  onConfirm: (reason: string) => void
  onClose: () => void
}) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  return (
    <Dialog title={title} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (reason.trim().length < minimum) return setError(`Write at least ${minimum} characters`)
          onConfirm(reason.trim())
        }}
      >
        <p>{text}</p>
        <TextArea
          label={label}
          value={reason}
          error={error}
          maxLength={300}
          onChange={(e) => {
            setReason(e.target.value)
            setError('')
          }}
        />
        <Button type="submit" busy={busy}>
          {confirm}
        </Button>
      </form>
    </Dialog>
  )
}

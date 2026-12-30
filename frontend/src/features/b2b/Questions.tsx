import { useState } from 'react'
import { Button, Input, Panel, Section } from '../../components/ui'
import type { SupplierQuestion } from '../../types'

/** Everybody sees every question and answer, but not who asked. That keeps the competition fair. */
export function Questions({
  questions,
  onAnswer,
  onAsk,
  busy,
}: {
  questions: SupplierQuestion[]
  onAnswer?: (id: string, text: string) => void
  onAsk?: (text: string) => void
  busy: boolean
}) {
  if (!questions.length && !onAsk) return null
  return (
    <Section title="Questions and answers">
      <Panel className="space-y-5">
        {questions.map((q) => (
          <div key={q.id}>
            <p className="font-medium">{q.question}</p>
            {q.answer ? (
              <p>{q.answer}</p>
            ) : onAnswer ? (
              <OneLine
                label="Your answer to all suppliers"
                button="Answer"
                busy={busy}
                onSend={(t) => onAnswer(q.id, t)}
              />
            ) : (
              <p className="text-muted">Not answered yet</p>
            )}
          </div>
        ))}
        {onAsk && (
          <OneLine
            label="Ask the buyer. All suppliers see it, without your name"
            button="Ask"
            busy={busy}
            onSend={onAsk}
          />
        )}
      </Panel>
    </Section>
  )
}

export function OneLine({
  label,
  button,
  busy,
  onSend,
}: {
  label: string
  button: string
  busy: boolean
  onSend: (text: string) => void
}) {
  const [text, setText] = useState('')
  return (
    <form
      className="mt-1 flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        onSend(text)
        setText('')
      }}
    >
      <div className="min-w-64 flex-1">
        <Input
          label={label}
          required
          minLength={5}
          maxLength={500}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </div>
      <Button type="submit" look="secondary" busy={busy}>
        {button}
      </Button>
    </form>
  )
}

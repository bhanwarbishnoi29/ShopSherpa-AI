import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { catalogueApi } from '../../api/catalogue'
import { problemOf } from '../../api/client'
import { Button, Notice } from '../../components/ui'
import type { ParseResponse } from '../../types'

/** The browser's own speech input. Not every browser has it, so the button appears only where it works. */
const Speech = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition

const EXAMPLES = [
  '750W mixer grinder under ₹4,000 to 411038 by Saturday',
  'wireless headphones 3000 ke andar',
  '1.5 लीटर केतली चाहिए',
]

/** One sentence in, filters out. The text is only turned into filters; the search itself runs on the database. */
export function AssistantBox({
  initial = '',
  onParsed,
  examples,
}: {
  initial?: string
  onParsed: (text: string, parsed: ParseResponse) => void
  examples?: boolean
}) {
  const [text, setText] = useState(initial)
  const parse = useMutation({
    mutationFn: catalogueApi.parse,
    onSuccess: (data, asked) => onParsed(asked, data),
  })
  const [listening, setListening] = useState(false)
  function listen() {
    const speech = new Speech()
    speech.lang = 'en-IN'
    speech.onresult = (e: any) => setText(e.results[0][0].transcript)
    speech.onend = () => setListening(false)
    setListening(true)
    speech.start()
  }
  const ask = (value: string) => {
    if (value.trim().length > 1) parse.mutate(value.trim())
  }
  return (
    <div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          ask(text)
        }}
        className="flex flex-col gap-2 sm:flex-row"
      >
        <label htmlFor="ask" className="sr-only">
          What do you want to buy?
        </label>
        <input
          id="ask"
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={300}
          autoComplete="off"
          placeholder="Say what you need, your budget, PIN code and date"
          className="min-h-13 min-w-0 flex-1 rounded border-2 border-indigo bg-white px-4 text-lg"
        />
        {Speech && (
          <Button look="secondary" className="min-h-13" aria-pressed={listening} onClick={listen}>
            {listening ? 'Listening' : 'Speak'}
          </Button>
        )}
        <Button type="submit" busy={parse.isPending} className="min-h-13 px-7 text-lg">
          Find offers
        </Button>
      </form>
      {parse.isError && (
        <div className="mt-3">
          <Notice tone="bad">{problemOf(parse.error).message}</Notice>
        </div>
      )}
      {examples && (
        <div className="mt-4 flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <span className="text-muted">Try:</span>
          {EXAMPLES.map((e) => (
            <button
              key={e}
              type="button"
              onClick={() => {
                setText(e)
                ask(e)
              }}
              className="min-h-9 text-left text-indigo underline decoration-indigo/40 underline-offset-4 hover:decoration-indigo"
            >
              {e}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

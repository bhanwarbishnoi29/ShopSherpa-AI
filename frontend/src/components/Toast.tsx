import { createContext, type ReactNode, useCallback, useContext, useRef, useState } from 'react'

type Tone = 'good' | 'bad'
interface Message {
  id: number
  text: string
  tone: Tone
}
const ToastContext = createContext<(text: string, tone: Tone) => void>(() => {})
export const useToast = () => useContext(ToastContext)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<Message[]>([])
  const next = useRef(0)
  const show = useCallback((text: string, tone: Tone) => {
    const id = next.current++
    setMessages((old) => [...old.slice(-2), { id, text, tone }])
    setTimeout(() => setMessages((old) => old.filter((m) => m.id !== id)), tone === 'bad' ? 8000 : 4000)
  }, [])
  return (
    <ToastContext value={show}>
      {children}
      <div
        aria-live="polite"
        className="fixed inset-x-4 bottom-4 z-50 flex flex-col items-end gap-2 pointer-events-none"
      >
        {messages.map((m) => (
          <p
            key={m.id}
            className={`max-w-md rounded px-4 py-3 text-white shadow-lg ${m.tone === 'bad' ? 'bg-brick' : 'bg-leaf'}`}
          >
            {m.text}
          </p>
        ))}
      </div>
    </ToastContext>
  )
}

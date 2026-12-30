import { type ReactNode, useEffect, useId, useRef } from 'react'
import { Button } from './ui'

/** Uses the browser's own <dialog>, which traps focus and closes with Escape. */
export function Dialog({
  title,
  onClose,
  wide,
  children,
}: {
  title: string
  wide?: boolean
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onClose={onClose}
      className={`m-auto max-h-[90dvh] overflow-y-auto rounded border border-line bg-white p-6 text-ink backdrop:bg-ink/50 ${wide ? 'w-[min(64rem,calc(100vw-2rem))]' : 'w-[min(42rem,calc(100vw-2rem))]'}`}
    >
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id={id}>{title}</h2>
        <Button look="plain" onClick={() => ref.current?.close()}>
          Close
        </Button>
      </div>
      {children}
    </dialog>
  )
}

import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from 'react'
import { useId } from 'react'
import { Link } from 'react-router'
import { problemOf } from '../api/client'

const BUTTONS = {
  primary: 'bg-indigo text-white hover:bg-[#162050]',
  secondary: 'border border-indigo/40 bg-white text-indigo hover:bg-indigo-soft',
  danger: 'border border-brick/50 bg-white text-brick hover:bg-brick-soft',
  plain: 'text-indigo underline underline-offset-4 hover:no-underline px-1',
}
type Look = keyof typeof BUTTONS
const button = (look: Look) =>
  `inline-flex min-h-11 items-center justify-center rounded px-4 py-2 text-center font-medium leading-tight disabled:cursor-not-allowed disabled:opacity-50 ${BUTTONS[look]}`

export function Button({
  look = 'primary',
  busy,
  className = '',
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { look?: Look; busy?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled || busy}
      aria-busy={busy}
      className={`${button(look)} ${className}`}
    >
      {busy ? 'Please wait' : children}
    </button>
  )
}

export function LinkButton({
  to,
  look = 'primary',
  className = '',
  children,
}: {
  to: string
  look?: Look
  className?: string
  children: ReactNode
}) {
  return (
    <Link to={to} className={`${button(look)} ${className}`}>
      {children}
    </Link>
  )
}

const inputLook = 'w-full rounded border bg-white px-3 py-2 min-h-11 text-base placeholder:text-muted/70'
interface FieldProps {
  label: string
  error?: string
  hint?: string
  hideLabel?: boolean
}

function FieldShell({
  id,
  label,
  error,
  hint,
  hideLabel,
  children,
}: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className={hideLabel ? 'sr-only' : 'mb-1 block font-medium'}>
        {label}
      </label>
      {children}
      {hint && !error && (
        <p id={`${id}-note`} className="mt-1 text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-note`} role="alert" className="mt-1 text-sm text-brick">
          {error}
        </p>
      )}
    </div>
  )
}
const describe = (id: string, p: FieldProps) => ({
  id,
  'aria-invalid': !!p.error,
  'aria-describedby': p.error || p.hint ? `${id}-note` : undefined,
  className: `${inputLook} ${p.error ? 'border-brick' : 'border-[#8890b0]'}`,
})

export function Input({
  label,
  error,
  hint,
  hideLabel,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & FieldProps) {
  const id = useId(),
    props = { label, error, hint, hideLabel }
  return (
    <FieldShell id={id} {...props}>
      <input {...rest} {...describe(id, props)} />
    </FieldShell>
  )
}
export function TextArea({
  label,
  error,
  hint,
  hideLabel,
  ...rest
}: TextareaHTMLAttributes<HTMLTextAreaElement> & FieldProps) {
  const id = useId(),
    props = { label, error, hint, hideLabel }
  return (
    <FieldShell id={id} {...props}>
      <textarea rows={3} {...rest} {...describe(id, props)} />
    </FieldShell>
  )
}
export function Select({
  label,
  error,
  hint,
  hideLabel,
  children,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement> & FieldProps) {
  const id = useId(),
    props = { label, error, hint, hideLabel }
  return (
    <FieldShell id={id} {...props}>
      <select {...rest} {...describe(id, props)}>
        {children}
      </select>
    </FieldShell>
  )
}
export function Checkbox({
  label,
  checked,
  onChange,
  disabled,
  hint,
}: {
  label: ReactNode
  checked: boolean
  onChange: (checked: boolean) => void
  disabled?: boolean
  hint?: string
}) {
  return (
    <label className="flex min-h-11 items-start gap-3 py-1.5">
      <input
        type="checkbox"
        className="mt-1 size-5 shrink-0 accent-indigo"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>
        {label}
        {hint && <span className="block text-sm text-muted">{hint}</span>}
      </span>
    </label>
  )
}

const TONES = {
  good: 'bg-leaf-soft text-[#0f5432]',
  warn: 'bg-marigold-soft text-[#6b4a00]',
  bad: 'bg-brick-soft text-[#8a2415]',
  info: 'bg-indigo-soft text-indigo',
  plain: 'bg-[#e9ebf3] text-ink',
}
export type Tone = keyof typeof TONES

export function Badge({ tone = 'plain', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-sm px-2 py-0.5 text-sm font-medium ${TONES[tone]}`}
    >
      {children}
    </span>
  )
}
export function Notice({
  tone = 'info',
  title,
  children,
}: {
  tone?: Tone
  title?: string
  children?: ReactNode
}) {
  return (
    <div role={tone === 'bad' ? 'alert' : 'status'} className={`rounded px-4 py-3 ${TONES[tone]}`}>
      {title && <p className="font-semibold">{title}</p>}
      {children}
    </div>
  )
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <p role="status" className="animate-pulse py-10 text-muted">
      {label}…
    </p>
  )
}
export function Failure({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <Notice tone="bad" title="This could not be loaded">
      <p>{problemOf(error).message}</p>
      {retry && (
        <Button look="secondary" className="mt-3" onClick={retry}>
          Try again
        </Button>
      )}
    </Notice>
  )
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded border border-dashed border-[#a9b0cd] bg-white px-6 py-10">
      <h3>{title}</h3>
      {children && <div className="mt-1 max-w-prose text-muted">{children}</div>}
    </div>
  )
}

export function PageHeader({
  title,
  children,
  actions,
}: {
  title: string
  children?: ReactNode
  actions?: ReactNode
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1>{title}</h1>
        {children && <div className="mt-1 max-w-[70ch] text-muted">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}
export function Section({
  title,
  actions,
  children,
}: {
  title?: string
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="mb-8">
      {(title || actions) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          {title && <h2>{title}</h2>}
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}
export const Panel = ({ children, className = '' }: { children: ReactNode; className?: string }) => (
  <div className={`rounded border border-line bg-white p-5 ${className}`}>{children}</div>
)

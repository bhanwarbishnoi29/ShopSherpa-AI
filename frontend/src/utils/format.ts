const inr = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
  minimumFractionDigits: 0,
})

/** The API sends money as integer paise. */
export function money(paise: number | null | undefined): string {
  if (paise == null) return 'Not known'
  return inr.format(paise / 100).replace(/\.(\d)$/, '.$10')
}

export function rupeesToPaise(rupees: number): number {
  return Math.round(rupees * 100)
}

const zone = { timeZone: 'Asia/Kolkata' } as const

export function day(value: string | null | undefined): string {
  if (!value) return 'Not known'
  return new Intl.DateTimeFormat('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    ...zone,
  }).format(new Date(value))
}

export function dateTime(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
    ...zone,
  }).format(new Date(value))
}

/** "awaiting_approval" -> "Awaiting approval" */
export function words(code: string): string {
  const text = code.replace(/[_.]/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function days(n: number): string {
  return `${n} day${n === 1 ? '' : 's'}`
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString('en-IN')} ${n === 1 ? one : many}`
}

/** Brand and name. Names from product files usually start with the brand already. */
export function fullTitle(p: { brand: string; name: string }): string {
  return p.name.toLowerCase().startsWith(p.brand.toLowerCase()) ? p.name : `${p.brand} ${p.name}`
}

/** The value a datetime-local input needs, in the viewer's own time zone. */
export const localTime = (date: Date) =>
  new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
export const inDays = (n: number) => new Date(Date.now() + n * 86_400_000)

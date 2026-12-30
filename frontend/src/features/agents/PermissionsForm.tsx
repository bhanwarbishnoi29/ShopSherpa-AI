import { type ReactNode, useState } from 'react'
import { z } from 'zod'
import { Button, Checkbox, Input } from '../../components/ui'
import { useCategories } from '../../hooks/useCategories'
import { useForm } from '../../hooks/useForm'
import type { Permissions } from '../../types'
import { rupees } from '../../utils/validation'
import { useAuth } from '../auth/AuthContext'
import { type Scope, SCOPES } from './scopes'

const MAX = 200_000 * 100
const schema = z
  .object({ order: rupees(1), month: rupees(1) })
  .refine((d) => d.order <= MAX, { path: ['order'], message: 'The highest limit is ₹2,00,000' })
  .refine((d) => d.month >= d.order, { path: ['month'], message: 'Must be at least the limit for one order' })
const toggle = <T,>(list: T[], item: T, on: boolean) =>
  on ? [...list, item] : list.filter((x) => x !== item)

export type Rights = Omit<Permissions, 'code' | 'approval_mode'>

/** Used on the consent page and to change the rights later. A new agent starts with "read only". */
export function PermissionsForm({
  initial,
  wanted,
  submitLabel,
  busy,
  ready = true,
  children,
  onSubmit,
}: {
  initial?: Rights
  wanted?: Scope[]
  submitLabel: string
  busy: boolean
  ready?: boolean
  children?: (rights: Rights) => ReactNode
  onSubmit: (rights: Rights) => void
}) {
  const { user } = useAuth()
  const { top } = useCategories()
  const available = SCOPES.filter((s) => user && s.roles.includes(user.role))
  const [scopes, setScopes] = useState<Scope[]>(initial?.scopes ?? ['catalogue.read'])
  const [allowed, setAllowed] = useState(initial?.category_slugs ?? [])
  const form = useForm(schema, {
    order: String((initial?.per_order_limit_paise ?? 400_000) / 100),
    month: String((initial?.monthly_limit_paise ?? 1_000_000) / 100),
  })
  const rights = (d: { order: number; month: number }): Rights => ({
    scopes,
    category_slugs: allowed,
    per_order_limit_paise: d.order,
    monthly_limit_paise: d.month,
  })
  const now = schema.safeParse(form.values)
  const missing = !scopes.length ? 'Allow at least one action' : !allowed.length ? 'Choose a category' : ''
  return (
    <form noValidate className="space-y-6" onSubmit={form.submit((d) => onSubmit(rights(d)))}>
      <fieldset>
        <legend className="font-display text-lg font-semibold">It may</legend>
        {available.map((s) => (
          <Checkbox
            key={s.id}
            label={
              <>
                {s.label}
                {wanted?.includes(s.id) && <span className="text-muted"> (the agent asks for this)</span>}
              </>
            }
            hint={s.hint}
            checked={scopes.includes(s.id)}
            onChange={(on) => setScopes(toggle(scopes, s.id, on))}
          />
        ))}
        <p className="mt-2 text-muted">It can never approve, pay, see your address or change these rights.</p>
      </fieldset>
      <fieldset>
        <legend className="font-display text-lg font-semibold">In these categories</legend>
        <div className="grid grid-cols-2">
          {top.map((c) => (
            <Checkbox
              key={c.slug}
              label={c.name}
              checked={allowed.includes(c.slug)}
              onChange={(on) => setAllowed(toggle(allowed, c.slug, on))}
            />
          ))}
        </div>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Limit for one order (₹)" inputMode="numeric" {...form.field('order')} />
        <Input
          label="Limit for one month (₹)"
          inputMode="numeric"
          hint="Open requests count too"
          {...form.field('month')}
        />
      </div>
      {now.success && children?.(rights(now.data))}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" busy={busy} disabled={!!missing || !ready}>
          {submitLabel}
        </Button>
        {missing && <span className="text-muted">{missing}</span>}
      </div>
    </form>
  )
}

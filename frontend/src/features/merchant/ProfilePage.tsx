import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { merchantApi } from '../../api/merchant'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Button, Input, Notice, PageHeader, Panel, Section, TextArea } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { Merchant } from '../../types'
import { rupeesToPaise } from '../../utils/format'
import { email, rupees, text, wholeNumber } from '../../utils/validation'
import { BusinessDetails } from './BusinessDetails'
import { ApiAccess, BankAccount, Coupons } from './MoneySettings'

const schema = z.object({
  display_name: text(2, 150),
  support_email: email,
  support_phone: z.string().regex(/^\+?[0-9 ]{10,15}$/, 'Enter a phone number'),
  description: z.string().max(1000),
  packing: wholeNumber(0, 10),
  window: wholeNumber(0, 90),
  cost: rupees(),
  notes: z.string().max(500),
})
interface Rule {
  from: string
  to: string
  charge: string
  free: string
  days: string
}

export function ProfilePage() {
  const query = useQuery({
    queryKey: ['merchant-profile'],
    queryFn: merchantApi.profile,
    refetchOnWindowFocus: false,
  })
  const pause = useAction((paused: boolean) => merchantApi.pause(paused), {
    success: (m) =>
      m.status === 'paused' ? 'Shop paused. Open orders must still be delivered' : 'Shop is open again',
  })
  return (
    <Query query={query}>
      {(p) => {
        const open = p.status === 'active' || p.status === 'paused'
        return (
          <>
            <PageHeader
              title="Settings"
              actions={
                <>
                  <StatusBadge status={p.status} />
                  {open && (
                    <Button
                      look="secondary"
                      busy={pause.isPending}
                      onClick={() => pause.mutate(p.status === 'active')}
                    >
                      {p.status === 'active' ? 'Pause shop' : 'Open shop again'}
                    </Button>
                  )}
                </>
              }
            />
            <BusinessDetails profile={p} />
            <ShopRules key={JSON.stringify([p.delivery_rules, p.return_notes, p.display_name])} profile={p} />
            {open && (
              <div className="mt-10">
                <BankAccount />
                <Coupons />
                <ApiAccess />
              </div>
            )}
          </>
        )
      }}
    </Query>
  )
}

function ShopRules({ profile: p }: { profile: Merchant }) {
  const form = useForm(schema, {
    display_name: p.display_name,
    support_email: p.support_email ?? '',
    support_phone: p.support_phone ?? '',
    description: p.description,
    packing: String(p.packing_days),
    window: String(p.return_window_days),
    cost: String(p.return_cost_paise / 100),
    notes: p.return_notes,
  })
  const [rules, setRules] = useState<Rule[]>(
    p.delivery_rules.map((r) => ({
      from: String(r.pin_from),
      to: String(r.pin_to),
      charge: String(r.charge_paise / 100),
      free: r.free_above_paise == null ? '' : String(r.free_above_paise / 100),
      days: String(r.days),
    })),
  )
  const [problem, setProblem] = useState('')
  const save = useAction(merchantApi.saveProfile, { success: 'Settings saved' })
  const edit = (i: number, change: Partial<Rule>) =>
    setRules(rules.map((r, n) => (n === i ? { ...r, ...change } : r)))
  const submit = form.submit((d) => {
    const pin = /^[1-9]\d{5}$/
    if (!rules.length) return setProblem('Add at least one delivery area')
    if (rules.some((r) => !pin.test(r.from) || !pin.test(r.to) || r.from > r.to))
      return setProblem('A delivery area needs two PIN codes, the smaller one first')
    if (
      rules.some(
        (r) =>
          r.charge === '' || !(Number(r.charge) >= 0) || !/^\d{1,2}$/.test(r.days) || !(Number(r.free) >= 0),
      )
    )
      return setProblem('Each delivery area needs a charge and a number of working days')
    setProblem('')
    save.mutate({
      display_name: d.display_name,
      support_email: d.support_email,
      support_phone: d.support_phone,
      description: d.description,
      packing_days: d.packing,
      return_window_days: d.window,
      return_cost_paise: d.cost,
      return_notes: d.notes,
      delivery_rules: rules.map((r) => ({
        pin_from: Number(r.from),
        pin_to: Number(r.to),
        charge_paise: rupeesToPaise(Number(r.charge)),
        free_above_paise: r.free ? rupeesToPaise(Number(r.free)) : null,
        days: Number(r.days),
      })),
    })
  })
  const FIELDS: [keyof Rule, string, string][] = [
    ['from', 'From PIN code', ''],
    ['to', 'To PIN code', ''],
    ['charge', 'Charge (₹)', ''],
    ['free', 'Free from (₹)', 'Never'],
    ['days', 'Working days', ''],
  ]
  return (
    <form noValidate onSubmit={submit}>
      <Section title="Shop">
        <Panel className="grid gap-4 sm:grid-cols-2">
          <Input label="Shop name" {...form.field('display_name')} />
          <Input label="Support e-mail" type="email" {...form.field('support_email')} />
          <Input label="Support phone" type="tel" {...form.field('support_phone')} />
          <Input label="Days you need for packing" inputMode="numeric" {...form.field('packing')} />
          <div className="sm:col-span-2">
            <TextArea label="About the shop" {...form.field('description')} />
          </div>
        </Panel>
      </Section>
      <Section title="Delivery areas">
        <Panel className="space-y-4">
          <p className="text-muted">
            Buyers see the cost and the arrival date from here. If two areas fit, the smaller one is used.
            Sundays and holidays do not count.
          </p>
          {rules.map((r, i) => (
            <div
              key={i}
              className="grid grid-cols-2 items-end gap-3 border-b border-line pb-4 sm:grid-cols-[repeat(5,minmax(0,1fr))_auto]"
            >
              {FIELDS.map(([name, label, placeholder]) => (
                <Input
                  key={name}
                  label={label}
                  inputMode="numeric"
                  placeholder={placeholder}
                  value={r[name]}
                  onChange={(e) => edit(i, { [name]: e.target.value })}
                />
              ))}
              <Button look="plain" onClick={() => setRules(rules.filter((_, n) => n !== i))}>
                Remove
              </Button>
            </div>
          ))}
          <Button
            look="secondary"
            onClick={() => setRules([...rules, { from: '', to: '', charge: '', free: '', days: '' }])}
          >
            Add a delivery area
          </Button>
        </Panel>
      </Section>
      <Section title="Returns">
        <Panel className="grid gap-4 sm:grid-cols-[10rem_12rem_minmax(0,1fr)]">
          <Input
            label="Period (days)"
            inputMode="numeric"
            hint="0 means no returns"
            {...form.field('window')}
          />
          <Input
            label="Return cost (₹)"
            inputMode="numeric"
            hint="If the buyer changed their mind"
            {...form.field('cost')}
          />
          <Input label="Conditions" {...form.field('notes')} />
        </Panel>
      </Section>
      {problem && (
        <div className="mb-4">
          <Notice tone="bad">{problem}</Notice>
        </div>
      )}
      <Button type="submit" busy={save.isPending}>
        Save shop rules
      </Button>
    </form>
  )
}

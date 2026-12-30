import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { merchantApi } from '../../api/merchant'
import { CodeField } from '../../components/CodeField'
import { Query } from '../../components/Query'
import { Button, Input, Notice, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import { dateTime, inDays, localTime, money } from '../../utils/format'
import { rupees } from '../../utils/validation'

export function BankAccount() {
  const query = useQuery({ queryKey: ['bank'], queryFn: merchantApi.bankAccounts })
  const [number, setNumber] = useState('')
  const [ifsc, setIfsc] = useState('')
  const [code, setCode] = useState('')
  const change = useAction(() => merchantApi.changeBankAccount({ account_number: number, ifsc, code }), {
    success: 'Bank account saved',
    onSuccess: () => {
      setNumber('')
      setIfsc('')
      setCode('')
    },
  })
  return (
    <Section title="Bank account for your money">
      <Panel className="space-y-4">
        <Query query={query}>
          {(rows) =>
            rows.length ? (
              <ul>
                {rows.map((r) => (
                  <li key={r.usable_from}>
                    Account ending {r.last_digits}{' '}
                    {r.in_use ? (
                      <b>in use</b>
                    ) : Date.parse(r.usable_from) > Date.now() ? (
                      `can be used from ${dateTime(r.usable_from)}`
                    ) : (
                      'old'
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p>No account yet.</p>
            )
          }
        </Query>
        <p className="text-muted">
          A new account is used only after 24 hours. This protects your money if somebody else gets into your
          account. We keep only the last four digits; the number goes to the (simulated) payment partner. Use
          an invented number here.
        </p>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            change.mutate()
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Account number"
              inputMode="numeric"
              autoComplete="off"
              pattern="\d{9,18}"
              required
              value={number}
              onChange={(e) => setNumber(e.target.value.replace(/\D/g, ''))}
            />
            <Input
              label="IFSC"
              autoComplete="off"
              pattern="[A-Z]{4}0[A-Z0-9]{6}"
              placeholder="HDFC0001234"
              required
              value={ifsc}
              onChange={(e) => setIfsc(e.target.value.toUpperCase())}
            />
          </div>
          <CodeField purpose="bank" value={code} onChange={setCode} />
          <Button type="submit" busy={change.isPending} disabled={code.length !== 6}>
            Save bank account
          </Button>
        </form>
      </Panel>
    </Section>
  )
}

const coupon = z.object({
  code: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[A-Z0-9]{3,30}$/, 'Use 3 to 30 letters and numbers'),
  amount: rupees(1),
  minimum: rupees(),
  until: z.string().min(1, 'Choose a date'),
})

export function Coupons() {
  const query = useQuery({ queryKey: ['coupons'], queryFn: merchantApi.coupons })
  const form = useForm(coupon, { code: '', amount: '', minimum: '0', until: localTime(inDays(30)) })
  const add = useAction(merchantApi.addCoupon, { success: (c) => `${c.code} can be used now` })
  const remove = useAction((id: string) => merchantApi.removeCoupon(id), { success: 'Code deleted' })
  return (
    <Section title="Discount codes">
      <Panel className="space-y-4">
        {query.data?.map((c) => (
          <p key={c.id} className="amount flex flex-wrap items-center gap-x-4">
            <b>{c.code}</b> {money(c.amount_paise)} off from {money(c.minimum_paise)}, until{' '}
            {dateTime(c.valid_until)}
            <Button look="plain" onClick={() => remove.mutate(c.id)}>
              Delete
            </Button>
          </p>
        ))}
        <form
          noValidate
          className="grid items-start gap-4 sm:grid-cols-4"
          onSubmit={form.submit((d) =>
            add.mutate({
              code: d.code,
              amount_paise: d.amount,
              minimum_paise: d.minimum,
              valid_until: new Date(d.until).toISOString(),
            }),
          )}
        >
          <Input label="Code" {...form.field('code')} />
          <Input label="Discount (₹)" inputMode="numeric" {...form.field('amount')} />
          <Input label="From (₹)" inputMode="numeric" {...form.field('minimum')} />
          <Input label="Until" type="datetime-local" {...form.field('until')} />
          <div>
            <Button type="submit" look="secondary" busy={add.isPending}>
              Add code
            </Button>
          </div>
        </form>
      </Panel>
    </Section>
  )
}

export function ApiAccess() {
  const [keys, setKeys] = useState<{ merchant_id: string; api_secret: string } | null>(null)
  const create = useAction(merchantApi.newSecret, { onSuccess: setKeys })
  const channels = useAction(merchantApi.exportChannels)
  return (
    <Section title="Connect your own system">
      <Panel className="space-y-3">
        <p>
          Your billing software can send stock changes to{' '}
          <code className="break-all">PATCH /api/v1/merchant/offers/stock</code> and products to{' '}
          <code className="break-all">POST /api/v1/merchant-api/feed</code>. Each message is signed with a
          secret. The API documentation shows how.
        </p>
        {keys ? (
          <Notice tone="warn" title="Copy this now. The secret is shown only once">
            <p className="break-all">
              X-Merchant-Id: <code>{keys.merchant_id}</code>
            </p>
            <p className="break-all">
              Secret: <code>{keys.api_secret}</code>
            </p>
          </Notice>
        ) : (
          <Button look="secondary" busy={create.isPending} onClick={() => create.mutate()}>
            Create a new secret
          </Button>
        )}
        <p>
          <Button look="plain" onClick={() => channels.mutate()}>
            Download products as structured data (schema.org)
          </Button>
        </p>
      </Panel>
    </Section>
  )
}

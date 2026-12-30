import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { z } from 'zod'
import { problemOf } from '../../api/client'
import { Button, Checkbox, Input, Notice, Select } from '../../components/ui'
import { useForm } from '../../hooks/useForm'
import { email, password, pincode, text } from '../../utils/validation'
import { homeFor, useAuth } from './AuthContext'
import { AuthLayout } from './AuthLayout'

const schema = z
  .object({
    account_type: z.enum(['consumer', 'merchant', 'business']),
    full_name: text(2, 120),
    email,
    password,
    organization_name: z.string().trim().max(160),
    pincode: z.union([z.literal(''), pincode]),
    supplies_b2b: z.boolean(),
  })
  .refine((d) => d.account_type === 'consumer' || d.organization_name.length >= 2, {
    path: ['organization_name'],
    message: 'Enter the business name',
  })

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const form = useForm(schema, {
    account_type: 'consumer',
    full_name: '',
    email: '',
    password: '',
    organization_name: '',
    pincode: '',
    supplies_b2b: false as boolean,
  })
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const type = form.values.account_type

  const submit = form.submit(async (d) => {
    setBusy(true)
    setProblem('')
    try {
      const user = await register({
        account_type: d.account_type,
        full_name: d.full_name,
        email: d.email,
        password: d.password,
        pincode: d.pincode || undefined,
        organization_name: d.account_type === 'consumer' ? undefined : d.organization_name,
        supplies_b2b: d.account_type === 'merchant' && d.supplies_b2b,
      })
      navigate(homeFor[user.role], { replace: true })
    } catch (error) {
      setProblem(problemOf(error).message)
      setBusy(false)
    }
  })
  return (
    <AuthLayout title="Create an account">
      <form onSubmit={submit} noValidate className="space-y-4">
        {problem && <Notice tone="bad">{problem}</Notice>}
        <Select label="I want to" {...form.field('account_type')}>
          <option value="consumer">Shop for myself</option>
          <option value="merchant">Sell products</option>
          <option value="business">Buy for a company</option>
        </Select>
        {type !== 'consumer' && (
          <Input label="Business name" autoComplete="organization" {...form.field('organization_name')} />
        )}
        <Input label="Your name" autoComplete="name" {...form.field('full_name')} />
        <Input label="E-mail" type="email" autoComplete="username" {...form.field('email')} />
        <Input
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="At least 10 characters"
          {...form.field('password')}
        />
        {type === 'consumer' && (
          <Input
            label="PIN code (optional)"
            inputMode="numeric"
            autoComplete="postal-code"
            hint="Used to show delivery cost and date"
            {...form.field('pincode')}
          />
        )}
        {type === 'merchant' && (
          <Checkbox
            label="Also receive quotation requests from companies"
            checked={form.values.supplies_b2b}
            onChange={(v) => form.set('supplies_b2b', v)}
          />
        )}
        <Button type="submit" busy={busy} className="w-full">
          Create account
        </Button>
      </form>
      <p className="mt-4">
        Already registered?{' '}
        <Link className="text-indigo underline" to="/login">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}

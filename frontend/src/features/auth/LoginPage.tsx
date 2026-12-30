import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'
import { problemOf } from '../../api/client'
import { Button, Input, Notice } from '../../components/ui'
import { useForm } from '../../hooks/useForm'
import { email } from '../../utils/validation'
import { homeFor, useAuth } from './AuthContext'
import { AuthLayout } from './AuthLayout'

const schema = z.object({ email, password: z.string().min(1, 'Enter your password') })
const DEMO = ['consumer', 'merchant', 'catalogue', 'supplier3', 'requester', 'approver', 'operator']

export function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const form = useForm(schema, { email: '', password: '' })
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  if (user && !busy) return <Navigate to={from ?? homeFor[user.role]} replace />

  const submit = form.submit(async (data) => {
    setBusy(true)
    setProblem('')
    try {
      const signedIn = await login(data.email, data.password)
      navigate(from ?? homeFor[signedIn.role], { replace: true })
    } catch (error) {
      setProblem(problemOf(error).message)
      setBusy(false)
    }
  })
  return (
    <AuthLayout title="Sign in">
      <form onSubmit={submit} noValidate className="space-y-4">
        {problem && <Notice tone="bad">{problem}</Notice>}
        <Input label="E-mail" type="email" autoComplete="username" {...form.field('email')} />
        <Input label="Password" type="password" autoComplete="current-password" {...form.field('password')} />
        <Button type="submit" busy={busy} className="w-full">
          Sign in
        </Button>
      </form>
      <p className="mt-4">
        New here?{' '}
        <Link className="text-indigo underline" to="/register">
          Create an account
        </Link>
      </p>
      {(import.meta.env.DEV || import.meta.env.VITE_DEMO === 'true') && (
        <div className="mt-8 border-t border-line pt-4">
          <p className="mb-2 text-muted">Demo accounts. The password is in the README.</p>
          <div className="flex flex-wrap gap-2">
            {DEMO.map((name) => (
              <button
                key={name}
                type="button"
                className="min-h-9 rounded border border-line bg-white px-3 hover:bg-indigo-soft"
                onClick={() => form.set('email', `${name}@shopsherpa.demo`)}
              >
                {name}
              </button>
            ))}
          </div>
        </div>
      )}
    </AuthLayout>
  )
}

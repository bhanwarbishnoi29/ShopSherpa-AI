import { useState } from 'react'
import type { z } from 'zod'

/** Small form state helper: keeps the text the user typed and checks it with a Zod schema on submit. */
export function useForm<S extends z.ZodType, V extends Record<string, string | boolean>>(
  schema: S,
  initial: V,
) {
  const [values, setValues] = useState<V>(initial)
  const [errors, setErrors] = useState<Partial<Record<keyof V, string>>>({})

  function set<K extends keyof V>(name: K, value: V[K]) {
    setValues((old) => ({ ...old, [name]: value }))
    setErrors((old) => ({ ...old, [name]: undefined }))
  }

  /** Props for a text input. */
  function field(name: keyof V) {
    return {
      name: String(name),
      value: String(values[name]),
      error: errors[name],
      onChange: (e: { target: { value: string } }) => set(name, e.target.value as V[typeof name]),
    }
  }

  function submit(onValid: (data: z.output<S>) => void) {
    return (event: { preventDefault(): void }) => {
      event.preventDefault()
      const result = schema.safeParse(values)
      if (result.success) return onValid(result.data)
      const found: Partial<Record<keyof V, string>> = {}
      for (const issue of result.error.issues) found[issue.path[0] as keyof V] ??= issue.message
      setErrors(found)
    }
  }
  return { values, set, setValues, field, submit, errors }
}

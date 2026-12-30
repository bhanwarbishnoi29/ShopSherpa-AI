import { useState } from 'react'
import { z } from 'zod'
import { Button, Input, Select } from '../../components/ui'
import { useForm } from '../../hooks/useForm'
import type { Category } from '../../types'
import type { Filters } from './filters'
import { pincode, rupees, wholeNumber } from '../../utils/validation'

const schema = z.object({
  category: z.string(),
  budget: z.union([z.literal(''), rupees(1)]),
  quantity: wholeNumber(1),
  pin: z.union([z.literal(''), pincode]),
  date: z.string(),
})

/** Edit every filter by hand. The attributes shown depend on the category. */
export function FilterPanel({
  filters,
  categories,
  onApply,
}: {
  filters: Filters
  categories: Category[]
  onApply: (f: Filters) => void
}) {
  const form = useForm(schema, {
    category: filters.category ?? '',
    budget: filters.max_landed_cost ? String(filters.max_landed_cost) : '',
    quantity: String(filters.quantity),
    pin: filters.deliver_to ?? '',
    date: filters.deliver_by ?? '',
  })
  const [attributes, setAttributes] = useState<Record<string, string>>(
    Object.fromEntries(filters.attributes.map((a) => [a.name, String(a.value)])),
  )
  const spec = categories.find((c) => c.slug === form.values.category)?.attribute_schema ?? {}

  const submit = form.submit((d) =>
    onApply({
      ...filters,
      category: d.category || null,
      max_landed_cost: d.budget === '' ? null : d.budget / 100,
      quantity: d.quantity,
      deliver_to: d.pin || null,
      deliver_by: d.date || null,
      unclear: [],
      attributes: Object.entries(spec).flatMap(([name, s]) => {
        const value = attributes[name]?.trim()
        if (!value || (s.type === 'number' && Number.isNaN(Number(value)))) return []
        const op = filters.attributes.find((a) => a.name === name)?.op ?? '='
        return [{ name, op, value: s.type === 'number' ? Number(value) : value }]
      }),
    }),
  )
  return (
    <form
      onSubmit={submit}
      noValidate
      className="grid gap-4 rounded border border-line bg-white p-5 sm:grid-cols-2 lg:grid-cols-4"
    >
      <Select label="Category" {...form.field('category')}>
        <option value="">All categories</option>
        {categories.map((c) => (
          <option key={c.slug} value={c.slug}>
            {c.name}
          </option>
        ))}
      </Select>
      {Object.entries(spec).map(([name, s]) => {
        const label = s.unit ? `${s.label} (${s.unit})` : s.label
        const props = {
          label,
          value: attributes[name] ?? '',
          onChange: (e: { target: { value: string } }) =>
            setAttributes({ ...attributes, [name]: e.target.value }),
        }
        return s.options ? (
          <Select key={name} {...props}>
            <option value="">Any</option>
            {s.options.map((o: string) => (
              <option key={o}>{o}</option>
            ))}
          </Select>
        ) : (
          <Input key={name} {...props} inputMode="decimal" placeholder="Any" />
        )
      })}
      <Input label="Budget, delivered (₹)" inputMode="numeric" placeholder="Any" {...form.field('budget')} />
      <Input label="Quantity" inputMode="numeric" {...form.field('quantity')} />
      <Input label="PIN code" inputMode="numeric" placeholder="411038" {...form.field('pin')} />
      <Input label="Deliver by" type="date" {...form.field('date')} />
      <div className="flex items-end">
        <Button type="submit" className="w-full">
          Search with these filters
        </Button>
      </div>
    </form>
  )
}

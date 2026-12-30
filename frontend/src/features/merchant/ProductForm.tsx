import { useState } from 'react'
import { z } from 'zod'
import { Button, Input, Select, TextArea } from '../../components/ui'
import { useCategories } from '../../hooks/useCategories'
import { useForm } from '../../hooks/useForm'
import type { ProductCreate } from '../../types'
import { text } from '../../utils/validation'

const schema = z.object({
  category: z.string().min(1, 'Choose a category'),
  brand: text(1, 60, 'Enter the brand'),
  model: z.string().max(60),
  gtin: z.string().regex(/^(\d{8}|\d{12,14})?$/, 'A barcode has 8, 12, 13 or 14 digits'),
  country: text(2, 60),
  name: text(3, 200),
  description: z.string().max(4000),
  variant: text(1, 120, 'Enter a name, for example Black'),
  sku: z.string().regex(/^[A-Za-z0-9._-]{2,80}$/, 'Use letters, numbers, dots or dashes'),
})

export function ProductForm({ busy, onSubmit }: { busy: boolean; onSubmit: (p: ProductCreate) => void }) {
  const { leaves } = useCategories()
  const form = useForm(schema, {
    category: '',
    brand: '',
    model: '',
    gtin: '',
    country: 'India',
    name: '',
    description: '',
    variant: '',
    sku: '',
  })
  const [attributes, setAttributes] = useState<Record<string, string>>({})
  const spec = leaves.find((c) => c.slug === form.values.category)?.attribute_schema ?? {}
  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={form.submit((d) =>
        onSubmit({
          category_slug: d.category,
          brand: d.brand,
          name: d.name,
          model: d.model,
          country_of_origin: d.country,
          description: d.description,
          variants: [
            {
              sku: d.sku,
              name: d.variant,
              gtin: d.gtin || null,
              attributes: Object.fromEntries(
                Object.entries(attributes)
                  .filter(([n, v]) => n in spec && v.trim())
                  .map(([n, v]) => [n, spec[n].type === 'number' ? Number(v) : v]),
              ),
            },
          ],
        }),
      )}
    >
      <Select label="Category" {...form.field('category')}>
        <option value="">Choose</option>
        {leaves.map((c) => (
          <option key={c.slug} value={c.slug}>
            {c.name}
          </option>
        ))}
      </Select>
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Brand" {...form.field('brand')} />
        <Input label="Model" hint="As printed on the box" {...form.field('model')} />
        <Input label="Product name" {...form.field('name')} />
        <Input label="Made in" {...form.field('country')} />
        <Input label="Barcode (optional)" inputMode="numeric" {...form.field('gtin')} />
        <Input label="Variant" {...form.field('variant')} />
        <Input label="SKU" {...form.field('sku')} />
        {Object.entries(spec).map(([name, s]) => {
          const props = {
            label: `${s.label}${s.unit ? ` (${s.unit})` : ''}`,
            hint: s.required ? 'Important for search' : undefined,
            value: attributes[name] ?? '',
            onChange: (e: { target: { value: string } }) =>
              setAttributes({ ...attributes, [name]: e.target.value }),
          }
          return s.options ? (
            <Select key={name} {...props}>
              <option value="">Choose</option>
              {s.options.map((o: string) => (
                <option key={o}>{o}</option>
              ))}
            </Select>
          ) : (
            <Input key={name} inputMode="decimal" type="number" step="any" {...props} />
          )
        })}
      </div>
      <TextArea
        label="Description"
        hint="At least 40 characters gives a better quality score"
        {...form.field('description')}
      />
      <Button type="submit" busy={busy}>
        Add product
      </Button>
    </form>
  )
}

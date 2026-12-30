import { useState } from 'react'
import { z } from 'zod'
import { Button, Checkbox, Input, Notice, Select } from '../../components/ui'
import { useForm } from '../../hooks/useForm'
import type { MyOffer, OfferFields } from '../../types'
import { rupeesToPaise } from '../../utils/format'
import { rupees, wholeNumber } from '../../utils/validation'

const schema = z.object({
  price: rupees(0.01),
  mrp: z.union([z.literal(''), rupees(0.01)]),
  stock: wholeNumber(0, 10_000_000),
  moq: wholeNumber(1),
  gst: z.string(),
  includes: z.boolean(),
  active: z.boolean(),
})
interface Step {
  qty: string
  price: string
}

/** Price, stock and bulk prices of one offer. Used to add and to edit. */
export function OfferForm({
  offer,
  busy,
  submitLabel,
  onSubmit,
}: {
  offer?: MyOffer
  busy: boolean
  submitLabel: string
  onSubmit: (data: OfferFields) => void
}) {
  const form = useForm(schema, {
    price: offer ? String(offer.price_paise / 100) : '',
    mrp: offer?.mrp_paise ? String(offer.mrp_paise / 100) : '',
    stock: offer ? String(offer.stock_qty) : '',
    moq: String(offer?.moq ?? 1),
    gst: String(offer?.gst_rate_bp ?? 1800),
    includes: offer?.price_includes_gst ?? true,
    active: offer?.status !== 'paused',
  })
  const [steps, setSteps] = useState<Step[]>(
    offer?.price_steps.map((s) => ({ qty: String(s.min_qty), price: String(s.unit_price_paise / 100) })) ??
      [],
  )
  const [problem, setProblem] = useState('')
  const edit = (i: number, change: Partial<Step>) =>
    setSteps(steps.map((s, n) => (n === i ? { ...s, ...change } : s)))

  const submit = form.submit((d) => {
    const parsed = steps
      .map((s) => ({ min_qty: Number(s.qty), unit_price_paise: rupeesToPaise(Number(s.price)) }))
      .sort((a, b) => a.min_qty - b.min_qty)
    if (parsed.some((s) => !Number.isInteger(s.min_qty) || s.min_qty < 2 || !(s.unit_price_paise > 0)))
      return setProblem('Each bulk price needs a quantity of 2 or more and a price')
    if (parsed.some((s, i) => s.unit_price_paise >= (i ? parsed[i - 1].unit_price_paise : d.price)))
      return setProblem('Each bulk price must be lower than the one before it')
    if (d.mrp !== '' && d.price > d.mrp) return setProblem('The price must not be above the MRP')
    setProblem('')
    onSubmit({
      price_paise: d.price,
      mrp_paise: d.mrp === '' ? null : d.mrp,
      stock_qty: d.stock,
      moq: d.moq,
      gst_rate_bp: Number(d.gst),
      price_includes_gst: d.includes,
      status: d.active ? 'active' : 'paused',
      price_steps: parsed,
    })
  })
  return (
    <form noValidate onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Price for one unit (₹)" inputMode="decimal" {...form.field('price')} />
        <Input
          label="MRP on the box (₹)"
          inputMode="decimal"
          hint="Printed maximum price. Leave it empty if there is none"
          {...form.field('mrp')}
        />
        <Input
          label="Units in stock"
          inputMode="numeric"
          hint={
            offer?.reserved_qty
              ? `${offer.reserved_qty} are held by open quotes`
              : 'Saving also confirms the stock count'
          }
          {...form.field('stock')}
        />
        <Input label="Minimum order quantity" inputMode="numeric" {...form.field('moq')} />
        <Select label="GST rate" {...form.field('gst')}>
          {[0, 500, 1200, 1800, 2800, 4000].map((r) => (
            <option key={r} value={r}>
              {r / 100}%
            </option>
          ))}
        </Select>
      </div>
      <Checkbox
        label="The price already includes GST"
        hint="Turn this off for business prices. GST is then added on top."
        checked={form.values.includes}
        onChange={(v) => form.set('includes', v)}
      />
      <Checkbox label="On sale" checked={form.values.active} onChange={(v) => form.set('active', v)} />
      <fieldset className="space-y-2">
        <legend className="mb-1 font-medium">Bulk prices</legend>
        {steps.map((s, i) => (
          <div key={i} className="flex items-end gap-3">
            <Input
              label="From quantity"
              inputMode="numeric"
              value={s.qty}
              onChange={(e) => edit(i, { qty: e.target.value })}
            />
            <Input
              label="Price each (₹)"
              inputMode="decimal"
              value={s.price}
              onChange={(e) => edit(i, { price: e.target.value })}
            />
            <Button look="plain" onClick={() => setSteps(steps.filter((_, n) => n !== i))}>
              Remove
            </Button>
          </div>
        ))}
        {steps.length < 10 && (
          <Button look="secondary" onClick={() => setSteps([...steps, { qty: '', price: '' }])}>
            Add a bulk price
          </Button>
        )}
      </fieldset>
      {problem && <Notice tone="bad">{problem}</Notice>}
      <Button type="submit" busy={busy}>
        {submitLabel}
      </Button>
    </form>
  )
}

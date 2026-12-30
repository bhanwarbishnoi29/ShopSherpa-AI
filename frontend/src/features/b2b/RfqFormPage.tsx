import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { z } from 'zod'
import { buyingApi } from '../../api/b2b'
import { Query } from '../../components/Query'
import {
  Button,
  Checkbox,
  Input,
  Notice,
  PageHeader,
  Panel,
  Section,
  Select,
  TextArea,
} from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { Rfq, RfqCreate, RfqDraftText, Supplier } from '../../types'
import { inDays, localTime, plural } from '../../utils/format'
import { text, wholeNumber } from '../../utils/validation'

const HOURS = 24
const schema = z
  .object({
    title: text(3, 200),
    description: text(3, 300),
    facts: z.string(),
    required_by: z.string().min(1, 'Choose a date'),
    deadline: z
      .string()
      .refine(
        (v) => Date.parse(v) > Date.now() + HOURS * 3_600_000 - 60_000,
        'Suppliers need at least 24 hours',
      ),
    warranty: wholeNumber(0, 120),
    budget: z.string(),
    price: wholeNumber(0, 100),
    speed: wholeNumber(0, 100),
    reliability: wholeNumber(0, 100),
  })
  .refine((d) => d.price + d.speed + d.reliability === 100, {
    path: ['reliability'],
    message: 'The three numbers must add up to 100',
  })
  .refine((d) => d.required_by > d.deadline.slice(0, 10), {
    path: ['required_by'],
    message: 'Must be after the answer deadline',
  })

interface Place {
  label: string
  pincode: string
  quantity: string
}
const lines = (value: string) =>
  value
    .split('\n')
    .map((x) => x.trim())
    .filter(Boolean)

export function RfqFormPage() {
  const { id } = useParams()
  const suppliers = useQuery({ queryKey: ['suppliers'], queryFn: buyingApi.suppliers })
  const saved = useQuery({
    queryKey: ['rfq', id],
    queryFn: () => buyingApi.rfq(id!),
    enabled: !!id,
    refetchOnWindowFocus: false,
  })
  const [draft, setDraft] = useState<RfqDraftText | null>(null)
  return (
    <>
      <PageHeader title={id ? 'Edit request' : 'New request for quotation'} />
      {!id && <Helper onDraft={setDraft} draft={draft} />}
      <Query query={suppliers}>
        {(list) =>
          id ? (
            <Query query={saved}>{(rfq) => <RfqForm key={rfq.id} suppliers={list} rfq={rfq} />}</Query>
          ) : (
            <RfqForm key={JSON.stringify(draft)} suppliers={list} draft={draft} />
          )
        }
      </Query>
    </>
  )
}

/** One sentence in, a filled form out. A person completes, checks and sends it. */
function Helper({ onDraft, draft }: { onDraft: (d: RfqDraftText) => void; draft: RfqDraftText | null }) {
  const [sentence, setSentence] = useState('')
  const read = useAction(() => buyingApi.draftFromText(sentence), { onSuccess: onDraft })
  return (
    <Section title="Describe it in one sentence">
      <form
        className="flex flex-col gap-2 sm:flex-row sm:items-end"
        onSubmit={(e) => {
          e.preventDefault()
          read.mutate()
        }}
      >
        <div className="flex-1">
          <Input
            label="What does your company need?"
            hideLabel
            minLength={5}
            maxLength={500}
            placeholder="500 LED battens 20W for our three warehouses"
            value={sentence}
            onChange={(e) => setSentence(e.target.value)}
          />
        </div>
        <Button type="submit" look="secondary" disabled={sentence.trim().length < 5} busy={read.isPending}>
          Fill in the form
        </Button>
      </form>
      {draft && draft.open_questions.length > 0 && (
        <div className="mt-3">
          <Notice tone="warn" title="Still open">
            {draft.open_questions.join(' ')}
          </Notice>
        </div>
      )}
    </Section>
  )
}

function RfqForm({
  suppliers,
  rfq,
  draft,
}: {
  suppliers: Supplier[]
  rfq?: Rfq
  draft?: RfqDraftText | null
}) {
  const navigate = useNavigate()
  const budgets = useQuery({ queryKey: ['budgets'], queryFn: buyingApi.budgets })
  const [chosen, setChosen] = useState<string[]>(rfq?.suppliers.map((s) => s.merchant_id) ?? [])
  const [places, setPlaces] = useState<Place[]>(
    rfq?.deliveries.map((d) => ({ ...d, quantity: String(d.quantity) })) ?? [
      { label: '', pincode: '', quantity: draft?.quantity ? String(draft.quantity) : '' },
    ],
  )
  const [problem, setProblem] = useState('')
  const form = useForm(schema, {
    title: rfq?.title ?? draft?.title ?? '',
    description: rfq?.description ?? draft?.description ?? '',
    facts: (rfq?.specifications ?? draft?.specifications ?? []).join('\n'),
    required_by: rfq?.required_by ?? localTime(inDays(15)).slice(0, 10),
    deadline: localTime(rfq ? new Date(rfq.deadline_at) : inDays(3)),
    warranty: String(rfq?.min_warranty_months ?? 0),
    budget: rfq?.budget_category ?? '',
    price: String(rfq?.weights.price ?? 50),
    speed: String(rfq?.weights.speed ?? 25),
    reliability: String(rfq?.weights.reliability ?? 25),
  })
  const total = places.reduce((sum, p) => sum + (Number(p.quantity) || 0), 0)
  const edit = (i: number, change: Partial<Place>) =>
    setPlaces(places.map((p, n) => (n === i ? { ...p, ...change } : p)))
  const save = useAction(
    async ({ input, send }: { input: RfqCreate; send: boolean }) => {
      if (!rfq) return buyingApi.create({ ...input, send_now: send })
      const changed = await buyingApi.update(rfq.id, input)
      return send ? buyingApi.send(changed.id) : changed
    },
    {
      success: (r) =>
        r.status === 'open' ? `Sent to ${plural(r.suppliers.length, 'supplier')}` : 'Draft saved',
      onSuccess: (r) => navigate(`/business/rfqs/${r.id}`),
    },
  )
  const submit = (send: boolean) =>
    form.submit((d) => {
      if (lines(d.facts).length < 3)
        return setProblem('Describe the item with at least 3 facts, one on each line')
      if (
        places.some(
          (p) => p.label.trim().length < 2 || !/^[1-9]\d{5}$/.test(p.pincode) || !(Number(p.quantity) > 0),
        )
      )
        return setProblem('Each delivery place needs a name, a PIN code and a quantity')
      setProblem('')
      save.mutate({
        send,
        input: {
          title: d.title,
          description: d.description,
          specifications: lines(d.facts),
          quantity: total,
          deliveries: places.map((p) => ({
            label: p.label,
            pincode: p.pincode,
            quantity: Number(p.quantity),
          })),
          required_by: d.required_by,
          deadline_at: new Date(d.deadline).toISOString(),
          min_warranty_months: d.warranty,
          budget_category: d.budget || null,
          weight_price: d.price,
          weight_delivery: d.speed,
          weight_reliability: d.reliability,
          supplier_ids: chosen,
        },
      })
    })
  return (
    <form noValidate onSubmit={submit(true)}>
      <Section title="What you need">
        <Panel className="grid gap-4 sm:grid-cols-2">
          <Input label="Title" placeholder="500 LED battens for three warehouses" {...form.field('title')} />
          <Input label="Item" placeholder="LED batten 20 W" {...form.field('description')} />
          <div className="sm:col-span-2">
            <TextArea
              label="Facts, one on each line"
              hint="At least 3, for example 20 W, 4 ft, 6500 K. Suppliers quote exactly for this"
              rows={4}
              {...form.field('facts')}
            />
          </div>
          <Input label="Suppliers may answer until" type="datetime-local" {...form.field('deadline')} />
          <Input label="Needed by" type="date" {...form.field('required_by')} />
          <Input
            label="Shortest warranty (months)"
            inputMode="numeric"
            hint="A must-have. 0 means none"
            {...form.field('warranty')}
          />
          <Select label="Budget" {...form.field('budget')}>
            <option value="">No budget chosen</option>
            {budgets.data?.map((b) => (
              <option key={b.category}>{b.category}</option>
            ))}
          </Select>
        </Panel>
      </Section>
      <Section title={`Where it goes, ${plural(total, 'piece')} together`}>
        <Panel className="space-y-4">
          {places.map((p, i) => (
            <div
              key={i}
              className="grid grid-cols-2 items-end gap-3 sm:grid-cols-[minmax(0,2fr)_1fr_1fr_auto]"
            >
              <Input
                label="Place"
                placeholder="Warehouse Nashik 1"
                value={p.label}
                onChange={(e) => edit(i, { label: e.target.value })}
              />
              <Input
                label="PIN code"
                inputMode="numeric"
                maxLength={6}
                value={p.pincode}
                onChange={(e) => edit(i, { pincode: e.target.value })}
              />
              <Input
                label="Quantity"
                inputMode="numeric"
                value={p.quantity}
                onChange={(e) => edit(i, { quantity: e.target.value.replace(/\D/g, '') })}
              />
              {places.length > 1 && (
                <Button look="plain" onClick={() => setPlaces(places.filter((_, n) => n !== i))}>
                  Remove
                </Button>
              )}
            </div>
          ))}
          <Button
            look="secondary"
            onClick={() => setPlaces([...places, { label: '', pincode: '', quantity: '' }])}
          >
            Add a place
          </Button>
        </Panel>
      </Section>
      <Section title="Suppliers to invite">
        <Panel className="divide-y divide-line">
          {suppliers.map((s) => (
            <Checkbox
              key={s.id}
              checked={chosen.includes(s.id)}
              onChange={(on) => setChosen(on ? [...chosen, s.id] : chosen.filter((x) => x !== s.id))}
              label={s.display_name}
              hint={`${s.city ?? 'India'}. ${s.is_new ? 'New supplier' : `${s.on_time_pct}% delivered on time`}. ${s.description}`}
            />
          ))}
          {!suppliers.length && <Notice>No supplier is registered yet.</Notice>}
        </Panel>
      </Section>
      <Section title="How answers are compared">
        <Panel>
          <p className="mb-3 text-muted">
            Points for each part, together 100. They are fixed when you send the request, so nobody can change
            them after seeing the prices.
          </p>
          <div className="grid grid-cols-3 gap-4">
            <Input label="Price" inputMode="numeric" {...form.field('price')} />
            <Input label="Speed" inputMode="numeric" {...form.field('speed')} />
            <Input label="On time" inputMode="numeric" {...form.field('reliability')} />
          </div>
        </Panel>
      </Section>
      {problem && (
        <div className="mb-4">
          <Notice tone="bad">{problem}</Notice>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" busy={save.isPending} disabled={chosen.length < 2}>
          Send to {plural(chosen.length, 'supplier')}
        </Button>
        <Button look="secondary" disabled={save.isPending} onClick={(e) => submit(false)(e)}>
          Save as draft
        </Button>
        {chosen.length < 2 && <span className="text-muted">Invite at least 2 suppliers</span>}
      </div>
    </form>
  )
}

import { useState } from 'react'
import { z } from 'zod'
import { accountApi } from '../../api/auth'
import { merchantApi } from '../../api/merchant'
import { Button, Input, Notice, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { Merchant, MerchantDetails } from '../../types'
import { pincode, text } from '../../utils/validation'

const schema = z.object({
  legal_name: text(2, 150),
  trade_name: text(2, 150),
  gstin: z.string().trim().toUpperCase().max(15),
  address: text(5, 500),
  city: text(2, 80),
  pincode,
  support_phone: z.string().regex(/^\+?[0-9 ]{10,15}$/, 'Enter a phone number'),
})

/** What a new merchant gives before the review. An active merchant sees the approved details. */
export function BusinessDetails({ profile: p }: { profile: Merchant }) {
  const form = useForm(schema, {
    legal_name: p.legal_name,
    trade_name: p.display_name,
    gstin: p.gstin ?? '',
    address: p.address ?? '',
    city: p.city ?? '',
    pincode: p.pincode ?? '',
    support_phone: p.support_phone ?? '',
  })
  const send = useAction((d: MerchantDetails) => merchantApi.submitDetails(d), {
    success: 'Sent. ShopSherpa checks your details now',
  })
  if (p.status === 'active' || p.status === 'paused' || p.status === 'closed')
    return (
      <Section title="Business details">
        <Panel>
          <p>
            <b>{p.legal_name}</b>, GST number {p.gstin ?? 'not given'}
          </p>
          <p>
            {p.address}, {p.city} {p.pincode}
          </p>
          <p className="mt-2 text-muted">
            These details were checked by ShopSherpa. Ask support to change them.
          </p>
        </Panel>
      </Section>
    )
  return (
    <Section title="Business details for the review">
      {p.review_note && (
        <div className="mb-4">
          <Notice tone="warn" title="ShopSherpa sent your details back">
            {p.review_note}
          </Notice>
        </div>
      )}
      <Panel className="space-y-6">
        <form
          noValidate
          className="grid gap-4 sm:grid-cols-2"
          onSubmit={form.submit((d) => send.mutate({ ...d, gstin: d.gstin || null }))}
        >
          <Input label="Legal name" {...form.field('legal_name')} />
          <Input label="Shop name" {...form.field('trade_name')} />
          <Input
            label="GST number"
            hint="15 characters. The check digit is tested"
            {...form.field('gstin')}
          />
          <Input label="Phone" type="tel" {...form.field('support_phone')} />
          <div className="sm:col-span-2">
            <Input label="Address" {...form.field('address')} />
          </div>
          <Input label="City" {...form.field('city')} />
          <Input label="PIN code" inputMode="numeric" {...form.field('pincode')} />
          <div>
            <Button type="submit" busy={send.isPending}>
              {p.status === 'under_review' ? 'Send again' : 'Send for review'}
            </Button>
          </div>
        </form>
        <Documents profile={p} />
      </Panel>
    </Section>
  )
}

function Documents({ profile }: { profile: Merchant }) {
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const add = useAction(
    async () => merchantApi.addDocument(title, await accountApi.upload('merchant_document', file!)),
    {
      success: 'Document added',
      onSuccess: () => setTitle(''),
    },
  )
  return (
    <form
      className="border-t border-line pt-5"
      onSubmit={(e) => {
        e.preventDefault()
        add.mutate()
      }}
    >
      <h3 className="mb-2">Documents</h3>
      {profile.documents.map((d) => (
        <p key={d.file_id}>{d.title}</p>
      ))}
      <div className="mt-2 grid items-start gap-4 sm:grid-cols-2">
        <Input
          label="Name of the document"
          placeholder="Shop licence"
          value={title}
          required
          onChange={(e) => setTitle(e.target.value)}
        />
        <Input
          label="File"
          type="file"
          accept="application/pdf,image/jpeg,image/png"
          hint="PDF, JPG or PNG, up to 10 MB"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
      </div>
      <Button type="submit" look="secondary" className="mt-3" disabled={!file || !title} busy={add.isPending}>
        Add document
      </Button>
    </form>
  )
}

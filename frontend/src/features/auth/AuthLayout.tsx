import type { ReactNode } from 'react'
import { Logo } from '../../layouts/Logo'

export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="grid min-h-dvh md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="flex flex-col justify-between gap-10 bg-indigo p-8 text-white md:p-12">
        <Logo light />
        <p
          className="font-display text-3xl font-semibold leading-tight text-balance md:text-5xl"
          style={{ fontStretch: '80%' }}
        >
          Compare what it really costs at your door.
        </p>
        <p className="max-w-[45ch] text-white/80">
          Assistants can search and prepare a purchase for you. Only you can approve it.
        </p>
      </div>
      <div className="flex items-center p-6 md:p-12">
        <div className="w-full max-w-md">
          <h1 className="mb-6">{title}</h1>
          {children}
        </div>
      </div>
    </main>
  )
}

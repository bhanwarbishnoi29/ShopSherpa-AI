import { z } from 'zod'
import { rupeesToPaise } from './format'

const digits = (text: string) => text.replace(/[₹,\s]/g, '')

export const pincode = z
  .string()
  .trim()
  .regex(/^[1-9]\d{5}$/, 'Enter a 6-digit PIN code')
export const text = (min: number, max: number, message = `Enter at least ${min} characters`) =>
  z.string().trim().min(min, message).max(max, `Use ${max} characters or fewer`)
export const email = z.email('Enter a valid e-mail address')
export const password = z.string().min(10, 'Use at least 10 characters').max(128)

export const wholeNumber = (min: number, max = 1_000_000) =>
  z
    .string()
    .transform(digits)
    .pipe(z.string().regex(/^\d+$/, 'Enter a whole number'))
    .transform(Number)
    .pipe(
      z
        .number()
        .min(min, `Must be ${min} or more`)
        .max(max, `Must be ${max.toLocaleString('en-IN')} or less`),
    )

/** Text in rupees -> integer paise. */
export const rupees = (min = 0) =>
  z
    .string()
    .transform(digits)
    .pipe(z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter an amount in rupees'))
    .transform((v) => rupeesToPaise(Number(v)))
    .pipe(z.number().min(min * 100, min > 0 ? 'Must be more than zero' : 'Cannot be negative'))

import { describe, expect, it } from 'vitest'
import { days, money, rupeesToPaise, words } from './format'
import { rupees, wholeNumber } from './validation'

describe('money', () => {
  it('uses Indian digit groups', () => {
    expect(money(11_200_000)).toBe('₹1,12,000')
    expect(money(12_567_050)).toBe('₹1,25,670.50')
    expect(money(null)).toBe('Not known')
  })
  it('turns typed rupees into whole paise', () => {
    expect(rupeesToPaise(1999.99)).toBe(199_999)
    expect(rupees().parse('₹1,02,500')).toBe(10_250_000)
    expect(rupees(1).safeParse('0').success).toBe(false)
    expect(rupees().safeParse('12.345').success).toBe(false)
    expect(rupees().safeParse('-5').success).toBe(false)
  })
  it('reads whole numbers', () => {
    expect(wholeNumber(1).parse('5,000')).toBe(5000)
    expect(wholeNumber(1).safeParse('2.5').success).toBe(false)
  })
  it('writes readable text', () => {
    expect(words('awaiting_approval')).toBe('Awaiting approval')
    expect(days(1)).toBe('1 day')
  })
})

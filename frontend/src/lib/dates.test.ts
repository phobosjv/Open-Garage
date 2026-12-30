import { expect, test } from 'vitest'

import { plainDayOf } from './dates'

test('un día sin hora se dice entero, como se habla', () => {
  expect(plainDayOf('2027-03-03')).toBe('3 de marzo de 2027')
  expect(plainDayOf('2026-12-31')).toBe('31 de diciembre de 2026')
})

import { expect, test } from 'vitest'

import { aCustomer, fakeApi, ok } from '../test/fake-api'
import {
  customerChanges,
  customerDraftOf,
  customersApi,
  EMPTY_CUSTOMER,
  newCustomerOf,
} from './customers'

test('lo que se deja vacío se envía como desconocido', () => {
  const draft = { ...EMPTY_CUSTOMER, name: 'Paco', notes: '  ' }
  expect(newCustomerOf(draft)).toEqual({ name: 'Paco', phone: null, notes: null })
})

test('al corregir solo se envía lo que ha cambiado', () => {
  const before = customerDraftOf(aCustomer({ notes: null }))
  expect(before).toEqual({ name: 'Marta, la de la Vespa', phone: '600000000', notes: '' })
  expect(customerChanges(before, before)).toEqual({})
  expect(customerChanges(before, { ...before, name: 'Marta' })).toEqual({ name: 'Marta' })
  expect(customerChanges(before, { ...before, phone: '' })).toEqual({ phone: null })
  expect(customerChanges(before, { ...before, notes: 'x' })).toEqual({ notes: 'x' })
})

test('un identificador de la dirección no puede llevar la petición a otro sitio', async () => {
  const api = fakeApi({ 'GET /customers/..%2Faccounts%3Fx': ok(aCustomer()) })
  await customersApi.get('../accounts?x')
  expect(api.sent).toHaveLength(1)
})

import { expect, test } from 'vitest'

import { aModel, aVehicle, fakeApi, ok } from '../test/fake-api'
import { engineText, modelTitle, vehiclesApi, vehicleSummary } from './vehicles'

test('un modelo se lee con su marca, su nombre y sus años', () => {
  expect(modelTitle(aModel())).toBe('SEAT Ibiza, 1999 a 2002')
  expect(modelTitle(aModel({ year_to: null }))).toBe('SEAT Ibiza, desde 1999')
  expect(modelTitle(aModel({ year_to: 1999 }))).toBe('SEAT Ibiza, 1999')
})

test('el motor se nombra como en el taller, con lo que se sepa', () => {
  const only = { displacement_cc: null, power_cv: null }
  expect(engineText(aModel())).toBe('1.9 diésel, 90 CV')
  expect(engineText(aModel({ engine_code: 'AGR' }))).toBe('1.9 diésel, 90 CV, motor AGR')
  expect(engineText(aModel({ ...only, engine_code: 'AGR' }))).toBe('diésel, motor AGR')
  expect(engineText(aModel({ displacement_cc: 602, fuel: 'petrol' }))).toBe(
    '602 cc gasolina, 90 CV',
  )
  expect(engineText(aModel({ kind: 'motorcycle', displacement_cc: 1254, fuel: 'petrol' }))).toBe(
    '1254 cc gasolina, 90 CV',
  )
  expect(engineText(aModel({ displacement_cc: null, fuel: 'electric' }))).toBe('eléctrico, 90 CV')
  expect(engineText(aModel({ fuel: 'other' }))).toBe('1.9 otro combustible, 90 CV')
})

test('junto al alias va el año del coche, si se sabe', () => {
  expect(vehicleSummary(aVehicle())).toBe('SEAT Ibiza 1.9 diésel')
  expect(vehicleSummary(aVehicle({ year: 2001 }))).toBe('SEAT Ibiza 1.9 diésel, 2001')
})

test('un identificador de la dirección no puede llevar la petición a otro sitio', async () => {
  const api = fakeApi({ 'GET /vehicles/..%2Faccounts%3Fx': ok(aVehicle()) })
  await vehiclesApi.get('../accounts?x')
  expect(api.sent).toHaveLength(1)
})

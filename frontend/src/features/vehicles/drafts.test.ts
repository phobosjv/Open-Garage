import { expect, test } from 'vitest'

import { ApiError } from '../../lib/api'
import { aModel, aVehicle } from '../../test/fake-api'
import { numberOrNull } from './form-values'
import { EMPTY_MODEL, modelRequestOf } from './model-draft'
import { changesOf, draftOf, EMPTY_VEHICLE, isSameDraft, requestOf } from './vehicle-draft'

test('un número admite los puntos y espacios de los miles, y nada más', () => {
  const read = (text: string) => numberOrNull('mileage_km', text)
  expect(['214000', '214.000', ' 214 000 ', '1.234.567'].map(read)).toEqual([
    214000, 214000, 214000, 1234567,
  ])
  expect(read('  ')).toBeNull()
  for (const wrong of ['2.0', '1,9', '214 mil', '-5', '1e3', '21.4000']) {
    expect(() => read(wrong), wrong).toThrow(ApiError)
  }
})

test('un número que no vale señala su campo', () => {
  try {
    numberOrNull('mileage_km', 'muchos')
    expect.unreachable()
  } catch (cause) {
    expect((cause as ApiError).fields).toEqual(['mileage_km'])
  }
})

test('lo que se deja vacío se envía como desconocido', () => {
  const draft = { ...EMPTY_VEHICLE, alias: 'Ibiza rojo', model: aModel(), color: '  ' }
  expect(requestOf(draft)).toEqual({
    alias: 'Ibiza rojo',
    model_id: 'modelo-1',
    plate: null,
    vin: null,
    year: null,
    mileage_km: null,
    color: null,
    notes: null,
  })
})

test('sin modelo no se envía', () => {
  expect(() => requestOf({ ...EMPTY_VEHICLE, alias: 'Ibiza' })).toThrow('Elige el modelo del coche')
})

test('al corregir solo se envía lo que ha cambiado', () => {
  const vehicle = aVehicle({ plate: '0000BBB', mileage_km: 214000, color: 'Rojo' })
  const draft = draftOf(vehicle)
  expect(changesOf(vehicle, draft)).toEqual({})
  expect(changesOf(vehicle, { ...draft, mileage_km: '215.300', color: '' })).toEqual({
    mileage_km: 215300,
    color: null,
  })
  expect(changesOf(vehicle, { ...draft, model: aModel({ id: 'modelo-2' }) })).toEqual({
    model_id: 'modelo-2',
  })
})

test('sabe si hay algo sin guardar', () => {
  const draft = draftOf(aVehicle())
  expect(isSameDraft(draft, draftOf(aVehicle()))).toBe(true)
  expect(isSameDraft(draft, { ...draft, notes: 'x' })).toBe(false)
  expect(isSameDraft(draft, { ...draft, model: null })).toBe(false)
})

test('un eléctrico no lleva cilindrada, aunque se hubiera escrito antes', () => {
  const draft = { ...EMPTY_MODEL, year_from: '2015', displacement_cc: '1896', power_cv: '136' }
  expect(modelRequestOf({ ...draft, fuel: 'diesel' }).displacement_cc).toBe(1896)
  expect(modelRequestOf({ ...draft, fuel: 'electric' }).displacement_cc).toBeNull()
})

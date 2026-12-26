import { fieldError } from '../../lib/api'
import type { NewVehicleRequest, VehicleChangeRequest } from '../../lib/api-types'
import type { Customer } from '../../lib/customers'
import { textOf, textOrNull } from '../../lib/form-values'
import type { Vehicle, VehicleModel } from '../../lib/vehicles'
import { numberOrNull } from './form-values'

/** Lo escrito en el formulario, tal cual, aunque todavía no valga. */
export interface VehicleDraft {
  alias: string
  model: VehicleModel | null
  customer: Customer | null
  plate: string
  vin: string
  year: string
  mileage_km: string
  color: string
  notes: string
}

export const EMPTY_VEHICLE: VehicleDraft = {
  alias: '',
  model: null,
  customer: null,
  plate: '',
  vin: '',
  year: '',
  mileage_km: '',
  color: '',
  notes: '',
}

/** El coche solo lleva el identificador de su cliente. */
export function draftOf(vehicle: Vehicle, customer: Customer | null = null): VehicleDraft {
  return {
    alias: vehicle.alias,
    model: vehicle.model,
    customer,
    plate: textOf(vehicle.plate),
    vin: textOf(vehicle.vin),
    year: textOf(vehicle.year),
    mileage_km: textOf(vehicle.mileage_km),
    color: textOf(vehicle.color),
    notes: textOf(vehicle.notes),
  }
}

/** Lo que se envía. Si ya se sabe que algo no vale, falla igual que lo haría la API. */
export function requestOf(draft: VehicleDraft): NewVehicleRequest {
  if (draft.model === null) throw fieldError('model_id', 'Elige el modelo del coche')
  return {
    alias: draft.alias,
    model_id: draft.model.id,
    customer_id: draft.customer?.id,
    plate: textOrNull(draft.plate),
    vin: textOrNull(draft.vin),
    year: numberOrNull('year', draft.year),
    mileage_km: numberOrNull('mileage_km', draft.mileage_km),
    color: textOrNull(draft.color),
    notes: textOrNull(draft.notes),
  }
}

/** Solo lo que ha cambiado: lo demás lo puede haber corregido otra persona mientras tanto. */
export function changesOf(vehicle: Vehicle, draft: VehicleDraft): VehicleChangeRequest {
  const before: NewVehicleRequest = {
    ...requestOf(draftOf(vehicle)),
    customer_id: vehicle.customer_id,
  }
  // Aquí, no tener cliente se dice con un `null`: puede que se lo hayan quitado.
  const now = { ...requestOf(draft), customer_id: draft.customer?.id ?? null }
  const isChanged = ([name, value]: [string, unknown]) =>
    value !== before[name as keyof NewVehicleRequest]
  return Object.fromEntries(Object.entries(now).filter(isChanged))
}

export function isSameDraft(one: VehicleDraft, other: VehicleDraft): boolean {
  const names = Object.keys(one) as (keyof VehicleDraft)[]
  return names.every((name) =>
    name === 'model' || name === 'customer'
      ? one[name]?.id === other[name]?.id
      : one[name] === other[name],
  )
}

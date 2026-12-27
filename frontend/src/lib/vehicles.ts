import { request } from './api'
import type {
  BrandResponse,
  Fuel,
  ModelResponse,
  NewModelRequest,
  NewVehicleRequest,
  VehicleChangeRequest,
  VehicleKind,
  VehicleResponse,
} from './api-types'
import type { Page } from './use-pages'

export type Vehicle = VehicleResponse
export type VehicleModel = ModelResponse

interface VehicleQuery {
  archived?: boolean
  customer_id?: string
  limit: number
  offset?: number
}

export const vehiclesApi = {
  list: (query: VehicleQuery, signal?: AbortSignal) =>
    request<Page<Vehicle>>('GET', '/vehicles', { query: { ...query }, signal }),
  get: (id: string, signal?: AbortSignal) => request<Vehicle>('GET', vehiclePath(id), { signal }),
  create: (body: NewVehicleRequest) => request<Vehicle>('POST', '/vehicles', { body }),
  change: (id: string, body: VehicleChangeRequest) =>
    request<Vehicle>('PATCH', vehiclePath(id), { body }),
  remove: (id: string) => request<void>('DELETE', vehiclePath(id)),
  putPhoto: (id: string, photo: Blob) =>
    request<Vehicle>('PUT', `${vehiclePath(id)}/photo`, { body: photo }),
  removePhoto: (id: string) => request<void>('DELETE', `${vehiclePath(id)}/photo`),
}

export const modelsApi = {
  find: (q: string, limit: number, offset: number, signal?: AbortSignal) =>
    request<Page<VehicleModel>>('GET', '/vehicle-models', { query: { q, limit, offset }, signal }),
  get: (id: string) => request<VehicleModel>('GET', `/vehicle-models/${encodeURIComponent(id)}`),
  create: (body: NewModelRequest) => request<VehicleModel>('POST', '/vehicle-models', { body }),
  /** Solo sirven de sugerencia: si algún día pasan de cien, faltarán las últimas. */
  brands: (signal?: AbortSignal) =>
    request<Page<BrandResponse>>('GET', '/vehicle-brands', { query: { limit: 100 }, signal }),
}

/** Todas las marcas con algún modelo: para elegir una, no pueden faltar las últimas. */
export async function loadBrands(signal?: AbortSignal): Promise<string[]> {
  const names: string[] = []
  for (let total = 1; names.length < total;) {
    const query = { limit: 100, offset: names.length }
    const page = await request<Page<BrandResponse>>('GET', '/vehicle-brands', { query, signal })
    names.push(...page.items.map(({ name }) => name))
    // Si mientras tanto se borra alguna, no se pregunta para siempre.
    total = page.items.length === 0 ? names.length : page.total
  }
  return names
}

/** El identificador puede venir de la dirección de la página: no se usa sin codificar. */
function vehiclePath(id: string): string {
  return `/vehicles/${encodeURIComponent(id)}`
}

export const KIND_NAMES: Record<VehicleKind, string> = {
  car: 'Turismo',
  motorcycle: 'Moto',
  van: 'Furgoneta',
}

export const FUEL_NAMES: Record<Fuel, string> = {
  petrol: 'Gasolina',
  diesel: 'Diésel',
  hybrid: 'Híbrido',
  electric: 'Eléctrico',
  other: 'Otro',
}

/** «SEAT Ibiza, 1999 a 2002». */
export function modelTitle(model: VehicleModel): string {
  return `${model.brand} ${model.name}, ${yearsOf(model)}`
}

function yearsOf({ year_from, year_to }: VehicleModel): string {
  if (year_to === null) return `desde ${year_from}`
  return year_from === year_to ? String(year_from) : `${year_from} a ${year_to}`
}

/** «1.9 diésel, 90 CV, motor AGR», con lo que se sepa. */
export function engineText(model: VehicleModel): string {
  const parts = [
    engineName(model),
    model.power_cv === null ? '' : `${model.power_cv} CV`,
    model.engine_code === null ? '' : `motor ${model.engine_code}`,
  ]
  return parts.filter(Boolean).join(', ')
}

function engineName({ kind, displacement_cc, fuel }: VehicleModel): string {
  const fuelName = fuel === 'other' ? 'otro combustible' : FUEL_NAMES[fuel].toLowerCase()
  if (displacement_cc === null) return fuelName
  // Así se nombran: una moto es una 125, y un coche, un 1.9.
  const isSmall = kind === 'motorcycle' || displacement_cc < 950
  const size = isSmall ? `${displacement_cc} cc` : (displacement_cc / 1000).toFixed(1)
  return `${size} ${fuelName}`
}

/** Lo que acompaña al alias en una lista: «SEAT Ibiza 1.9 diésel, 1999». */
export function vehicleSummary({ model, year }: Vehicle): string {
  const name = `${model.brand} ${model.name} ${engineName(model)}`
  return year === null ? name : `${name}, ${year}`
}

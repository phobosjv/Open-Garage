import { ifExists } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import { modelsApi, vehiclesApi } from '../../lib/vehicles'
import type { Links } from './document-draft'

type Linked = Pick<DocumentResponse, 'is_general' | 'brands' | 'vehicle_ids' | 'model_ids'>

/** Para qué coches sirve un documento, que de coches y modelos solo lleva sus identificadores. */
export async function loadLinks(document: Linked, signal?: AbortSignal): Promise<Links> {
  const [vehicles, models] = await Promise.all([
    Promise.all(document.vehicle_ids.map((id) => ifExists(vehiclesApi.get(id, signal)))),
    Promise.all(document.model_ids.map((id) => ifExists(modelsApi.get(id)))),
  ])
  const { is_general: isGeneral, brands } = document
  return { isGeneral, brands, vehicles: vehicles.filter(isFound), models: models.filter(isFound) }
}

function isFound<T>(item: T | null): item is T {
  return item !== null
}

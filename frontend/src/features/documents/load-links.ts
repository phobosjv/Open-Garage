import { toApiError } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import { modelsApi, vehiclesApi } from '../../lib/vehicles'
import type { Links } from './document-draft'

type Linked = Pick<DocumentResponse, 'vehicle_ids' | 'model_ids'>

/** Los coches y los modelos de un documento, que solo lleva sus identificadores. */
export async function loadLinks(document: Linked, signal?: AbortSignal): Promise<Links> {
  const [vehicles, models] = await Promise.all([
    Promise.all(document.vehicle_ids.map((id) => ifExists(vehiclesApi.get(id, signal)))),
    Promise.all(document.model_ids.map((id) => ifExists(modelsApi.get(id)))),
  ])
  return { vehicles: vehicles.filter(isFound), models: models.filter(isFound) }
}

/** Alguien puede haberlo eliminado entre medias. */
async function ifExists<T>(pending: Promise<T>): Promise<T | null> {
  try {
    return await pending
  } catch (cause) {
    if (toApiError(cause).code !== 'not_found') throw cause
    return null
  }
}

function isFound<T>(item: T | null): item is T {
  return item !== null
}

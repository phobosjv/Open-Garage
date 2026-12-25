import type {
  DocumentChangeRequest,
  DocumentKind,
  DocumentResponse,
  Role,
} from '../../lib/api-types'
import { documentsApi, type NewDocument } from '../../lib/documents'
import { textOf, textOrNull } from '../../lib/form-values'
import type { Vehicle, VehicleModel } from '../../lib/vehicles'
import { suggestionFor } from './chosen-file'

/** Para qué sirve un documento. Sin nada, es general (DOC-R002). */
export interface Links {
  vehicles: readonly Vehicle[]
  models: readonly VehicleModel[]
}

/** Lo escrito en el formulario, tal cual. */
export interface DocumentDraft extends Links {
  title: string
  kind: string
  category_id: string
}

export interface UploadDraft extends DocumentDraft {
  file: File | null
}

export interface EditDraft extends DocumentDraft {
  description: string
}

export function emptyUpload(vehicle: Vehicle | null, category_id = ''): UploadDraft {
  const vehicles = vehicle ? [vehicle] : []
  return { file: null, title: '', kind: '', category_id, vehicles, models: [] }
}

/** Con el fichero elegido y lo que se propone para él. Lo que ha escrito la persona no se toca. */
export function withFile(draft: UploadDraft, file: File): UploadDraft {
  const before = suggestionFor(draft.file)
  const next = suggestionFor(file)
  return {
    ...draft,
    file,
    title: draft.title === before.title ? next.title : draft.title,
    kind: draft.kind === before.kind ? next.kind : draft.kind,
  }
}

export function newDocumentOf(draft: UploadDraft, file: File): NewDocument {
  return {
    file,
    title: draft.title,
    kind: draft.kind,
    categoryId: draft.category_id,
    vehicleIds: idsOf(draft.vehicles),
    modelIds: idsOf(draft.models),
  }
}

export function draftOf(document: DocumentResponse, links: Links): EditDraft {
  const { title, kind, category_id, description } = document
  return { title, kind, category_id, description: textOf(description), ...links }
}

/** Solo lo que ha cambiado: lo demás lo puede haber corregido otra persona mientras tanto. */
export function changesOf(before: EditDraft, now: EditDraft): DocumentChangeRequest {
  const changes: DocumentChangeRequest = {}
  if (now.title !== before.title) changes.title = now.title
  if (now.kind !== before.kind) changes.kind = now.kind as DocumentKind
  if (now.category_id !== before.category_id) changes.category_id = now.category_id
  if (now.description !== before.description) changes.description = textOrNull(now.description)
  if (!hasSameItems(now.models, before.models)) changes.model_ids = idsOf(now.models)
  return changes
}

/** Los coches van de uno en uno, y aparte: también se vinculan a lo que comparte otro taller. */
export async function saveVehicles(id: string, before: Links, now: Links): Promise<void> {
  for (const vehicle of without(now.vehicles, before.vehicles)) {
    await documentsApi.link(id, vehicle.id)
  }
  for (const vehicle of without(before.vehicles, now.vehicles)) {
    await documentsApi.unlink(id, vehicle.id)
  }
}

export function isSameDraft<Draft extends DocumentDraft>(one: Draft, other: Draft): boolean {
  const names = Object.keys(one) as (keyof Draft)[]
  return names.every((name) => {
    const [mine, theirs] = [one[name], other[name]]
    return Array.isArray(mine) && Array.isArray(theirs)
      ? hasSameItems(mine, theirs)
      : mine === theirs
  })
}

/** Quién corrige sus datos (DOC-R011). Cualquiera puede vincularlo a sus coches. */
export function canCorrect(document: DocumentResponse, role: Role | null): boolean {
  return document.is_own || role === 'admin'
}

/** Quién lo comparte y quién lo elimina para siempre: el responsable de su taller (DOC-R010, DOC-R012). */
export function canManage(document: DocumentResponse, role: Role | null): boolean {
  return document.is_own && role !== null && role !== 'user'
}

/** Un coche o un modelo. */
export type Item = Readonly<{ id: string }>

/** Los de `items` que no están en `others`. */
export function without<T extends Item>(items: readonly T[], others: readonly Item[]): T[] {
  return items.filter(({ id }) => !others.some((other) => other.id === id))
}

function hasSameItems(one: readonly Item[], other: readonly Item[]): boolean {
  return one.length === other.length && without(one, other).length === 0
}

function idsOf(items: readonly Item[]): string[] {
  return items.map(({ id }) => id)
}

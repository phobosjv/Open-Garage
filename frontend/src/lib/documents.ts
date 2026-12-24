import type { DocumentKind, DocumentResponse, Fit } from './api-types'
import type { Category } from './categories'

export const DOCUMENT_KIND_NAMES: Record<DocumentKind, string> = {
  manual: 'Manual',
  diagram: 'Esquema',
  parts: 'Despiece',
  guide: 'Guía',
  datasheet: 'Ficha técnica',
  bulletin: 'Boletín',
  invoice: 'Factura',
  photo: 'Foto',
  other: 'Otro',
}

/** Por qué sirve un documento para el coche elegido (SEA-R008). */
export const FIT_NAMES: Record<Fit, string> = {
  vehicle: 'De este coche',
  model: 'De su modelo',
  other_engine: 'Mismo modelo, otro motor',
  general: 'General',
}

/** «Manual, en Motor». Si no se sabe cómo se llama la categoría, solo el tipo. */
export function describeDocument(
  { kind, category_id }: Pick<DocumentResponse, 'kind' | 'category_id'>,
  categories: readonly Category[],
): string {
  const category = categories.find(({ id }) => id === category_id)
  const name = DOCUMENT_KIND_NAMES[kind]
  return category ? `${name}, en ${category.name}` : name
}

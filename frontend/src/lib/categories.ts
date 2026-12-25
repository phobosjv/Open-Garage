import { request, type Query } from './api'
import type { CategoryCountResponse, CategoryResponse } from './api-types'
import type { Page } from './use-pages'

export type Category = CategoryResponse

const PAGE_SIZE = 100

/** Todas las páginas de una lista que se necesita entera. Casi siempre es una. */
async function loadAll<T>(path: string, query: Query, signal?: AbortSignal): Promise<T[]> {
  const found: T[] = []
  for (;;) {
    const slice = { ...query, limit: PAGE_SIZE, offset: found.length }
    const { items, total } = await request<Page<T>>('GET', path, { query: slice, signal })
    found.push(...items)
    if (items.length === 0 || found.length >= total) return found
  }
}

/** El árbol entero, con cada categoría seguida de sus subcategorías. */
export function loadCategories(signal?: AbortSignal): Promise<Category[]> {
  return loadAll('/categories', {}, signal)
}

/** Cuántos documentos tiene cada categoría, con los de sus subcategorías. La que no tiene no sale. */
export type DocumentCounts = ReadonlyMap<string, number>

/** `filter` es el mismo que el de la lista de documentos. */
export async function countDocuments(filter: Query, signal?: AbortSignal): Promise<DocumentCounts> {
  const path = '/category-document-counts'
  const counts = await loadAll<CategoryCountResponse>(path, filter, signal)
  return new Map(counts.map(({ category_id, total }) => [category_id, total]))
}

/** «1 documento», «12 documentos». */
export function countText(total: number): string {
  return `${total.toLocaleString('es-ES')} ${total === 1 ? 'documento' : 'documentos'}`
}

/** Las que cuelgan directamente de esa. Con `null`, las principales. */
export function subcategoriesOf(id: string | null, all: readonly Category[]): Category[] {
  return all.filter(({ parent_id }) => parent_id === id)
}

/** Desde la principal hasta ella misma. Vacío si no existe. */
export function categoriesDownTo(id: string, all: readonly Category[]): Category[] {
  const category = all.find((one) => one.id === id)
  if (!category) return []
  const { parent_id } = category
  return parent_id === null ? [category] : [...categoriesDownTo(parent_id, all), category]
}

/** Todas, con su nombre completo y en su orden, para elegir una de una lista. */
export function categoryNames(all: readonly Category[]): Record<string, string> {
  return Object.fromEntries(all.map(({ id }) => [id, categoryPath(id, all)]))
}

/** «Frenos, Discos y pastillas»: con las que tiene por encima, para distinguir las que se llaman igual. */
export function categoryPath(id: string, all: readonly Category[]): string {
  return categoriesDownTo(id, all)
    .map(({ name }) => name)
    .join(', ')
}

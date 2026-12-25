import { request } from './api'
import type { CategoryResponse } from './api-types'
import type { Page } from './use-pages'

export type Category = CategoryResponse

const PAGE_SIZE = 100

/** El árbol entero, con cada categoría seguida de sus subcategorías. Casi siempre es una página. */
export async function loadCategories(signal?: AbortSignal): Promise<Category[]> {
  const found: Category[] = []
  for (;;) {
    const query = { limit: PAGE_SIZE, offset: found.length }
    const { items, total } = await request<Page<Category>>('GET', '/categories', { query, signal })
    found.push(...items)
    if (items.length === 0 || found.length >= total) return found
  }
}

/** Todas, con su nombre completo y en su orden, para elegir una de una lista. */
export function categoryNames(all: readonly Category[]): Record<string, string> {
  return Object.fromEntries(all.map(({ id }) => [id, categoryPath(id, all)]))
}

/** «Frenos, Discos y pastillas»: con las que tiene por encima, para distinguir las que se llaman igual. */
export function categoryPath(id: string, all: readonly Category[]): string {
  const category = all.find((one) => one.id === id)
  if (!category) return ''
  const { name, parent_id } = category
  return parent_id === null ? name : `${categoryPath(parent_id, all)}, ${name}`
}

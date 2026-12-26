import { createContext, useContext, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import type { Category } from './categories'
import type { Customer } from './customers'
import { NOTHING, wordsIn, type Criteria, type DocumentPage } from './search'
import type { Memory } from './use-load'
import type { Page } from './use-pages'
import type { Vehicle } from './vehicles'

/** Una búsqueda y lo que ya ha llegado de ella, para encontrarla igual al volver (AC-014). */
export interface SearchRun {
  criteria: Criteria
  vehicles: Memory<Page<Vehicle>>
  customers: Memory<Page<Customer>>
  documents: Memory<DocumentPage>
  categories: Memory<Category[]>
  scroll: number
}

function newRun(criteria: Criteria, categories: Memory<Category[]> = {}): SearchRun {
  return { criteria, vehicles: {}, customers: {}, documents: {}, categories, scroll: 0 }
}

/**
 * Las búsquedas hechas desde que se abrió la web, cada una con la entrada del historial a la que
 * pertenece. En el historial solo queda un número, que no dice nada (WEB-R002).
 */
export type SearchMemory = Map<string, SearchRun>

export const SearchMemoryContext = createContext<SearchMemory | null>(null)

function useSearchMemory(): SearchMemory {
  const memory = useContext(SearchMemoryContext)
  if (!memory) throw new Error('La búsqueda se usa con la sesión abierta')
  return memory
}

export interface SearchLocationState {
  searchId?: string
}

/** Para empezar una búsqueda desde otra pantalla. */
export function useStartSearch(): (criteria: Partial<Criteria>) => void {
  const memory = useSearchMemory()
  const navigate = useNavigate()
  return (criteria) => {
    // La hora no se repite al recargar: si no, una entrada antigua encontraría una búsqueda nueva.
    const searchId = String(Date.now())
    memory.set(searchId, newRun({ ...NOTHING, ...criteria }))
    const state: SearchLocationState = { searchId }
    navigate('/buscar', { state })
  }
}

/** La búsqueda de esta pantalla, y cómo cambiarla por otra. */
export function useSearchRun(id: string) {
  const memory = useSearchMemory()
  const [run, setRun] = useState(() => memory.get(id) ?? newRun(NOTHING))
  const launch = (criteria: Criteria) => {
    const next = newRun(criteria, run.categories)
    memory.set(id, next)
    setRun(next)
  }
  return { run, launch }
}

/**
 * Para cuando cambia qué documentos se encuentran: al volver a una búsqueda se piden otra vez. Si no,
 * uno que se acaba de enviar a la papelera seguiría saliendo.
 */
export function useForgetDocuments(): () => void {
  const memory = useSearchMemory()
  return () => {
    for (const { documents } of memory.values()) delete documents.data
  }
}

/** Lo mismo con los tres grupos, para cuando cambia un cliente o desaparece un coche. */
export function useForgetResults(): () => void {
  const memory = useSearchMemory()
  return () => {
    for (const { vehicles, customers, documents } of memory.values()) {
      for (const group of [vehicles, customers, documents]) delete group.data
    }
  }
}

interface WhatWasFound {
  /** Lo que se había escrito. */
  text: string
  /** Las palabras encontradas dentro, como están en el documento. */
  words: readonly string[]
}

/** Lo que esa búsqueda encontró en un documento. Al recargar la página se pierde (WEB-R002). */
export function useFoundIn(searchId: string | undefined, documentId: string): WhatWasFound {
  const memory = useSearchMemory()
  const [found] = useState(() => {
    const run = searchId === undefined ? undefined : memory.get(searchId)
    const document = run?.documents.data?.items.find(({ id }) => id === documentId)
    return { text: run?.criteria.text ?? '', words: wordsIn(document?.matches ?? []) }
  })
  return found
}

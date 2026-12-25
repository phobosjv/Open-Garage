import { useCallback, useState } from 'react'

import { annotationsApi, withAnnotation, withoutAnnotation, type Annotation } from './annotations'
import { toApiError } from './api'
import { numberOrNull, textOf } from './form-values'
import { usePages, type Page } from './use-pages'

const PAGE_SIZE = 100

/** Lo escrito, tal cual. */
export interface AnnotationDraft {
  text: string
  page: string
}

/** La que se está escribiendo o corrigiendo. */
export interface Writing {
  /** Sin él, es nueva. */
  id: string | null
  initial: AnnotationDraft
  draft: AnnotationDraft
  /** Se estaba corrigiendo y ya no está: lo escrito se puede guardar como nueva. */
  isLost: boolean
}

/** Las anotaciones del taller en un documento, y la que se esté escribiendo. */
export function useAnnotations(documentId: string) {
  const loadPage = useCallback(
    (offset: number, signal?: AbortSignal) =>
      annotationsApi.list(documentId, { limit: PAGE_SIZE, offset }, signal),
    [documentId],
  )
  const { loaded, more, setData } = usePages(loadPage)
  const [writing, setWriting] = useState<Writing | null>(null)
  const update = (change: (page: Page<Annotation>) => Page<Annotation>) => {
    if (loaded.status === 'ready') setData(change(loaded.data))
  }

  /** Devuelve cuál ha quedado guardada. */
  const save = async (now: Writing): Promise<string | null> => {
    try {
      const saved = await send(documentId, now)
      if (saved) update((page) => withAnnotation(page, saved))
      setWriting(null)
      return saved?.id ?? now.id
    } catch (cause) {
      const { id } = now
      if (id !== null && isGone(cause)) {
        update((page) => withoutAnnotation(page, id))
        setWriting({ ...now, id: null, isLost: true })
      }
      throw cause
    }
  }

  const remove = async (id: string) => {
    try {
      await annotationsApi.remove(documentId, id)
    } catch (cause) {
      // Alguien se ha adelantado: ya está como se quería.
      if (!isGone(cause)) throw cause
    }
    update((page) => withoutAnnotation(page, id))
  }
  return { loaded, more, writing, setWriting, save, remove }
}

export type AnnotationsState = ReturnType<typeof useAnnotations>

/** Una en blanco, con la página que se esté viendo. */
export function newWriting(page: number | null): Writing {
  return writingOf(null, { text: '', page: textOf(page) })
}

export function correctionOf({ id, text, page }: Annotation): Writing {
  return writingOf(id, { text, page: textOf(page) })
}

function writingOf(id: string | null, initial: AnnotationDraft): Writing {
  return { id, initial, draft: initial, isLost: false }
}

export function hasChanges(writing: Writing | null): boolean {
  if (writing === null) return false
  const { initial, draft } = writing
  return draft.text !== initial.text || draft.page !== initial.page
}

/** Al corregir solo se envía lo que ha cambiado, y si no ha cambiado nada, nada. */
async function send(documentId: string, writing: Writing): Promise<Annotation | null> {
  const { id, initial, draft } = writing
  const { text } = draft
  const page = numberOrNull('page', draft.page)
  if (id === null) return annotationsApi.add(documentId, { text, page })
  if (!hasChanges(writing)) return null
  return annotationsApi.change(documentId, id, {
    ...(text !== initial.text && { text }),
    ...(draft.page !== initial.page && { page }),
  })
}

function isGone(cause: unknown): boolean {
  return toApiError(cause).code === 'not_found'
}

import { useEffect, useRef, useState } from 'react'

import type { DocumentResponse } from '../../lib/api-types'
import { useFileParts } from './file-parts'
import { listenToZoom } from './gestures'
import type { Chapter, Pdf, PdfOptions } from './pdf'
import { useViewedPage, useViewerState } from './use-viewed-page'

/** Por qué no se puede ver aquí. `not_loaded` es que ha faltado el propio visor. */
export type Failure = 'password' | 'unreadable' | 'not_loaded'

interface View {
  pdf: Pdf | null
  page: number
  /** Ya se ve la primera página pedida. */
  isDrawn: boolean
  chapters: readonly Chapter[]
  failure: Failure | null
  /** Algo que conviene saber de la página en la que se está. */
  tip: string | null
}

/** El PDF abierto dentro de `box`, y cómo va. `words` son las que se marcan al abrirlo. */
export function usePdf(document: DocumentResponse, words: readonly string[]) {
  const box = useRef<HTMLDivElement>(null)
  const { page: noted = 1 } = useViewerState()
  const [firstPage] = useState(noted)
  const { parts, bytes, lost, retry } = useFileParts(document)
  const [view, setView] = useState<View>(() => newView(firstPage))
  useViewedPage(view.page)

  useEffect(() => {
    const cancel = new AbortController()
    const { signal } = cancel
    const change = (changes: Partial<View>) => {
      if (!signal.aborted) setView((before) => ({ ...before, ...changes }))
    }
    const options = { box: box.current!, parts, page: firstPage, words, signal }
    void show(options, change)
    return () => cancel.abort()
  }, [parts, firstPage, words])

  /** Con `found`, se marcan esas palabras en vez de las que hubiera. */
  const goTo = (page: number, found?: readonly string[]) => {
    const { pdf } = view
    if (!pdf) return
    const exists = found ? pdf.goToFound(page, found) : pdf.goTo(page)
    setView((before) => ({ ...before, tip: exists ? null : lastPageText(pdf.pages) }))
  }
  return { box, view, bytes, lost, retry, goTo }
}

function newView(page: number): View {
  return { pdf: null, page, isDrawn: false, chapters: [], failure: null, tip: null }
}

function lastPageText(pages: number): string {
  return pages === 1
    ? 'Este documento solo tiene una página.'
    : `Este documento tiene ${pages} páginas. Esta es la última.`
}

type Change = (changes: Partial<View>) => void

async function show(
  options: Omit<PdfOptions, 'onPage' | 'onDrawn' | 'onBrokenPage'>,
  change: Change,
) {
  change(newView(options.page))
  const viewer = await import('./pdf').catch(() => null)
  if (!viewer) return change({ failure: 'not_loaded' })
  try {
    const pdf = await viewer.openPdf({
      ...options,
      onPage: (page) => change({ page, tip: null }),
      onDrawn: () => change({ isDrawn: true }),
      onBrokenPage: (page) => change({ tip: `La página ${page} no se puede mostrar aquí.` }),
    })
    listenToZoom(options.box, pdf, options.signal)
    change({ pdf, tip: options.page > pdf.pages ? lastPageText(pdf.pages) : null })
    change({ chapters: await pdf.chapters() })
  } catch (cause) {
    change({ failure: isLocked(cause) ? 'password' : 'unreadable' })
  }
}

function isLocked(cause: unknown): boolean {
  return cause instanceof Error && cause.name === 'PasswordException'
}

import { useCallback, useEffect, useState } from 'react'

import { toApiError, type ApiError, type DownloadOptions, type FilePart } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi } from '../../lib/documents'
import { useSession } from '../../lib/session'

type ByteRange = DownloadOptions['range']
type Read = (signal: AbortSignal, range: ByteRange) => Promise<FilePart>

/**
 * Trae un fichero, entero o por partes. Si una no llega, avisa y espera a que se le pida repetirla: quien
 * la necesita solo nota que tarda, y lo que ya se veía sigue ahí (AC-211).
 */
export class FileParts {
  private waiting: (() => void)[] = []

  constructor(
    private readonly read: Read,
    private readonly onLost: (cause: unknown) => void,
  ) {}

  async bring(signal: AbortSignal, range?: ByteRange): Promise<FilePart> {
    for (;;) {
      try {
        return await this.read(signal, range)
      } catch (cause) {
        if (signal.aborted) throw cause
        this.onLost(cause)
        await new Promise<void>((resume) => this.waiting.push(resume))
      }
    }
  }

  retry() {
    const { waiting } = this
    this.waiting = []
    for (const resume of waiting) resume()
  }
}

/** Lo que hay que ver del documento, cuánto ha llegado y qué ha impedido traer el resto. */
export function useFileParts(document: DocumentResponse) {
  const isOpen = useSession().state.status === 'open'
  const [bytes, setBytes] = useState(0)
  const [lost, setLost] = useState<ApiError | null>(null)
  const [parts] = useState(() => {
    const onBytes = (count: number) => setBytes((before) => before + count)
    return new FileParts(
      (signal, range) => documentsApi.read(document, { signal, range, onBytes }),
      (cause) => setLost(toApiError(cause)),
    )
  })
  const retry = useCallback(() => {
    setLost(null)
    parts.retry()
  }, [parts])

  // Mientras se pide entrar otra vez, espera. Después sigue solo.
  const isWaitingForSession = lost?.code === 'unauthenticated'
  useEffect(() => {
    if (isOpen && isWaitingForSession) retry()
  }, [isOpen, isWaitingForSession, retry])

  return { parts, bytes, lost: isWaitingForSession ? null : lost, retry }
}

import { useEffect, useRef, useState } from 'react'

import { fieldError, toApiError, type UploadOptions } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi, type NewDocument } from '../../lib/documents'
import { isIntact, problemOf, tooLargeText } from './chosen-file'

/** Enviar un documento, ver cuánto lleva y cancelarlo. Al salir de la pantalla se cancela solo. */
export function useUpload() {
  const [sent, setSent] = useState<number | null>(null)
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])

  /** El documento ya guardado, o `null` si se ha cancelado. */
  const run = async (document: NewDocument): Promise<DocumentResponse | null> => {
    const cancel = new AbortController()
    current.current = cancel
    setSent(0)
    try {
      return await sendDocument(document, { signal: cancel.signal, onProgress: setSent })
    } catch (cause) {
      if (cancel.signal.aborted) return null
      throw cause
    } finally {
      setSent(null)
    }
  }
  return { sent, run, cancel: () => current.current?.abort() }
}

/**
 * Antes pregunta si se puede: si la sesión ha terminado o el fichero no cabe, el servidor corta el
 * envío a medias y el navegador lo toma por un fallo de la red.
 */
async function sendDocument(document: NewDocument, options: UploadOptions) {
  const { max_upload_mb: maxMb } = await documentsApi.settings(options.signal)
  const problem = problemOf(document.file, maxMb)
  if (problem !== null) throw fieldError('file', problem)
  if (!(await isIntact(document.file))) {
    throw fieldError('file', 'Ese fichero ha cambiado o ya no está. Elígelo otra vez')
  }
  try {
    return await documentsApi.upload(document, options)
  } catch (cause) {
    throw explain(cause, maxMb)
  }
}

/** Que no cabe se dice junto al fichero. */
function explain(cause: unknown, maxMb: number): unknown {
  const { code, status, message } = toApiError(cause)
  if (code === 'file_too_large') return fieldError('file', message)
  // Lo ha rechazado nginx, que no usa el formato de la API.
  return status === 413 ? fieldError('file', tooLargeText(maxMb)) : cause
}

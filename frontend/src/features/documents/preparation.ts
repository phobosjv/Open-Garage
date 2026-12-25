import type { DocumentResponse } from '../../lib/api-types'
import { openUrl } from '../../lib/documents'

interface Notice {
  text: string
  /** Si se ofrece volver a intentarlo. */
  canRetry: boolean
}

/** Un motivo que no esté aquí es de una versión más nueva del servidor. */
const REASONS: Readonly<Record<string, string>> = {
  damaged: 'El fichero está dañado y no se puede leer',
  protected: 'El PDF tiene contraseña. Sube una copia sin ella para poder buscar dentro',
  too_complex: 'Es demasiado grande para prepararlo. Puedes descargar el original',
  storage_full: 'No queda espacio para prepararlo',
}
/** Repetirlo daría lo mismo. */
const HOPELESS = ['damaged', 'protected']

/** Qué se dice de cómo va, y si se puede repetir (ING-R009). `null` si no hay nada que contar. */
export function preparationNotice(document: DocumentResponse): Notice | null {
  const { state, reason, has_text, is_partial } = document.preparation
  if (state === 'pending') return { text: pendingText(document), canRetry: false }
  if (state === 'failed') return failureNotice(reason ?? '', document.is_own)
  if (is_partial) {
    const text =
      'Hay páginas que no se han podido leer. Puedes abrirlo, pero la búsqueda no encontrará lo que dicen'
    return { text, canRetry: document.is_own }
  }
  return has_text ? null : { text: 'No tiene texto que se pueda buscar', canRetry: false }
}

function pendingText(document: DocumentResponse): string {
  return openUrl(document) === null
    ? 'Preparándolo. Ya puedes descargarlo; abrirlo aquí y buscar por dentro llegará al terminar'
    : 'Preparándolo. Ya puedes abrirlo; la búsqueda por dentro llegará al terminar'
}

function failureNotice(reason: string, isOwn: boolean): Notice {
  const canRetry = isOwn && !HOPELESS.includes(reason)
  const unknown = canRetry
    ? 'No se ha podido preparar. Vuelve a intentarlo'
    : 'No se ha podido preparar'
  return { text: REASONS[reason] ?? unknown, canRetry }
}

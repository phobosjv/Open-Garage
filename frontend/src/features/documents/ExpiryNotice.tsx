import { useCallback } from 'react'

import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi, expiryText } from '../../lib/documents'
import { useLoad } from '../../lib/use-load'
import styles from './documents.module.css'

/**
 * Si ha caducado o caduca pronto, lo dice (DOC-R018). Uno de otro taller, en la papelera o sin «Caduca»
 * nunca avisa: ni se pregunta.
 */
export function ExpiryNotice({ document }: { document: DocumentResponse }) {
  const { id, is_own, is_trashed, expires_on } = document
  if (!is_own || is_trashed || expires_on === null) return null
  return <AskedNotice key={`${id} ${expires_on}`} id={id} expiresOn={expires_on} />
}

/** Lo pregunta: si otro lo tapa, no avisa (DOC-R019). Si falla, tampoco: su fecha sigue en sus datos. */
function AskedNotice({ id, expiresOn }: { id: string; expiresOn: string }) {
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => documentsApi.expiryNotice(id, signal), [id]),
  )
  if (loaded.status !== 'ready' || loaded.data.notice === null) return null
  return (
    <div className={styles.notice}>
      <p>{expiryText(loaded.data.notice, expiresOn)}</p>
    </div>
  )
}

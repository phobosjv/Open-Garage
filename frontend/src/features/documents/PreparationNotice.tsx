import { useState } from 'react'

import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi } from '../../lib/documents'
import { useSending } from '../../lib/use-sending'
import styles from './documents.module.css'
import { preparationNotice } from './preparation'
import { useWatchPreparation } from './use-watch-preparation'

interface PreparationNoticeProps {
  document: DocumentResponse
  onChange: (document: DocumentResponse) => void
}

/** Cómo va lo que hace falta para buscar dentro. Se actualiza solo hasta que termina. */
export function PreparationNotice({ document, onChange }: PreparationNoticeProps) {
  const [isHopeless, setHopeless] = useState(false)
  const { isSending, error, send } = useSending()
  useWatchPreparation(document, onChange)
  const notice = preparationNotice(document)
  const retry = async () => {
    const after = await documentsApi.retry(document.id)
    // Si no queda ninguna página por leer, vuelve igual que estaba.
    setHopeless(after.preparation.state !== 'pending')
    onChange(after)
  }
  return (
    // Siempre está, aunque vacío: si no, un lector de pantalla no anunciaría lo que aparece dentro.
    <div role="status" className={notice ? styles.notice : styles.empty}>
      {notice && <p>{isHopeless ? 'No se puede leer nada más de este documento' : notice.text}.</p>}
      {error && <ErrorNotice error={error} />}
      {notice?.canRetry && !isHopeless && (
        <Button look="action" disabled={isSending} onClick={() => void send(retry)}>
          Volver a intentarlo
        </Button>
      )}
    </div>
  )
}

import { useState } from 'react'

import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { isNotFound } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi } from '../../lib/documents'
import { useForgetDocuments } from '../../lib/search-memory'
import { useRole } from '../../lib/session'
import { useSending } from '../../lib/use-sending'
import { canManage } from './document-draft'
import styles from './documents.module.css'

interface TrashActionsProps {
  document: DocumentResponse
  onRecovered: (document: DocumentResponse) => void
  onDeleted: () => void
}

/** Lo que se puede hacer con uno de la papelera, en su ficha y en la lista. */
export function TrashActions({ document, onRecovered, onDeleted }: TrashActionsProps) {
  const [isAsking, setAsking] = useState(false)
  const canDelete = canManage(document, useRole())
  return (
    <div className={styles.add}>
      <RecoverButton id={document.id} onRecovered={onRecovered}>
        Recuperar
      </RecoverButton>
      {canDelete && (
        <Button look="link" onClick={() => setAsking(true)}>
          Eliminar para siempre
        </Button>
      )}
      {isAsking && (
        <DeleteForever document={document} onClose={() => setAsking(false)} onDeleted={onDeleted} />
      )}
    </div>
  )
}

interface RecoverButtonProps {
  id: string
  onRecovered: (document: DocumentResponse) => void
  children: string
}

export function RecoverButton({ id, onRecovered, children }: RecoverButtonProps) {
  const { isSending, error, send } = useSending()
  const forgetDocuments = useForgetDocuments()
  const recover = async () => {
    const recovered = await documentsApi.change(id, { is_trashed: false })
    forgetDocuments()
    onRecovered(recovered)
  }
  return (
    <>
      {error && <ErrorNotice error={error} />}
      <Button look="link" disabled={isSending} onClick={() => void send(recover)}>
        {children}
      </Button>
    </>
  )
}

interface DeleteForeverProps {
  document: DocumentResponse
  onClose: () => void
  onDeleted: () => void
}

function DeleteForever({ document: { id, title }, onClose, onDeleted }: DeleteForeverProps) {
  const remove = async () => {
    try {
      await documentsApi.remove(id)
    } catch (cause) {
      // Alguien se ha adelantado: ya está como se quería.
      if (!isNotFound(cause)) throw cause
    }
    onDeleted()
  }
  return (
    <ConfirmDialog
      title="¿Eliminarlo para siempre?"
      keep="Dejarlo en la papelera"
      action="Eliminar para siempre"
      onConfirm={remove}
      onClose={onClose}
    >
      <p>
        Se pierden el fichero de «{title}», sus anotaciones y sus vínculos con coches y modelos. No
        se puede deshacer.
      </p>
      <p>Si alguna vez se compartió, otros talleres pueden haberlo usado.</p>
    </ConfirmDialog>
  )
}

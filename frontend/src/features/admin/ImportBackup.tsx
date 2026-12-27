import { useEffect, useRef, useState } from 'react'

import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { FileButton } from '../../components/FileButton'
import { fieldError, toApiError, type ApiError } from '../../lib/api'
import {
  backupsApi,
  importProblem,
  spaceText,
  type BackupRequest,
  type BackupStatus,
} from '../../lib/backups'
import styles from './backups.module.css'

interface ImportBackupProps {
  status: BackupStatus
  onImport: (request: BackupRequest) => void
}

/** Subir una copia exportada. Al llegar, `copias` la comprueba y la añade a la lista. */
export function ImportBackup({ status, onImport }: ImportBackupProps) {
  const { sending, error, start, cancel } = useImport(status, onImport)
  const box = useFocusOnChange(sending !== null)
  return (
    <section className={styles.section}>
      <h2>Importar una copia</h2>
      <p>
        Una exportada desde esta instalación, o desde otra con la misma clave de cifrado. Sale en la
        lista como «Importada», y desde ahí se restaura.
      </p>
      {error && <ErrorNotice error={error} />}
      <div ref={box} tabIndex={-1} className={styles.sending}>
        {sending === null ? (
          <div>
            <FileButton look="second" accept=".bin" onPick={start}>
              Elegir el fichero
            </FileButton>
          </div>
        ) : (
          <Progress {...sending} onCancel={cancel} />
        )}
      </div>
    </section>
  )
}

interface Sending {
  file: File
  /** Cuánto se ha enviado, de 0 a 1. */
  sent: number
}

/** Comprobarlo, enviarlo, ver cuánto lleva y cancelarlo. Al salir de la pantalla se cancela solo. */
function useImport(status: BackupStatus, onImport: (request: BackupRequest) => void) {
  const [sending, setSending] = useState<Sending | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])

  const start = async (file: File) => {
    setError(null)
    const problem = await importProblem(file, status)
    if (problem !== null) return setError(fieldError('file', problem))
    const cancel = new AbortController()
    current.current = cancel
    setSending({ file, sent: 0 })
    try {
      const onProgress = (sent: number) => setSending({ file, sent })
      onImport(await backupsApi.import(file, { signal: cancel.signal, onProgress }))
    } catch (cause) {
      const failure = toApiError(cause)
      // De una sesión terminada ya avisa la ventana para volver a entrar.
      if (!cancel.signal.aborted && failure.code !== 'unauthenticated') setError(failure)
    } finally {
      current.current = null
      setSending(null)
    }
  }
  return {
    sending,
    error,
    start: (file: File) => void start(file),
    cancel: () => current.current?.abort(),
  }
}

/**
 * El botón pulsado desaparece al empezar y al terminar: el teclado va a lo que ocupa su sitio. Si ha
 * salido bien, ya está en el aviso de arriba, y ahí se queda.
 */
function useFocusOnChange(isSending: boolean) {
  const box = useRef<HTMLDivElement>(null)
  const last = useRef(isSending)
  useEffect(() => {
    if (last.current === isSending) return
    last.current = isSending
    if (isSending) return box.current?.focus()
    const focused = document.activeElement
    const isLost = focused === document.body || box.current?.contains(focused)
    if (isLost) box.current?.querySelector('input')?.focus()
  }, [isSending])
  return box
}

function Progress({ file, sent, onCancel }: Sending & { onCancel: () => void }) {
  // Una vez enviado, cancelar no serviría: el servidor lo puede haber guardado ya.
  if (sent === 1) {
    return (
      <>
        <p>Enviado. Guardándolo en el servidor…</p>
        <progress aria-label="Guardando" />
      </>
    )
  }
  return (
    <>
      <p>
        Subiendo: {Math.floor(sent * 100)} %, {spaceText(file.size * sent)} de{' '}
        {spaceText(file.size)}
      </p>
      <progress aria-label="Subiendo" value={sent} />
      <p className={styles.notes}>No cierres esta página hasta que termine.</p>
      <div>
        <Button look="second" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </>
  )
}

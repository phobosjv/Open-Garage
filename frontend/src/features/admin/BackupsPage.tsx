import { useEffect, useRef, useState } from 'react'

import { Button } from '../../components/Button'
import { DoneNotice } from '../../components/DoneNotice'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { Row, Rows } from '../../components/Rows'
import { ifExists } from '../../lib/api'
import {
  backupsApi,
  originText,
  spaceText,
  type Backup,
  type BackupRequest,
  type BackupStatus as Status,
} from '../../lib/backups'
import { dayOf } from '../../lib/dates'
import { DISCONNECTED } from '../../lib/destinations'
import { useLoad } from '../../lib/use-load'
import { usePages, type Page as Listed } from '../../lib/use-pages'
import { useSending } from '../../lib/use-sending'
import { BackupStatus } from './BackupStatus'
import styles from './backups.module.css'
import { DestinationSection } from './DestinationSection'
import { ExportSection } from './ExportSection'
import { ImportBackup } from './ImportBackup'
import { RestoreDialog } from './RestoreDialog'

const PAGE_SIZE = 20
/** Mientras haya encargos, cada cuánto se pregunta cómo van (ops_contracts.md, «Web»). */
export const WATCH_MS = 5_000

const loadBackups = (offset: number, signal?: AbortSignal) =>
  backupsApi.list({ limit: PAGE_SIZE, offset }, signal)
const loadExport = (signal?: AbortSignal) => ifExists(backupsApi.currentExport(signal))

type Done =
  'backup' | 'restore' | 'export' | 'import' | 'connect' | 'upload' | 'fetch' | 'disconnect'

const DONE_TEXTS: Record<Done, string> = {
  backup: 'Copia pedida. Saldrá la primera de la lista al terminar.',
  restore: 'Restauración pedida. En unos segundos, la web dirá que se está restaurando.',
  export: 'Exportación pedida. Al terminar, se descarga desde «Exportación».',
  import: 'Copia subida. Si pasa la comprobación, sale en la lista como «Importada».',
  connect:
    'Datos guardados. Se están probando: al terminar, «Fuera del servidor» dice el destino, o arriba sale el motivo si no vale.',
  upload: 'Subida pedida. Al terminar, «Última subida» dirá la hora.',
  fetch: 'Copia pedida al destino. Al terminar, sale en la lista como «Traída del destino».',
  disconnect: 'Destino desconectado. Lo que había allí sigue allí.',
}

export function BackupsPage() {
  const { status, backups, exported, requests, done, add, disconnected } = useBackups()
  const [doomed, setDoomed] = useState<Backup | null>(null)
  return (
    <Page title="Copias de seguridad" parent="/administracion">
      {done && (
        <DoneNotice key={done}>
          <p>{DONE_TEXTS[done]}</p>
        </DoneNotice>
      )}
      <Loaded from={status.loaded}>{(data: Status) => <BackupStatus status={data} />}</Loaded>
      <TakeBackup
        isTaking={requests.some(({ kind }) => kind === 'backup')}
        onTake={add('backup')}
      />
      <BackupList
        backups={backups}
        isExporting={requests.some(({ kind }) => kind === 'export')}
        onExport={add('export')}
        onRestore={setDoomed}
      />
      {/* Si no se sabe cómo está, el fallo ya sale arriba: aquí sería repetirlo. */}
      {status.loaded.status === 'ready' && (
        <>
          <ExportSection current={exported.loaded} />
          <DestinationSection
            status={status.loaded.data}
            onRequest={add}
            onDisconnect={disconnected}
          />
          <ImportBackup status={status.loaded.data} onImport={add('import')} />
        </>
      )}
      {doomed && (
        <RestoreDialog backup={doomed} onRestore={add('restore')} onClose={() => setDoomed(null)} />
      )}
    </Page>
  )
}

/** El estado, la lista y la exportación, al día mientras haya encargos. */
function useBackups() {
  const status = useLoad(backupsApi.status)
  const backups = usePages(loadBackups)
  const exported = useLoad(loadExport)
  const [done, setDone] = useState<Done | null>(null)
  const requests = status.loaded.status === 'ready' ? status.loaded.data.requests : []

  /** Lo que se ha pedido, para seguirlo y decirlo. */
  const add = (what: Done) => (request: BackupRequest) => {
    status.change((now) => ({ ...now, requests: [...now.requests, request] }))
    setDone(what)
  }
  useWatchRequests(requests, async (signal) => {
    const now = await backupsApi.status(signal)
    // Al terminar uno, puede haber una copia nueva, o una menos (AC-403). La lista se pide antes de
    // guardar nada: sin encargos se deja de vigilar, y eso cancelaría lo que aún no ha llegado.
    const ended = requests.filter(({ id }) => !now.requests.some((one) => one.id === id))
    const list = ended.length > 0 ? await loadBackups(0, signal) : null
    const hasExported = ended.some(({ kind }) => kind === 'export')
    const current = hasExported ? await loadExport(signal) : undefined
    status.setData(now)
    if (list) backups.setData(list)
    if (current !== undefined) exported.setData(current)
  })
  /** Sin destino no hay nada que ver de él: ni sus copias, ni ninguna de aquí «también fuera». */
  const disconnected = () => {
    status.change((now) => ({ ...now, destination: { ...now.destination, ...DISCONNECTED } }))
    const listed = backups.loaded.status === 'ready' ? backups.loaded.data.items : []
    for (const { id } of listed.filter(({ in_drive }) => in_drive)) {
      backups.update(id, { in_drive: false })
    }
    setDone('disconnect')
  }
  return { status, backups, exported, requests, done, add, disconnected }
}

interface TakeBackupProps {
  /** Ya hay una pedida: otra igual no serviría de nada. */
  isTaking: boolean
  onTake: (request: BackupRequest) => void
}

function TakeBackup({ isTaking, onTake }: TakeBackupProps) {
  const { isSending, error, send } = useSending()
  return (
    <>
      {error && <ErrorNotice error={error} />}
      <Button
        disabled={isTaking || isSending}
        onClick={() => void send(async () => onTake(await backupsApi.take()))}
      >
        Hacer una copia ahora
      </Button>
    </>
  )
}

interface BackupListProps {
  backups: ReturnType<typeof usePages<Listed<Backup>>>
  /** Ya hay una pedida: otra la sustituiría antes de poder descargarla. */
  isExporting: boolean
  onExport: (request: BackupRequest) => void
  onRestore: (backup: Backup) => void
}

function BackupList({ backups, isExporting, onExport, onRestore }: BackupListProps) {
  const { loaded, more } = backups
  const { isSending, error, send } = useSending()
  const exportOne = (id: string) => send(async () => onExport(await backupsApi.export(id)))
  return (
    <section className={styles.section}>
      <h2>Copias del servidor</h2>
      {error && <ErrorNotice error={error} />}
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={more}>
            <Rows>
              {page.items.map((backup) => (
                <Row key={backup.id} title={backup.label} note={noteOf(backup)}>
                  <div className={styles.actions}>
                    <Button
                      look="action"
                      disabled={isExporting || isSending}
                      onClick={() => void exportOne(backup.id)}
                    >
                      Exportar
                    </Button>
                    <Button look="danger" onClick={() => onRestore(backup)}>
                      Restaurar
                    </Button>
                  </div>
                </Row>
              ))}
            </Rows>
          </Growing>
        )}
      </Loaded>
    </section>
  )
}

/** «Diaria, 110 MB, también fuera. Se borra el 3 de enero de 2027». */
function noteOf({ origin, bytes, in_drive, expires_at }: Backup): string {
  const parts = [originText(origin)]
  if (bytes !== null) parts.push(spaceText(bytes))
  if (in_drive) parts.push('también fuera')
  const note = parts.join(', ')
  return expires_at === null ? note : `${note}. Se borra el ${dayOf(expires_at)}`
}

/**
 * Mientras haya encargos, pregunta cómo van, solo si se está viendo la página. Si una vez falla, ya lo
 * dirá la siguiente. Si es que se está restaurando, la web entera lo dice.
 */
function useWatchRequests(
  requests: readonly BackupRequest[],
  ask: (signal: AbortSignal) => Promise<void>,
) {
  const latest = useRef(ask)
  useEffect(() => {
    latest.current = ask
  })
  const isWaiting = requests.length > 0

  useEffect(() => {
    if (!isWaiting) return
    const stop = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    const next = () => {
      if (!stop.signal.aborted) timer = setTimeout(askNow, WATCH_MS)
    }
    const askNow = () => {
      const isSeen = document.visibilityState === 'visible'
      if (!isSeen) return next()
      latest.current(stop.signal).then(next, next)
    }
    next()
    return () => {
      clearTimeout(timer)
      stop.abort()
    }
  }, [isWaiting])
}

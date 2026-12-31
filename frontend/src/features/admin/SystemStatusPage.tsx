import { useState } from 'react'

import { Button } from '../../components/Button'
import { DoneNotice } from '../../components/DoneNotice'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { ApiError } from '../../lib/api'
import {
  DIFFERENT_VERSIONS,
  diskText,
  failureText,
  holdsText,
  problemsOf,
  serviceName,
  serviceText,
  systemApi,
  type Disk,
  type Queue,
  type Service,
  type SystemStatus,
} from '../../lib/system'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { Facts } from './BackupStatus'
import styles from './system.module.css'

interface Looked {
  status: SystemStatus
  queue: Queue
}

/** El estado y la cola, a la vez: la pantalla los enseña juntos. */
const lookAll = async (signal?: AbortSignal): Promise<Looked> => {
  const [status, queue] = await Promise.all([systemApi.status(signal), systemApi.queue(signal)])
  return { status, queue }
}

interface SystemStatusPageProps {
  /** La de esta web, para compararla con la del servidor (SYS-R006). La lleva app/. */
  webVersion: string
}

/** Cómo va la instalación: el espacio, la cola, los servicios y la versión (system_contracts.md). */
export function SystemStatusPage({ webVersion }: SystemStatusPageProps) {
  const { loaded, setData, change } = useLoad(lookAll)
  const looking = useSending()
  // Lo que ya se ve sigue ahí mientras se mira otra vez: el botón no desaparece bajo el teclado.
  const lookAgain = () => void looking.send(async () => setData(await lookAll()))
  return (
    <Page title="Estado del sistema" parent="/administracion">
      {loaded.status === 'failed' ? (
        <NotLooked error={loaded.error} onLook={loaded.retry} />
      ) : (
        <Loaded from={loaded}>
          {(looked) => (
            <>
              <Problems
                problems={problemsOf(looked.status, webVersion)}
                error={looking.error}
                onLook={lookAgain}
              />
              <Space disks={looked.status.disks} />
              <QueueSection
                queue={looked.queue}
                onQueue={(queue) => change((now) => ({ ...now, queue }))}
              />
              <Services services={looked.status.services} />
              <Versions status={looked.status} webVersion={webVersion} />
            </>
          )}
        </Loaded>
      )}
    </Page>
  )
}

/** Sin respuesta, no se sabe nada: callarse haría creer que todo va bien (AC-202). */
function NotLooked({ error, onLook }: { error: ApiError; onLook: () => void }) {
  return (
    <div role="alert" className={styles.failed}>
      <p>
        No se ha podido mirar el estado. {error.message}
        {error.requestId && (
          <>
            {' '}
            <code className={styles.request}>{error.requestId}</code>
          </>
        )}
      </p>
      <Button look="second" onClick={onLook}>
        Volver a mirar
      </Button>
    </div>
  )
}

interface ProblemsProps {
  problems: readonly string[]
  error: ApiError | null
  onLook: () => void
}

/** Arriba, lo que va mal: lo mismo que el aviso del inicio. Se anuncia al cargar y al volver a mirar. */
function Problems({ problems, error, onLook }: ProblemsProps) {
  return (
    <>
      <div role="alert" className={styles.problems}>
        {problems.length > 0 && (
          <ul role="list">
            {problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        )}
      </div>
      {error && <ErrorNotice error={error} />}
      <div>
        <Button look="second" onClick={onLook}>
          Volver a mirar
        </Button>
      </div>
    </>
  )
}

function Space({ disks }: { disks: readonly Disk[] }) {
  return (
    <section className={styles.section}>
      <h2>Espacio</h2>
      <Facts facts={disks.map((disk) => [holdsText(disk.holds), diskText(disk)])} />
    </section>
  )
}

interface QueueSectionProps {
  queue: Queue
  onQueue: (queue: Queue) => void
}

/** Lo de todos los talleres, contado: nunca de qué documento es cada uno (JOB-R007). */
function QueueSection({ queue, onQueue }: QueueSectionProps) {
  const retrying = useSending()
  const [isRetried, setRetried] = useState(false)
  const retry = () =>
    void retrying.send(async () => {
      onQueue(await systemApi.retry())
      setRetried(true)
    })
  const facts: [string, string][] = [
    ['Pendientes', String(queue.pending)],
    ['En curso', String(queue.running)],
    ['Fallidos', String(queue.failed)],
  ]
  return (
    <section className={styles.section}>
      <h2>Documentos por preparar</h2>
      {isRetried && (
        <DoneNotice>
          <p>Los que fallaron han vuelto a la cola.</p>
        </DoneNotice>
      )}
      <Facts facts={facts} />
      <Failures queue={queue} />
      {retrying.error && <ErrorNotice error={retrying.error} />}
      <div>
        <Button look="action" disabled={queue.failed === 0} onClick={retry}>
          Reintentar los fallidos
        </Button>
      </div>
    </section>
  )
}

function Failures({ queue }: { queue: Queue }) {
  if (queue.failures.length === 0) return null
  return (
    <ul role="list" className={styles.failures} aria-label="Por qué fallaron">
      {queue.failures.map(({ reason, count }) => (
        <li key={reason}>
          {failureText(reason)}: {count}
        </li>
      ))}
    </ul>
  )
}

function Services({ services }: { services: readonly Service[] }) {
  const facts = services.map((service): [string, string] => [
    serviceName(service.name),
    serviceText(service),
  ])
  return (
    <section className={styles.section}>
      <h2>Servicios</h2>
      <Facts facts={facts} />
    </section>
  )
}

function Versions({ status, webVersion }: { status: SystemStatus; webVersion: string }) {
  const facts: [string, string][] = [
    ['Servidor', status.version],
    ['Web', webVersion],
  ]
  return (
    <section className={styles.section}>
      <h2>Versión</h2>
      <Facts facts={facts} />
      {status.version !== webVersion && <p>{DIFFERENT_VERSIONS}</p>}
      <p>
        {status.database.up_to_date
          ? 'Base de datos al día.'
          : 'La base de datos no está al día: hay que terminar la actualización.'}
      </p>
    </section>
  )
}

import { Notice } from '../../components/DoneNotice'
import {
  backupText,
  destinationText,
  kindText,
  reasonText,
  requestText,
  spaceText,
  type BackupStatus as Status,
} from '../../lib/backups'
import { dayAndTimeOf } from '../../lib/dates'
import styles from './backups.module.css'

/** Cómo están las copias: la última y la próxima, el sitio, la clave, el destino y lo que se hace. */
export function BackupStatus({ status }: { status: Status }) {
  const facts: [string, string][] = [
    ['Última copia', status.last_backup ? backupText(status.last_backup) : 'Todavía ninguna'],
    ['Próxima copia diaria', dayAndTimeOf(status.next_daily_at)],
    ['Espacio libre', spaceText(status.free_bytes)],
    ['Clave de cifrado', keyText(status)],
    ['Destino', destinationText(status.destination)],
  ]
  return (
    <>
      {status.last_failure && <LastFailure failure={status.last_failure} />}
      <Facts facts={facts} />
      {/* Un lector de pantalla dice cómo avanza sin tener que buscarlo (AC-403). */}
      <div role="status" className={styles.requests}>
        {status.requests.length > 0 && (
          <ul role="list">
            {status.requests.map((request) => (
              <li key={request.id}>{requestText(request)}</li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}

/** Cada dato con su nombre delante. Si no caben los dos, el dato pasa debajo. */
export function Facts({ facts }: { facts: readonly [string, string][] }) {
  return (
    <dl className={styles.data}>
      {facts.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

function keyText({ has_key, key_changed }: Status): string {
  if (!has_key) return 'Falta. Sin ella no se puede exportar ni subir al destino'
  return key_changed
    ? 'Ha cambiado: lo subido antes al destino no se abre con ella'
    : 'Está en el servidor'
}

function LastFailure({ failure }: { failure: NonNullable<Status['last_failure']> }) {
  return (
    <Notice>
      <p>
        El {dayAndTimeOf(failure.at)}, falló al {kindText(failure.kind)}.{' '}
        {reasonText(failure.reason)}
      </p>
    </Notice>
  )
}

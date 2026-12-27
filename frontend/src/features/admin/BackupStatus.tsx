import { Notice } from '../../components/DoneNotice'
import {
  backupText,
  driveText,
  kindText,
  reasonText,
  requestText,
  spaceText,
  type BackupStatus as Status,
} from '../../lib/backups'
import { dayAndTimeOf } from '../../lib/dates'
import styles from './backups.module.css'

/** Cómo están las copias: la última y la próxima, el sitio, la clave, Drive y lo que se está haciendo. */
export function BackupStatus({ status }: { status: Status }) {
  const facts: [string, string][] = [
    ['Última copia', status.last_backup ? backupText(status.last_backup) : 'Todavía ninguna'],
    ['Próxima copia diaria', dayAndTimeOf(status.next_daily_at)],
    ['Espacio libre', spaceText(status.free_bytes)],
    ['Clave de cifrado', keyText(status)],
    ['Google Drive', driveText(status.destination)],
  ]
  return (
    <>
      {status.last_failure && <LastFailure failure={status.last_failure} />}
      <dl className={styles.data}>
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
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

function keyText({ has_key, key_changed }: Status): string {
  if (!has_key) return 'Falta. Sin ella no se puede exportar ni subir a Drive'
  return key_changed ? 'Ha cambiado desde la última subida a Drive' : 'Está en el servidor'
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

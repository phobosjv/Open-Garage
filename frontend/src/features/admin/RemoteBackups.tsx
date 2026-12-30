import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Row, Rows } from '../../components/Rows'
import type { BackupRequest } from '../../lib/backups'
import { destinationsApi, remoteBackupText } from '../../lib/destinations'
import { useSending } from '../../lib/use-sending'
import styles from './backups.module.css'

interface RemoteBackupsProps {
  /** Las que hay en el destino, la más reciente primero. */
  ids: readonly string[]
  /** Las que ya se ha pedido traer: pedirlas otra vez no serviría de nada. */
  asked: ReadonlySet<string | null>
  /** Lo de allí se subió con otra clave: no se ve, porque con esta no se abre (AC-111). */
  isKeyChanged: boolean
  onFetch: (request: BackupRequest) => void
}

/** Las copias que hay en el destino, para traer al servidor la que haga falta (AC-011). */
export function RemoteBackups({ ids, asked, isKeyChanged, onFetch }: RemoteBackupsProps) {
  const { isSending, error, send } = useSending()
  const fetchOne = (id: string) => send(async () => onFetch(await destinationsApi.fetch(id)))
  return (
    <>
      <h3>Copias en el destino</h3>
      {error && <ErrorNotice error={error} />}
      {ids.length === 0 ? (
        <p>{isKeyChanged ? KEY_CHANGED : NONE}</p>
      ) : (
        <>
          <Rows>
            {ids.map((id) => (
              <Row key={id} {...remoteBackupText(id)}>
                <div className={styles.actions}>
                  <Button
                    look="action"
                    disabled={isSending || asked.has(id)}
                    onClick={() => void fetchOne(id)}
                  >
                    Traer al servidor
                  </Button>
                </div>
              </Row>
            ))}
          </Rows>
          <p className={styles.notes}>
            Una traída sale en la lista del servidor durante dos días, y desde ahí se restaura. Solo
            se bajan los ficheros que no están ya en el servidor.
          </p>
        </>
      )}
    </>
  )
}

const NONE = 'Ninguna todavía. Se sube sola cada copia nueva.'
const KEY_CHANGED =
  'Lo que hay allí se subió con otra clave de cifrado, y con esta no se abre. La próxima subida va a otra carpeta, y aquello no se toca.'

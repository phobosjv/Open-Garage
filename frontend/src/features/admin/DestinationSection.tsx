import { useState } from 'react'

import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import type { BackupRequest, BackupStatus } from '../../lib/backups'
import { destinationFacts, destinationsApi, type Destination } from '../../lib/destinations'
import { useSending } from '../../lib/use-sending'
import { Facts } from './BackupStatus'
import styles from './backups.module.css'
import { ConnectButton } from './DestinationForm'
import { RemoteBackups } from './RemoteBackups'

interface DestinationSectionProps {
  status: BackupStatus
  /** Para seguir lo que se ha pedido, y decirlo. */
  onRequest: (what: 'connect' | 'upload' | 'fetch') => (request: BackupRequest) => void
  /** Ya está desconectado: lo que se ve de él tiene que dejar de verse. */
  onDisconnect: () => void
}

/** Dónde se suben las copias, fuera de este servidor (ADR-0025), y lo que hay allí. */
export function DestinationSection(props: DestinationSectionProps) {
  const { status, onRequest, onDisconnect } = props
  const { destination, requests } = status
  const isPending = (kind: string) => requests.some((one) => one.kind === kind)
  const asked = requests.filter(({ kind }) => kind === 'fetch')
  return (
    <section className={styles.section}>
      <h2>Fuera del servidor</h2>
      {destination.connected ? (
        <>
          <Connected
            destination={destination}
            isUploading={isPending('upload')}
            isTesting={isPending('connect')}
            onConnect={onRequest('connect')}
            onUpload={onRequest('upload')}
            onDisconnect={onDisconnect}
          />
          <RemoteBackups
            ids={destination.remote_backups}
            asked={new Set(asked.map(({ backup_id }) => backup_id))}
            isKeyChanged={status.key_changed}
            onFetch={onRequest('fetch')}
          />
        </>
      ) : (
        <NotConnected isTesting={isPending('connect')} onConnect={onRequest('connect')} />
      )}
    </section>
  )
}

interface NotConnectedProps {
  isTesting: boolean
  onConnect: (request: BackupRequest) => void
}

function NotConnected({ isTesting, onConnect }: NotConnectedProps) {
  return (
    <>
      <p>
        Sin destino, las copias solo están en este servidor: si se estropea su disco, se pierden con
        él. Mientras tanto, exporta una de vez en cuando y guárdala en otro sitio.
      </p>
      <div className={styles.actions}>
        <ConnectButton isChange={false} isTesting={isTesting} onConnect={onConnect} />
      </div>
    </>
  )
}

interface ConnectedProps {
  destination: Destination
  /** Ya hay una pedida: otra igual no serviría de nada. */
  isUploading: boolean
  /** Se está probando otro, que lo sustituirá si funciona. */
  isTesting: boolean
  onConnect: (request: BackupRequest) => void
  onUpload: (request: BackupRequest) => void
  onDisconnect: () => void
}

function Connected(props: ConnectedProps) {
  const { destination, isUploading, isTesting, onConnect, onUpload, onDisconnect } = props
  const { isSending, error, send } = useSending()
  return (
    <>
      <p>Cada copia nueva se sube sola, cifrada, a este destino.</p>
      <Facts facts={destinationFacts(destination)} />
      {error && <ErrorNotice error={error} />}
      <div className={styles.actions}>
        <Button
          look="second"
          disabled={isUploading || isSending}
          onClick={() => void send(async () => onUpload(await destinationsApi.upload()))}
        >
          Subir ahora
        </Button>
        <ConnectButton isChange isTesting={isTesting} onConnect={onConnect} />
        <DisconnectButton onDisconnect={onDisconnect} />
      </div>
    </>
  )
}

/** Pregunta antes (WEB-R009): los datos de acceso solo vuelven escribiéndolos otra vez. */
function DisconnectButton({ onDisconnect }: { onDisconnect: () => void }) {
  const [isAsking, setAsking] = useState(false)
  const disconnect = async () => {
    await destinationsApi.disconnect()
    setAsking(false)
    onDisconnect()
  }
  return (
    <>
      <Button look="danger" onClick={() => setAsking(true)}>
        Desconectar
      </Button>
      {isAsking && (
        <ConfirmDialog
          title="¿Desconectar el destino?"
          keep="Dejarlo conectado"
          action="Desconectar"
          onConfirm={disconnect}
          onClose={() => setAsking(false)}
        >
          <p>Se borran de este servidor sus datos de acceso, y ya no se sube nada más.</p>
          <p>Lo que hay allí no se borra. Para conectarlo otra vez hay que volver a escribirlos.</p>
        </ConfirmDialog>
      )}
    </>
  )
}

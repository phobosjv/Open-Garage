import { useState } from 'react'

import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import type { BackupRequest, BackupStatus } from '../../lib/backups'
import { destinationFacts, destinationsApi, type Destination } from '../../lib/destinations'
import { useSending } from '../../lib/use-sending'
import { Facts } from './BackupStatus'
import styles from './backups.module.css'
import { RemoteBackups } from './RemoteBackups'

interface DestinationSectionProps {
  status: BackupStatus
  onUpload: (request: BackupRequest) => void
  onFetch: (request: BackupRequest) => void
  /** Ya está desconectado: lo que se ve de él tiene que dejar de verse. */
  onDisconnect: () => void
}

/** Dónde se suben las copias, fuera de este servidor (ADR-0025), y lo que hay allí. */
export function DestinationSection(props: DestinationSectionProps) {
  const { status, onUpload, onFetch, onDisconnect } = props
  const { destination, requests } = status
  const asked = requests.filter(({ kind }) => kind === 'fetch')
  return (
    <section className={styles.section}>
      <h2>Fuera del servidor</h2>
      {destination.connected ? (
        <>
          <Connected
            destination={destination}
            isUploading={requests.some(({ kind }) => kind === 'upload')}
            onUpload={onUpload}
            onDisconnect={onDisconnect}
          />
          <RemoteBackups
            ids={destination.remote_backups}
            asked={new Set(asked.map(({ backup_id }) => backup_id))}
            isKeyChanged={status.key_changed}
            onFetch={onFetch}
          />
        </>
      ) : (
        <p>
          Sin destino, las copias solo están en este servidor: si se estropea su disco, se pierden
          con él. Mientras tanto, exporta una de vez en cuando y guárdala en otro sitio.
        </p>
      )}
    </section>
  )
}

interface ConnectedProps {
  destination: Destination
  /** Ya hay una pedida: otra igual no serviría de nada. */
  isUploading: boolean
  onUpload: (request: BackupRequest) => void
  onDisconnect: () => void
}

function Connected({ destination, isUploading, onUpload, onDisconnect }: ConnectedProps) {
  const { isSending, error, send } = useSending()
  const [isAsking, setAsking] = useState(false)
  const disconnect = async () => {
    await destinationsApi.disconnect()
    setAsking(false)
    onDisconnect()
  }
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
        <Button look="danger" onClick={() => setAsking(true)}>
          Desconectar
        </Button>
      </div>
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

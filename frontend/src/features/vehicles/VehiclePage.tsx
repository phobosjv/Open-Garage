import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'

import { Button, ButtonLink, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { UploadLink } from '../../components/UploadLink'
import { AddPhoto, VehiclePhoto } from '../../components/VehicleCard'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { engineText, modelTitle, vehiclesApi, type Vehicle } from '../../lib/vehicles'
import { VehicleDocuments } from './VehicleDocuments'
import styles from './vehicles.module.css'

export function VehiclePage() {
  const { id = '' } = useParams()
  const { loaded, setData } = useLoad(
    useCallback((signal: AbortSignal) => vehiclesApi.get(id, signal), [id]),
  )
  if (loaded.status === 'ready') return <VehicleSheet vehicle={loaded.data} onChange={setData} />
  return (
    <Page title="Coche" parent="/coches">
      <Loaded from={loaded}>{() => null}</Loaded>
    </Page>
  )
}

interface VehicleSheetProps {
  vehicle: Vehicle
  onChange: (vehicle: Vehicle) => void
}

function VehicleSheet({ vehicle, onChange }: VehicleSheetProps) {
  const { id } = vehicle
  const [justDone, setJustDone] = useState(false)
  const { isSending, error, send } = useSending()
  const setArchived = (is_archived: boolean) =>
    void send(async () => {
      onChange(await vehiclesApi.change(id, { is_archived }))
      setJustDone(true)
    })
  const forgetPhoto = () => onChange({ ...vehicle, photo_url: null })

  return (
    <Page
      title={vehicle.alias}
      tabTitle="Coche"
      parent="/coches"
      actions={<Actions vehicle={vehicle} onArchive={setArchived} onPhotoRemoved={forgetPhoto} />}
      footer={<UploadLink vehicleId={id} />}
      isAlias
      hero={(heading) => <Hero vehicle={vehicle}>{heading}</Hero>}
    >
      {error && <ErrorNotice error={error} />}
      {vehicle.is_archived ? (
        <ArchivedNotice
          justDone={justDone}
          isSending={isSending}
          onRecover={() => setArchived(false)}
        />
      ) : (
        justDone && <RecoveredNotice />
      )}
      <VehicleData vehicle={vehicle} />
      <VehicleDocuments id={id} alias={vehicle.alias} />
    </Page>
  )
}

function Hero({ vehicle: { id, photo_url }, children }: { vehicle: Vehicle; children: ReactNode }) {
  return (
    <div className={styles.hero}>
      {photo_url === null ? <AddPhoto vehicleId={id} /> : <VehiclePhoto url={photo_url} />}
      {children}
    </div>
  )
}

interface ActionsProps {
  vehicle: Vehicle
  onArchive: (isArchived: boolean) => void
  onPhotoRemoved: () => void
}

function Actions({ vehicle, onArchive, onPhotoRemoved }: ActionsProps) {
  const [open, setOpen] = useState<'menu' | 'remove-photo' | null>(null)
  const close = () => setOpen(null)
  const archive = () => {
    close()
    onArchive(!vehicle.is_archived)
  }
  return (
    <>
      <IconButton icon="more" label="Más opciones" onClick={() => setOpen('menu')} />
      {open === 'menu' && (
        <Dialog title={vehicle.alias} onClose={close}>
          <ButtonLink to={`/coches/${vehicle.id}/editar`}>Corregir datos</ButtonLink>
          {vehicle.photo_url !== null && (
            <>
              <ButtonLink to={`/coches/${vehicle.id}/foto`}>Cambiar foto</ButtonLink>
              <Button look="link" onClick={() => setOpen('remove-photo')}>
                Quitar foto
              </Button>
            </>
          )}
          <Button look="link" onClick={archive}>
            {vehicle.is_archived ? 'Recuperar' : 'Archivar'}
          </Button>
        </Dialog>
      )}
      {open === 'remove-photo' && (
        <RemovePhoto vehicleId={vehicle.id} onClose={close} onRemoved={onPhotoRemoved} />
      )}
    </>
  )
}

interface RemovePhotoProps {
  vehicleId: string
  onClose: () => void
  onRemoved: () => void
}

/** Se pregunta porque no se puede deshacer (WEB-R009). */
function RemovePhoto({ vehicleId, onClose, onRemoved }: RemovePhotoProps) {
  const { isSending, error, send } = useSending()
  const remove = async () => {
    await vehiclesApi.removePhoto(vehicleId)
    onRemoved()
    onClose()
  }
  return (
    <Dialog title="¿Quitar la foto?" onClose={onClose}>
      <p>Se borra para siempre.</p>
      {error && <ErrorNotice error={error} />}
      <Button onClick={onClose}>Dejarla</Button>
      <Button look="second" disabled={isSending} onClick={() => void send(remove)}>
        Quitar foto
      </Button>
    </Dialog>
  )
}

interface ArchivedNoticeProps {
  /** Si se acaba de archivar: entonces lo que se ofrece es deshacerlo. */
  justDone: boolean
  isSending: boolean
  onRecover: () => void
}

function ArchivedNotice({ justDone, isSending, onRecover }: ArchivedNoticeProps) {
  return (
    <div className={styles.notice} role="status">
      <p>
        {justDone
          ? 'Coche archivado. Conserva sus datos, pero ya no sale con los demás.'
          : 'Este coche está archivado.'}
      </p>
      <Button look="link" disabled={isSending} onClick={onRecover}>
        {justDone ? 'Deshacer' : 'Recuperar'}
      </Button>
    </div>
  )
}

/** Recibe el teclado, porque el botón que se ha pulsado ya no está. */
function RecoveredNotice() {
  const notice = useRef<HTMLDivElement>(null)
  useEffect(() => notice.current?.focus(), [])
  return (
    <div ref={notice} className={styles.notice} role="status" tabIndex={-1}>
      <p>El coche vuelve a estar con los demás.</p>
    </div>
  )
}

function VehicleData({ vehicle }: { vehicle: Vehicle }) {
  const { model, mileage_km } = vehicle
  const data: [string, string | number | null][] = [
    ['Matrícula', vehicle.plate],
    ['VIN', vehicle.vin],
    ['Año', vehicle.year],
    ['Kilómetros', mileage_km === null ? null : mileage_km.toLocaleString('es-ES')],
    ['Color', vehicle.color],
    ['Notas', vehicle.notes],
  ]
  return (
    <>
      <p>
        <strong>{modelTitle(model)}</strong>
        <br />
        {engineText(model)}
      </p>
      <dl className={styles.data}>
        {data.map(
          ([name, value]) =>
            value !== null && (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ),
        )}
      </dl>
    </>
  )
}

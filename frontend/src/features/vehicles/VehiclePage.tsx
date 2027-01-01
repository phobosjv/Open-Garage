import { useCallback, useState, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'

import { Button, IconButton } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Dialog } from '../../components/Dialog'
import { DoneNotice } from '../../components/DoneNotice'
import { ErrorNotice } from '../../components/ErrorNotice'
import { ExpiringDocuments } from '../../components/ExpiringDocuments'
import { Loaded } from '../../components/Loaded'
import { OptionButton, OptionLink, Options } from '../../components/Options'
import { Page } from '../../components/Page'
import { UploadLink } from '../../components/UploadLink'
import { AddPhoto, VehiclePhoto } from '../../components/VehicleCard'
import { useIsManager } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { engineText, modelTitle, vehiclesApi, type Vehicle } from '../../lib/vehicles'
import { DeleteVehicle } from './DeleteVehicle'
import { VehicleCustomer } from './VehicleCustomer'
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
  const { id, customer_id } = vehicle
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
      <StateNotice
        vehicle={vehicle}
        justDone={justDone}
        isSending={isSending}
        onRecover={() => setArchived(false)}
      />
      <VehicleData vehicle={vehicle} />
      {customer_id !== null && <VehicleCustomer id={customer_id} />}
      <ExpiringDocuments vehicleId={id} />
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
  const hasPhoto = vehicle.photo_url !== null
  const archive = () => {
    close()
    onArchive(!vehicle.is_archived)
  }
  return (
    <>
      <IconButton icon="more" label="Más opciones" onClick={() => setOpen('menu')} />
      {open === 'menu' && (
        <Dialog title={vehicle.alias} onClose={close}>
          <Options>
            <OptionLink to={`/coches/${vehicle.id}/editar`}>Corregir datos</OptionLink>
            {hasPhoto && <OptionLink to={`/coches/${vehicle.id}/foto`}>Cambiar foto</OptionLink>}
            <OptionButton onClick={archive}>
              {vehicle.is_archived ? 'Recuperar' : 'Archivar'}
            </OptionButton>
          </Options>
          {hasPhoto && (
            <Options>
              <OptionButton isDangerous onClick={() => setOpen('remove-photo')}>
                Quitar foto
              </OptionButton>
            </Options>
          )}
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

function RemovePhoto({ vehicleId, onClose, onRemoved }: RemovePhotoProps) {
  const remove = async () => {
    await vehiclesApi.removePhoto(vehicleId)
    onRemoved()
    onClose()
  }
  return (
    <ConfirmDialog
      title="¿Quitar la foto?"
      keep="Dejarla"
      action="Quitar foto"
      onConfirm={remove}
      onClose={onClose}
    >
      <p>Se borra para siempre.</p>
    </ConfirmDialog>
  )
}

interface StateNoticeProps {
  vehicle: Vehicle
  /** Si se acaba de archivar o de recuperar desde aquí. */
  justDone: boolean
  isSending: boolean
  onRecover: () => void
}

/** Que está archivado, y lo que se puede hacer con él. O que ya no lo está. */
function StateNotice({ vehicle, justDone, isSending, onRecover }: StateNoticeProps) {
  const isManager = useIsManager()
  if (!vehicle.is_archived) {
    return (
      justDone && (
        <DoneNotice>
          <p>El coche vuelve a estar con los demás.</p>
        </DoneNotice>
      )
    )
  }
  return (
    <div className={styles.notice} role="status">
      <p>
        {justDone
          ? 'Coche archivado. Conserva sus datos, pero ya no sale con los demás.'
          : 'Este coche está archivado.'}
      </p>
      <div className={styles.links}>
        <Button look="action" disabled={isSending} onClick={onRecover}>
          {justDone ? 'Deshacer' : 'Recuperar'}
        </Button>
        {isManager && <DeleteVehicle vehicle={vehicle} />}
      </div>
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
      <p className={styles.long}>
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

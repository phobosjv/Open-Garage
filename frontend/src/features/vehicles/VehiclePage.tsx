import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'

import { Button, ButtonLink, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { VehiclePhoto } from '../../components/VehicleCard'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { engineText, modelTitle, vehiclesApi, type Vehicle } from '../../lib/vehicles'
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
  const [justDone, setJustDone] = useState(false)
  const { isSending, error, send } = useSending()
  const setArchived = (is_archived: boolean) =>
    void send(async () => {
      onChange(await vehiclesApi.change(vehicle.id, { is_archived }))
      setJustDone(true)
    })

  return (
    <Page
      title={vehicle.alias}
      tabTitle="Coche"
      parent="/coches"
      actions={<Actions vehicle={vehicle} onArchive={setArchived} />}
      hero={(heading) => (
        <div className={styles.hero}>
          <VehiclePhoto url={vehicle.photo_url} />
          {heading}
        </div>
      )}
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
    </Page>
  )
}

interface ActionsProps {
  vehicle: Vehicle
  onArchive: (isArchived: boolean) => void
}

function Actions({ vehicle, onArchive }: ActionsProps) {
  const [isOpen, setOpen] = useState(false)
  const archive = () => {
    setOpen(false)
    onArchive(!vehicle.is_archived)
  }
  return (
    <>
      <IconButton icon="more" label="Más opciones" onClick={() => setOpen(true)} />
      {isOpen && (
        <Dialog title={vehicle.alias} onClose={() => setOpen(false)}>
          <ButtonLink to={`/coches/${vehicle.id}/editar`}>Corregir datos</ButtonLink>
          <Button look="link" onClick={archive}>
            {vehicle.is_archived ? 'Recuperar' : 'Archivar'}
          </Button>
        </Dialog>
      )}
    </>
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

import { useId, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { vehicleSummary, type Vehicle } from '../lib/vehicles'
import { Icon } from './Icon'
import { KeyTag } from './KeyTag'
import styles from './VehicleCard.module.css'

interface VehicleGridProps {
  vehicles: readonly Vehicle[]
  /** Lo que va detrás del último, en otro hueco igual. */
  children?: ReactNode
}

export function VehicleGrid({ vehicles, children }: VehicleGridProps) {
  return (
    // Safari deja de anunciar como lista la que no lleva puntos, si no se le dice.
    <ul role="list" className={styles.grid}>
      {vehicles.map((vehicle) => (
        <li key={vehicle.id}>
          <VehicleCard vehicle={vehicle} />
        </li>
      ))}
      {children && <li>{children}</li>}
    </ul>
  )
}

function VehicleCard({ vehicle }: { vehicle: Vehicle }) {
  const aliasId = useId()
  const { id, alias, photo_url } = vehicle
  return (
    <>
      {photo_url === null && <AddPhoto vehicleId={id} describedBy={aliasId} />}
      <Link to={`/coches/${id}`} className={styles.card}>
        {photo_url !== null && <VehiclePhoto url={photo_url} />}
        <span id={aliasId} className={styles.tag}>
          <KeyTag>{alias}</KeyTag>
        </span>
        <span className={styles.summary}>{vehicleSummary(vehicle)}</span>
      </Link>
    </>
  )
}

/** La foto de portada. El alias siempre va al lado, así que no hace falta describirla. */
export function VehiclePhoto({ url }: { url: string | null }) {
  return (
    <span className={styles.photo}>
      {/* `lazy`: no se piden las que no se van a ver (AC-602). Antes que `src`, o Safari las pide todas. */}
      {url !== null && (
        <img loading="lazy" src={url} alt="" decoding="async" width={1200} height={900} />
      )}
    </span>
  )
}

interface AddPhotoProps {
  vehicleId: string
  /** Dónde está escrito el alias, si en la pantalla hay más de un coche. */
  describedBy?: string
}

/** En el hueco de la foto, cuando no la hay. */
export function AddPhoto({ vehicleId, describedBy }: AddPhotoProps) {
  return (
    <Link
      to={`/coches/${vehicleId}/foto`}
      className={styles.missing}
      aria-describedby={describedBy}
    >
      <Icon name="camera" />
      Poner foto
    </Link>
  )
}

/** Tiene la forma de un coche, y va en el hueco que ocupará. */
export function AddVehicle() {
  return (
    <Link to="/coches/nuevo" className={styles.add}>
      <Icon name="plus" />
      Añadir coche
    </Link>
  )
}

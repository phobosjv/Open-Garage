import type { ReactNode } from 'react'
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
  return (
    <Link to={`/coches/${vehicle.id}`} className={styles.card}>
      <VehiclePhoto url={vehicle.photo_url} />
      <span className={styles.tag}>
        <KeyTag>{vehicle.alias}</KeyTag>
      </span>
      <span className={styles.summary}>{vehicleSummary(vehicle)}</span>
    </Link>
  )
}

/** La foto de portada. El alias siempre va al lado, así que no hace falta describirla. */
export function VehiclePhoto({ url }: { url: string | null }) {
  return (
    <span className={styles.photo}>
      {url === null ? (
        <span className={styles.missing}>
          <Icon name="camera" />
          Sin foto
        </span>
      ) : (
        // `lazy`: no se piden las que no se van a ver (AC-602).
        <img src={url} alt="" loading="lazy" decoding="async" width={1200} height={900} />
      )}
    </span>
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

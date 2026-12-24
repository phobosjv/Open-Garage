import { Link } from 'react-router-dom'

import { vehicleSummary, type Vehicle } from '../lib/vehicles'
import { VehiclePhoto } from './VehicleCard'
import styles from './VehicleRow.module.css'

interface VehicleRowsProps {
  vehicles: readonly Vehicle[]
  /** Para elegir uno. Sin ella, cada coche lleva a su ficha. */
  onPick?: (vehicle: Vehicle) => void
}

/** Coches en líneas, para encontrar uno entre varios. Para verlos con calma está `VehicleGrid`. */
export function VehicleRows({ vehicles, onPick }: VehicleRowsProps) {
  return (
    <ul role="list" className={styles.list}>
      {vehicles.map((vehicle) => (
        <li key={vehicle.id}>
          {onPick ? (
            <button type="button" className={styles.row} onClick={() => onPick(vehicle)}>
              <Description vehicle={vehicle} />
            </button>
          ) : (
            <Link to={`/coches/${vehicle.id}`} className={styles.row}>
              <Description vehicle={vehicle} />
            </Link>
          )}
        </li>
      ))}
    </ul>
  )
}

function Description({ vehicle }: { vehicle: Vehicle }) {
  const { alias, photo_url, is_archived } = vehicle
  return (
    <>
      <span className={styles.photo}>
        <VehiclePhoto url={photo_url} />
      </span>
      <span className={styles.text}>
        <strong>{alias}</strong>{' '}
        <span className={styles.summary}>
          {vehicleSummary(vehicle)}
          {is_archived && ', archivado'}
        </span>
      </span>
    </>
  )
}

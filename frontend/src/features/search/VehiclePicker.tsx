import { useCallback } from 'react'

import { Dialog } from '../../components/Dialog'
import { Loaded } from '../../components/Loaded'
import { VehicleRows } from '../../components/VehicleRow'
import { usePages } from '../../lib/use-pages'
import { vehiclesApi, type Vehicle } from '../../lib/vehicles'
import { Growing } from './Results'

const PAGE_SIZE = 24

interface VehiclePickerProps {
  onPick: (vehicle: Vehicle) => void
  onClose: () => void
}

/** Los coches del taller, para buscar solo lo que le sirve a uno. */
export function VehiclePicker({ onPick, onClose }: VehiclePickerProps) {
  const { loaded, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) =>
        vehiclesApi.list({ archived: false, limit: PAGE_SIZE, offset }, signal),
      [],
    ),
  )
  return (
    <Dialog title="Elige el coche" onClose={onClose}>
      <Loaded from={loaded}>
        {(page) =>
          page.total === 0 ? (
            <p>Aún no hay ningún coche.</p>
          ) : (
            <Growing page={page} more={more}>
              <VehicleRows vehicles={page.items} onPick={onPick} />
            </Growing>
          )
        }
      </Loaded>
    </Dialog>
  )
}

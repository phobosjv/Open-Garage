import { useCallback } from 'react'

import { usePages } from '../lib/use-pages'
import { vehiclesApi, type Vehicle } from '../lib/vehicles'
import { Dialog } from './Dialog'
import { Growing } from './Growing'
import { Loaded } from './Loaded'
import { VehicleRows } from './VehicleRow'

const PAGE_SIZE = 24

interface VehiclePickerProps {
  onPick: (vehicle: Vehicle) => void
  onClose: () => void
}

/** Los coches del taller, para elegir uno sin salir de la pantalla. */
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

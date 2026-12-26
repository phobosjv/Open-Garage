import { useCallback } from 'react'

import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { VehicleRows } from '../../components/VehicleRow'
import { usePages, type Page } from '../../lib/use-pages'
import { vehiclesApi, type Vehicle } from '../../lib/vehicles'

const PAGE_SIZE = 24

export function useVehiclesOf(customerId: string) {
  return usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) => loadVehiclesOf(customerId, offset, signal),
      [customerId],
    ),
  )
}

/** Sus coches en una sola lista: primero los activos y después los archivados. */
async function loadVehiclesOf(
  customer_id: string,
  offset: number,
  signal?: AbortSignal,
): Promise<Page<Vehicle>> {
  const load = (archived: boolean, from: number) =>
    vehiclesApi.list({ customer_id, archived, limit: PAGE_SIZE, offset: from }, signal)
  const active = await load(false, offset)
  const archived = await load(true, Math.max(0, offset - active.total))
  // Si aún faltan activos por ver, los archivados esperan.
  const isLast = offset + active.items.length >= active.total
  return {
    items: isLast ? [...active.items, ...archived.items] : active.items,
    total: active.total + archived.total,
  }
}

export type VehiclesOf = Pick<ReturnType<typeof useVehiclesOf>, 'loaded' | 'more'>

export function CustomerVehicles({ loaded, more }: VehiclesOf) {
  return (
    <Loaded from={loaded}>
      {(page) =>
        page.total === 0 ? (
          <p>Aún no tiene ninguno. De quién es un coche se dice al corregir sus datos.</p>
        ) : (
          <Growing page={page} more={more}>
            <VehicleRows vehicles={page.items} />
          </Growing>
        )
      }
    </Loaded>
  )
}

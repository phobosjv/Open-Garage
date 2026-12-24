import { useCallback, useEffect, useRef } from 'react'

import { Button, ButtonLink } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { VehicleGrid } from '../../components/VehicleCard'
import { usePages } from '../../lib/use-pages'
import { vehiclesApi, type Vehicle } from '../../lib/vehicles'
import styles from './vehicles.module.css'

const PAGE_SIZE = 24

export function VehiclesPage() {
  return (
    <Page title="Tus coches" parent="/">
      <div className={styles.links}>
        <ButtonLink to="/coches/nuevo">Añadir coche</ButtonLink>
        <ButtonLink to="/coches/archivados">Archivados</ButtonLink>
      </div>
      <VehicleList archived={false} emptyText="Aún no hay ningún coche." />
    </Page>
  )
}

export function ArchivedVehiclesPage() {
  return (
    <Page title="Coches archivados" parent="/coches">
      <VehicleList archived emptyText="No hay ningún coche archivado." />
    </Page>
  )
}

function VehicleList({ archived, emptyText }: { archived: boolean; emptyText: string }) {
  const { loaded, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) =>
        vehiclesApi.list({ archived, limit: PAGE_SIZE, offset }, signal),
      [archived],
    ),
  )
  return (
    <Loaded from={loaded}>
      {({ items, total }) => (
        <>
          {total === 0 ? <p>{emptyText}</p> : <GrowingGrid vehicles={items} />}
          {more.error && <ErrorNotice error={more.error} />}
          {items.length < total && (
            <Button look="second" disabled={more.isLoading} onClick={() => void more.load()}>
              Ver más
            </Button>
          )}
        </>
      )}
    </Loaded>
  )
}

/** Al llegar más coches, el teclado va al primero nuevo: el botón que tenía puede haber desaparecido. */
function GrowingGrid({ vehicles }: { vehicles: readonly Vehicle[] }) {
  const box = useRef<HTMLDivElement>(null)
  const shown = useRef(vehicles.length)
  useEffect(() => {
    if (vehicles.length === shown.current) return
    // El último enlace de un coche es el de su ficha: antes puede ir el de poner la foto.
    const firstNew = box.current?.querySelectorAll('li')[shown.current]
    firstNew?.querySelector<HTMLElement>('a:last-child')?.focus()
    shown.current = vehicles.length
  }, [vehicles])
  return (
    <div ref={box}>
      <VehicleGrid vehicles={vehicles} />
    </div>
  )
}

import { useCallback } from 'react'

import { ButtonLink } from '../../components/Button'
import { Growing } from '../../components/Growing'
import { Icon } from '../../components/Icon'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { VehicleGrid } from '../../components/VehicleCard'
import { usePages } from '../../lib/use-pages'
import { vehiclesApi } from '../../lib/vehicles'
import styles from './vehicles.module.css'

const PAGE_SIZE = 24

export function VehiclesPage() {
  return (
    <Page title="Tus coches" parent="/">
      <div className={styles.shortcuts}>
        <ButtonLink look="shortcut" to="/coches/nuevo">
          <Icon name="plus" />
          Añadir coche
        </ButtonLink>
        <ButtonLink look="shortcut" to="/coches/archivados">
          Archivados
        </ButtonLink>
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
      {(page) =>
        page.total === 0 ? (
          <p>{emptyText}</p>
        ) : (
          <Growing page={page} more={more}>
            <VehicleGrid vehicles={page.items} />
          </Growing>
        )
      }
    </Loaded>
  )
}

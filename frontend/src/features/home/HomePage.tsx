import type { ReactNode } from 'react'

import { ButtonLink } from '../../components/Button'
import { ExpiringDocuments } from '../../components/ExpiringDocuments'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { StartSearch } from '../../components/SearchBox'
import { UploadLink } from '../../components/UploadLink'
import { AddVehicle, VehicleGrid } from '../../components/VehicleCard'
import { useInstallation } from '../../lib/installation'
import { useSession } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import { vehiclesApi } from '../../lib/vehicles'
import styles from './HomePage.module.css'

/** Con «Añadir coche», doce huecos: llenan las filas de dos, de tres y de cuatro. */
const SHOWN = 11
const loadFirst = (signal: AbortSignal) => vehiclesApi.list({ limit: SHOWN }, signal)

export function HomePage({ menu }: { menu: ReactNode }) {
  const { state } = useSession()
  const { loaded } = useLoad(loadFirst)
  const { name } = useInstallation()
  const workshop = 'session' in state ? state.session.workshop.name : ''
  const hasVehicles = loaded.status === 'ready' && loaded.data.total > 0
  return (
    <Page title={workshop} tabTitle={name} actions={menu} footer={<UploadLink />}>
      <div className={styles.search}>
        <StartSearch label="Buscar documentos o coches" />
        <ButtonLink look="shortcut" to="/explorar">
          Explorar por categorías
        </ButtonLink>
      </div>
      <ExpiringDocuments />
      <div className={styles.header}>
        <h2>Tus coches</h2>
        {hasVehicles && (
          <ButtonLink look="shortcut" to="/coches">
            Todos
          </ButtonLink>
        )}
      </div>
      <Loaded from={loaded}>
        {({ items }) => (
          <VehicleGrid vehicles={items}>
            <AddVehicle />
          </VehicleGrid>
        )}
      </Loaded>
    </Page>
  )
}

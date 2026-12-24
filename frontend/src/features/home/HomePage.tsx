import type { ReactNode } from 'react'

import { Page } from '../../components/Page'
import { APP_NAME } from '../../lib/app-name'
import { useSession } from '../../lib/session'

/** Provisional: el buscador y los coches llegan en las partes siguientes de E8. */
export function HomePage({ menu }: { menu: ReactNode }) {
  const { state } = useSession()
  const workshop = 'session' in state ? state.session.workshop.name : ''
  return (
    <Page title={workshop} tabTitle={APP_NAME} actions={menu}>
      <p>Aquí estarán el buscador y tus coches.</p>
    </Page>
  )
}

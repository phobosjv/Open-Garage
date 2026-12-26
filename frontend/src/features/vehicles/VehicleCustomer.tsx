import { useCallback } from 'react'

import { CustomerRows } from '../../components/CustomerRows'
import { Loaded } from '../../components/Loaded'
import { ifExists } from '../../lib/api'
import { customersApi } from '../../lib/customers'
import { useLoad } from '../../lib/use-load'
import styles from './vehicles.module.css'

/** De quién es el coche. Si lo han borrado entre medias, ya no es de nadie (CUS-R006). */
export function VehicleCustomer({ id }: { id: string }) {
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => ifExists(customersApi.get(id, signal)), [id]),
  )
  if (loaded.status === 'ready' && loaded.data === null) return null
  return (
    <section className={styles.customer}>
      <h2>De quién es</h2>
      <Loaded from={loaded}>
        {(customer) => customer && <CustomerRows customers={[customer]} />}
      </Loaded>
    </section>
  )
}

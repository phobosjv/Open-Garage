import { useCallback } from 'react'
import { useParams } from 'react-router-dom'

import { IconLink } from '../../components/Button'
import { CallLink } from '../../components/CustomerRows'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { customersApi, phoneText, type Customer } from '../../lib/customers'
import { useIsManager } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import styles from './customers.module.css'
import { CustomerVehicles, useVehiclesOf } from './CustomerVehicles'
import { DeleteCustomer } from './DeleteCustomer'

export function CustomerPage() {
  const { id = '' } = useParams()
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => customersApi.get(id, signal), [id]),
  )
  if (loaded.status === 'ready') return <CustomerSheet customer={loaded.data} />
  return (
    <Page title="Cliente" parent="/clientes">
      <Loaded from={loaded}>{() => null}</Loaded>
    </Page>
  )
}

function CustomerSheet({ customer }: { customer: Customer }) {
  const { id, name, phone, notes } = customer
  const isManager = useIsManager()
  const vehicles = useVehiclesOf(id)
  return (
    <Page
      title={name}
      tabTitle="Cliente"
      parent="/clientes"
      actions={<IconLink icon="edit" label="Corregir datos" to={`/clientes/${id}/editar`} />}
    >
      {phone !== null && (
        <p className={styles.phone}>
          {phoneText(phone)}
          <CallLink customer={customer} />
        </p>
      )}
      {notes !== null && <p className={styles.notes}>{notes}</p>}
      <section className={styles.section}>
        <h2>Sus coches</h2>
        <CustomerVehicles {...vehicles} />
      </section>
      {isManager && <DeleteCustomer customer={customer} vehicles={vehicles} />}
    </Page>
  )
}

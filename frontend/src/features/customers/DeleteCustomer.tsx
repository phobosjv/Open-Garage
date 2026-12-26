import { useState } from 'react'

import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { ifExists } from '../../lib/api'
import { customersApi, type Customer } from '../../lib/customers'
import { useGoBack } from '../../lib/navigation'
import { useForgetResults } from '../../lib/search-memory'
import styles from './customers.module.css'
import type { VehiclesOf } from './CustomerVehicles'

interface DeleteCustomerProps {
  customer: Customer
  vehicles: VehiclesOf
}

/** Lo borra para siempre (DATA-R014). Solo se le ofrece a quien lleva el taller (CUS-R005). */
export function DeleteCustomer({ customer: { id, name }, vehicles }: DeleteCustomerProps) {
  const [isAsking, setAsking] = useState(false)
  const goBack = useGoBack('/clientes')
  const forgetResults = useForgetResults()
  const remove = async () => {
    // Si alguien se ha adelantado, ya está como se quería.
    await ifExists(customersApi.remove(id))
    forgetResults()
    goBack()
  }
  return (
    <div>
      <Button look="danger" onClick={() => setAsking(true)}>
        Borrar cliente
      </Button>
      {isAsking && (
        <ConfirmDialog
          title="¿Borrar este cliente?"
          keep="No borrarlo"
          action="Borrar"
          onConfirm={remove}
          onClose={() => setAsking(false)}
        >
          <p className={styles.long}>
            Se pierden el nombre, el teléfono y las notas de «{name}». No se puede deshacer.
          </p>
          <WhatStays {...vehicles} />
        </ConfirmDialog>
      )}
    </div>
  )
}

/** Qué coches se quedan sin cliente, y qué conservan (CUS-R006). */
function WhatStays({ loaded, more }: VehiclesOf) {
  if (loaded.status === 'ready' && loaded.data.total === 0) return null
  return (
    <>
      <p>
        Sus coches se quedan en el taller, sin cliente. Conservan la matrícula, el alias y las
        notas, que pueden decir de quién eran:
      </p>
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={more}>
            <ul role="list" className={styles.names}>
              {page.items.map(({ id, alias, is_archived }) => (
                <li key={id}>
                  {alias}
                  {is_archived && ', archivado'}
                </li>
              ))}
            </ul>
          </Growing>
        )}
      </Loaded>
    </>
  )
}

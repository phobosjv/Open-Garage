import { useState } from 'react'

import { Button } from '../../components/Button'
import { CustomerForm } from '../../components/CustomerForm'
import { CustomerList } from '../../components/CustomerRows'
import { Dialog } from '../../components/Dialog'
import { customersApi, EMPTY_CUSTOMER, newCustomerOf, type Customer } from '../../lib/customers'

interface CustomerPickerProps {
  /** Si ya hay uno elegido, también se puede quitar. */
  hasOne: boolean
  onPick: (customer: Customer | null) => void
  onClose: () => void
}

/** Decir de quién es un coche, o de nadie, sin salir de lo que se estaba haciendo. */
export function CustomerPicker({ hasOne, onPick, onClose }: CustomerPickerProps) {
  const [isCreating, setCreating] = useState(false)
  // Aquí, y no en el formulario: volver a la lista no borra lo escrito.
  const [draft, setDraft] = useState(EMPTY_CUSTOMER)
  const create = async () => onPick(await customersApi.create(newCustomerOf(draft)))

  if (isCreating) {
    return (
      <Dialog key="create" title="Cliente nuevo" onClose={onClose} isSticky>
        <Button look="action" onClick={() => setCreating(false)}>
          Volver a la lista
        </Button>
        <CustomerForm draft={draft} onChange={setDraft} action="Crear cliente" onSubmit={create} />
      </Dialog>
    )
  }
  return (
    <Dialog key="list" title="Elige el cliente" onClose={onClose}>
      <Button look="second" onClick={() => setCreating(true)}>
        No está: crear cliente
      </Button>
      {hasOne && (
        <Button look="danger" onClick={() => onPick(null)}>
          Quitar el cliente
        </Button>
      )}
      <CustomerList onPick={onPick} />
    </Dialog>
  )
}

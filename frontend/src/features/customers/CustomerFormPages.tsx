import { useCallback, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { CustomerForm } from '../../components/CustomerForm'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import {
  customerChanges,
  customerDraftOf,
  customersApi,
  EMPTY_CUSTOMER,
  newCustomerOf,
  type Customer,
  type CustomerDraft,
} from '../../lib/customers'
import { useGoBack } from '../../lib/navigation'
import { useForgetResults } from '../../lib/search-memory'
import { useLoad } from '../../lib/use-load'

export function NewCustomerPage() {
  const navigate = useNavigate()
  return (
    <Page title="Añadir cliente" parent="/clientes">
      <CustomerEditor
        initial={EMPTY_CUSTOMER}
        onSave={(draft) => customersApi.create(newCustomerOf(draft))}
        // `replace`: al volver desde la ficha no reaparece el formulario, ya vacío.
        onSaved={({ id }) => navigate(`/clientes/${id}`, { replace: true })}
      />
    </Page>
  )
}

export function EditCustomerPage() {
  const { id = '' } = useParams()
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => customersApi.get(id, signal), [id]),
  )
  return (
    <Page title="Corregir datos" parent={`/clientes/${id}`}>
      <Loaded from={loaded}>{(customer) => <EditCustomer customer={customer} />}</Loaded>
    </Page>
  )
}

function EditCustomer({ customer }: { customer: Customer }) {
  const [initial] = useState(() => customerDraftOf(customer))
  const goBack = useGoBack(`/clientes/${customer.id}`)
  const forgetResults = useForgetResults()
  const save = async (draft: CustomerDraft) => {
    const changes = customerChanges(initial, draft)
    if (Object.keys(changes).length === 0) return customer
    const changed = await customersApi.change(customer.id, changes)
    // Al volver a una búsqueda no puede salir el teléfono de antes.
    forgetResults()
    return changed
  }
  return <CustomerEditor initial={initial} onSave={save} onSaved={goBack} />
}

interface CustomerEditorProps {
  initial: CustomerDraft
  onSave: (draft: CustomerDraft) => Promise<Customer>
  /** Ya guardado: a dónde ir. */
  onSaved: (customer: Customer) => void
}

function CustomerEditor({ initial, onSave, onSaved }: CustomerEditorProps) {
  const [draft, setDraft] = useState(initial)
  const isSaved = useRef(false)
  const save = async () => {
    const customer = await onSave(draft)
    isSaved.current = true
    onSaved(customer)
  }
  const hasChanges = () => Object.keys(customerChanges(initial, draft)).length > 0
  return (
    <>
      <CustomerForm draft={draft} onChange={setDraft} action="Guardar" onSubmit={save} />
      <UnsavedChanges hasChanges={() => !isSaved.current && hasChanges()} />
    </>
  )
}

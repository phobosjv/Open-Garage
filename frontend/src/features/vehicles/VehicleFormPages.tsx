import { useCallback, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { ifExists } from '../../lib/api'
import { customersApi, type Customer } from '../../lib/customers'
import { useGoBack } from '../../lib/navigation'
import { useLoad } from '../../lib/use-load'
import { vehiclesApi, type Vehicle } from '../../lib/vehicles'
import { changesOf, draftOf, EMPTY_VEHICLE, requestOf, type VehicleDraft } from './vehicle-draft'
import { VehicleForm } from './VehicleForm'

export function NewVehiclePage() {
  const navigate = useNavigate()
  return (
    <Page title="Añadir coche" parent="/">
      <VehicleForm
        initial={EMPTY_VEHICLE}
        onSave={async (draft) => vehiclesApi.create(requestOf(draft))}
        // `replace`: al volver desde la ficha no reaparece el formulario, ya vacío.
        onSaved={({ id }) => navigate(`/coches/${id}`, { replace: true })}
      />
    </Page>
  )
}

export function EditVehiclePage() {
  const { id = '' } = useParams()
  const { loaded } = useLoad(useCallback((signal: AbortSignal) => loadToEdit(id, signal), [id]))
  return (
    <Page title="Corregir datos" parent={`/coches/${id}`}>
      <Loaded from={loaded}>{(data) => <EditVehicle {...data} />}</Loaded>
    </Page>
  )
}

interface ToEdit {
  vehicle: Vehicle
  customer: Customer | null
}

async function loadToEdit(id: string, signal: AbortSignal): Promise<ToEdit> {
  const vehicle = await vehiclesApi.get(id, signal)
  if (vehicle.customer_id === null) return { vehicle, customer: null }
  const customer = await ifExists(customersApi.get(vehicle.customer_id, signal))
  // Si lo han borrado entre medias, el coche ya no es de nadie (CUS-R006).
  return { vehicle: { ...vehicle, customer_id: customer?.id ?? null }, customer }
}

function EditVehicle({ vehicle, customer }: ToEdit) {
  const [initial] = useState(() => draftOf(vehicle, customer))
  const goBack = useGoBack(`/coches/${vehicle.id}`)
  const save = async (draft: VehicleDraft) => {
    const changes = changesOf(vehicle, draft)
    if (Object.keys(changes).length === 0) return vehicle
    return vehiclesApi.change(vehicle.id, changes)
  }
  return <VehicleForm initial={initial} onSave={save} onSaved={goBack} />
}

import { useState } from 'react'

import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ifExists } from '../../lib/api'
import { useGoBack } from '../../lib/navigation'
import { useForgetResults } from '../../lib/search-memory'
import { vehiclesApi, type Vehicle } from '../../lib/vehicles'
import styles from './vehicles.module.css'

/** Para uno archivado. Solo se le ofrece a quien lleva el taller (VEH-R008). */
export function DeleteVehicle({ vehicle: { id, alias, photo_url } }: { vehicle: Vehicle }) {
  const [isAsking, setAsking] = useState(false)
  const goBack = useGoBack('/coches/archivados')
  const forgetResults = useForgetResults()
  const remove = async () => {
    // Si alguien se ha adelantado, ya está como se quería.
    await ifExists(vehiclesApi.remove(id))
    forgetResults()
    goBack()
  }
  return (
    <>
      <Button look="danger" onClick={() => setAsking(true)}>
        Eliminar para siempre
      </Button>
      {isAsking && (
        <ConfirmDialog
          title="¿Eliminar este coche para siempre?"
          keep="Dejarlo archivado"
          action="Eliminar para siempre"
          onConfirm={remove}
          onClose={() => setAsking(false)}
        >
          <p className={styles.long}>
            Se pierden los datos de «{alias}»{photo_url !== null && ' y su foto'}. No se puede
            deshacer.
          </p>
          <p className={styles.long}>
            Los documentos privados que solo eran de este coche van a la papelera. Los demás se
            quedan donde están.
          </p>
        </ConfirmDialog>
      )}
    </>
  )
}

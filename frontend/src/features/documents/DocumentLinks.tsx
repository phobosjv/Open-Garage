import { useCallback } from 'react'

import { ButtonLink } from '../../components/Button'
import { Loaded } from '../../components/Loaded'
import { VehicleRows } from '../../components/VehicleRow'
import type { DocumentResponse } from '../../lib/api-types'
import { useLoad } from '../../lib/use-load'
import styles from './documents.module.css'
import { ModelName } from './LinksField'
import { loadLinks } from './load-links'

interface DocumentLinksProps {
  document: DocumentResponse
  /** A dónde ir para elegir los coches, si es lo único que se puede cambiar. */
  editPath: string | null
}

/** Los coches y los modelos a los que sirve. */
export function DocumentLinks({ document, editPath }: DocumentLinksProps) {
  const { loaded } = useLinks(document)
  return (
    <section className={styles.fits}>
      <h2>Sirve para</h2>
      <Loaded from={loaded}>
        {({ vehicles, models }) =>
          vehicles.length + models.length === 0 ? (
            <p>Es un documento general: no es de ningún coche en concreto.</p>
          ) : (
            <>
              <VehicleRows vehicles={vehicles} />
              {models.map((model) => (
                <ModelName key={model.id} model={model} />
              ))}
            </>
          )
        }
      </Loaded>
      {editPath !== null && (
        <ButtonLink look="action" to={editPath}>
          Elegir mis coches
        </ButtonLink>
      )}
    </section>
  )
}

/** Mientras se prepara, el documento llega cada poco: sus coches solo se piden otra vez si cambian. */
function useLinks({ vehicle_ids, model_ids }: DocumentResponse) {
  const vehicles = vehicle_ids.join(' ')
  const models = model_ids.join(' ')
  return useLoad(
    useCallback(
      (signal: AbortSignal) => {
        const ids = (text: string) => text.split(' ').filter(Boolean)
        return loadLinks({ vehicle_ids: ids(vehicles), model_ids: ids(models) }, signal)
      },
      [vehicles, models],
    ),
  )
}

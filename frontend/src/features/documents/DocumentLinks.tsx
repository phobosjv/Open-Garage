import { useCallback } from 'react'

import { ButtonLink } from '../../components/Button'
import { Loaded } from '../../components/Loaded'
import { VehicleRows } from '../../components/VehicleRow'
import type { DocumentResponse } from '../../lib/api-types'
import { useLoad } from '../../lib/use-load'
import styles from './documents.module.css'
import type { Links } from './document-draft'
import { BrandName, ModelName } from './LinksField'
import { loadLinks } from './load-links'

interface DocumentLinksProps {
  document: DocumentResponse
  /** A dónde ir para elegir los coches, si es lo único que se puede cambiar. */
  editPath: string | null
}

/** Para qué coches sirve: todos, unas marcas, unos modelos o unos coches (DOC-R002). */
export function DocumentLinks({ document, editPath }: DocumentLinksProps) {
  const { loaded } = useLinks(document)
  return (
    <section className={styles.fits}>
      <h2>Sirve para</h2>
      <Loaded from={loaded}>{(links) => <Fits {...links} />}</Loaded>
      {editPath !== null && (
        <ButtonLink look="action" to={editPath}>
          Elegir mis coches
        </ButtonLink>
      )}
    </section>
  )
}

function Fits({ isGeneral, brands, models, vehicles }: Links) {
  if (!isGeneral && brands.length + models.length + vehicles.length === 0) {
    return (
      <p>
        No se ha elegido para qué coches sirve: no sale en la ficha de ningún coche, pero se
        encuentra al buscarlo.
      </p>
    )
  }
  return (
    <>
      {isGeneral && <p>Todos los coches: es un documento general.</p>}
      {brands.map((brand) => (
        <BrandName key={brand} brand={brand} />
      ))}
      {models.map((model) => (
        <ModelName key={model.id} model={model} />
      ))}
      <VehicleRows vehicles={vehicles} />
    </>
  )
}

/** Mientras se prepara, el documento llega cada poco: sus coches solo se piden otra vez si cambian. */
function useLinks({ is_general, brands, vehicle_ids, model_ids }: DocumentResponse) {
  // Una marca puede llevar espacios, pero no saltos de línea.
  const names = brands.join('\n')
  const vehicles = vehicle_ids.join(' ')
  const models = model_ids.join(' ')
  return useLoad(
    useCallback(
      (signal: AbortSignal) => {
        const ids = (text: string) => text.split(' ').filter(Boolean)
        const linked = {
          is_general,
          brands: names.split('\n').filter(Boolean),
          vehicle_ids: ids(vehicles),
          model_ids: ids(models),
        }
        return loadLinks(linked, signal)
      },
      [is_general, names, vehicles, models],
    ),
  )
}

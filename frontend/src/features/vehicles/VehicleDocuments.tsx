import { useCallback } from 'react'

import { Button } from '../../components/Button'
import { DocumentList } from '../../components/DocumentList'
import { Loaded } from '../../components/Loaded'
import { StartSearch } from '../../components/SearchBox'
import { loadCategories } from '../../lib/categories'
import { NOTHING, searchApi, type Criteria } from '../../lib/search'
import { useStartSearch } from '../../lib/search-memory'
import { useLoad } from '../../lib/use-load'

const SHOWN = 10

/** Lo que le sirve a un coche, sin buscar nada, y la caja para buscar solo entre eso. */
export function VehicleDocuments({ id, alias }: NonNullable<Criteria['vehicle']>) {
  const vehicle = { id, alias }
  const start = useStartSearch()
  const { loaded } = useLoad(
    useCallback(
      (signal: AbortSignal) => {
        const criteria = { ...NOTHING, vehicle: { id, alias } }
        return searchApi.documents(criteria, { limit: SHOWN, offset: 0 }, signal)
      },
      [id, alias],
    ),
  )
  const { loaded: categories } = useLoad(loadCategories)
  return (
    <>
      <StartSearch label="Buscar para este coche" vehicle={vehicle} />
      <Loaded from={loaded}>
        {({ items, total }) => (
          <>
            {total === 0 && <p>Aún no hay ningún documento para este coche.</p>}
            <DocumentList
              found={items}
              categories={categories.status === 'ready' ? categories.data : []}
              heading="h2"
            />
            {items.length < total && (
              <Button look="second" onClick={() => start({ vehicle })}>
                Ver los {total} documentos
              </Button>
            )}
          </>
        )}
      </Loaded>
    </>
  )
}

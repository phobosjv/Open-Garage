import { useCallback } from 'react'
import { useLocation } from 'react-router-dom'

import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { UploadLocationState } from '../../components/UploadLink'
import { ifExists } from '../../lib/api'
import { loadCategories } from '../../lib/categories'
import { documentsApi } from '../../lib/documents'
import { useLoad } from '../../lib/use-load'
import { vehiclesApi } from '../../lib/vehicles'
import { UploadForm } from './UploadForm'

export function UploadPage() {
  const { vehicleId, categoryId } = (useLocation().state ?? {}) as UploadLocationState
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => loadWhatIsNeeded(vehicleId, signal), [vehicleId]),
  )
  return (
    <Page title="Subir documento" parent={vehicleId ? `/coches/${vehicleId}` : '/'}>
      <Loaded from={loaded}>
        {(needed) => <UploadForm {...needed} categoryId={categoryId} />}
      </Loaded>
    </Page>
  )
}

async function loadWhatIsNeeded(vehicleId: string | undefined, signal: AbortSignal) {
  const [categories, { max_upload_mb: maxMb }, vehicle] = await Promise.all([
    loadCategories(signal),
    documentsApi.settings(signal),
    // Si el coche ya no está, se puede subir igual: solo falta su vínculo.
    vehicleId === undefined ? null : ifExists(vehiclesApi.get(vehicleId, signal)),
  ])
  return { categories, maxMb, vehicle }
}

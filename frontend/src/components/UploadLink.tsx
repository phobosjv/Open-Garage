import { ButtonLink } from './Button'
import { Icon } from './Icon'

export interface UploadLocationState {
  vehicleId?: string
  categoryId?: string
}

/** Para guardar un documento nuevo. Desde un coche o una categoría, ya con eso elegido. */
export function UploadLink({ vehicleId, categoryId }: UploadLocationState) {
  const state: UploadLocationState = { vehicleId, categoryId }
  return (
    <ButtonLink look="main" to="/documentos/subir" state={state}>
      <Icon name="upload" />
      Subir documento
    </ButtonLink>
  )
}

import { ButtonLink } from './Button'
import { Icon } from './Icon'

export interface UploadLocationState {
  vehicleId?: string
}

/** Para guardar un documento nuevo. Desde la ficha de un coche, ya con él elegido. */
export function UploadLink({ vehicleId }: UploadLocationState) {
  const state: UploadLocationState = { vehicleId }
  return (
    <ButtonLink look="main" to="/documentos/subir" state={state}>
      <Icon name="upload" />
      Subir documento
    </ButtonLink>
  )
}
